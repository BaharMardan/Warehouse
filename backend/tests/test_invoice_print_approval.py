from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock
import pytest
from fastapi import HTTPException
from app.services import invoice_print_approval as service
from app.auth.permissions import effective_permissions


def row(now=None,approved=False):
    start=datetime(2026,12,11,12)
    return {'requested_at':start,'deadline_at':start+timedelta(minutes=3),
            'server_now':now or start,'approved_at':start if approved else None,
            'approved_by':2 if approved else None}


def test_no_request_never_grants_print_access():
    assert service.serialize_status(None)['can_print'] is False


def test_pending_before_deadline():
    result=service.serialize_status(row(datetime(2026,12,11,12,2,59)))
    assert result['status']=='pending' and result['can_print'] is False
    assert result['remaining_seconds']==1


@pytest.mark.parametrize('minutes',[3,4,1000])
def test_automatic_approval_uses_server_time_without_background_job(minutes):
    result=service.serialize_status(row(datetime(2026,12,11,12)+timedelta(minutes=minutes)))
    assert result['status']=='auto_approved' and result['can_print'] is True


def test_manual_approval_before_deadline():
    result=service.serialize_status(row(approved=True))
    assert result['status']=='approved' and result['approved_by']==2


@pytest.mark.parametrize('minutes',[1,3,1000])
def test_rejected_request_never_becomes_automatically_approved(minutes):
    rejected={**row(datetime(2026,12,11,12)+timedelta(minutes=minutes)),
              'rejected_at':datetime(2026,12,11,12,0,30),'rejected_by':2,'reject_reason':'اصلاح مبلغ'}
    result=service.serialize_status(rejected)
    assert result['status']=='rejected' and result['can_print'] is False
    assert result['reject_reason']=='اصلاح مبلغ'


@pytest.fixture
def active(monkeypatch):
    check=MagicMock()
    monkeypatch.setattr(service,'require_active',check)
    return check


def test_repeated_request_does_not_extend_deadline(monkeypatch,active):
    cur=MagicMock()
    monkeypatch.setattr(service.db,'one',lambda *a:row())
    assert service.request_print(cur,10,1)['remaining_seconds']==180
    cur.execute.assert_not_called()
    active.assert_called_once_with(cur,10,lock=True)


def test_new_request_snapshots_configured_timeout(monkeypatch,active):
    cur=MagicMock()
    values=iter([None,{'minutes':Decimal(7)},row()])
    monkeypatch.setattr(service.db,'one',lambda *a:next(values))
    service.request_print(cur,10,1)
    assert cur.execute.call_args.args[1]=={'id':10,'actor':1,'minutes':7}


@pytest.mark.parametrize('minutes',[0,-1,1.5,1441])
def test_invalid_timeout_never_creates_request(monkeypatch,active,minutes):
    cur=MagicMock()
    values=iter([None,{'minutes':minutes}])
    monkeypatch.setattr(service.db,'one',lambda *a:next(values))
    with pytest.raises(HTTPException) as exc:service.request_print(cur,10,1)
    assert exc.value.status_code==422
    cur.execute.assert_not_called()


def test_first_finance_approval_is_recorded(monkeypatch,active):
    cur=MagicMock()
    values=iter([row(),row(approved=True)])
    monkeypatch.setattr(service.db,'one',lambda *a:next(values))
    assert service.approve_print(cur,10,2)['status']=='approved'
    assert cur.execute.call_args.args[1]=={'id':10,'actor':2}
    assert '"APPROVED_AT" IS NULL' in cur.execute.call_args.args[0]


def test_approval_after_timeout_preserves_automatic_approval(monkeypatch,active):
    cur=MagicMock()
    monkeypatch.setattr(service.db,'one',lambda *a:row(datetime(2026,12,11,12,4)))
    assert service.approve_print(cur,10,2)['status']=='auto_approved'
    cur.execute.assert_not_called()


def test_cannot_approve_without_request(monkeypatch,active):
    monkeypatch.setattr(service.db,'one',lambda *a:None)
    with pytest.raises(HTTPException) as exc:service.approve_print(MagicMock(),10,2)
    assert exc.value.status_code==404


def test_rejected_request_cannot_be_reset_by_requesting_again(monkeypatch,active):
    cur=MagicMock()
    rejected={**row(),'rejected_at':datetime(2026,12,11,12,0,30),'reject_reason':'اصلاح مبلغ'}
    monkeypatch.setattr(service.db,'one',lambda *a:rejected)
    assert service.request_print(cur,10,1)['status']=='rejected'
    cur.execute.assert_not_called()


def test_rejected_request_cannot_be_approved_silently(monkeypatch,active):
    cur=MagicMock()
    monkeypatch.setattr(service.db,'one',lambda *a:{**row(),'rejected_at':datetime(2026,12,11,12)})
    with pytest.raises(HTTPException) as exc:service.approve_print(cur,10,2)
    assert exc.value.status_code==409
    cur.execute.assert_not_called()


def test_rejection_records_finance_and_reason(monkeypatch,active):
    cur=MagicMock();cur.rowcount=1
    rejected={**row(),'rejected_at':datetime(2026,12,11,12),'rejected_by':2,'reject_reason':'اصلاح مبلغ'}
    responses=iter([row(),rejected])
    monkeypatch.setattr(service.db,'one',lambda *a:next(responses))
    assert service.reject_print(cur,10,2,'  اصلاح مبلغ  ')['status']=='rejected'
    assert cur.execute.call_args.args[1]=={'id':10,'actor':2,'reason':'اصلاح مبلغ'}


def test_rejection_after_timeout_is_refused(monkeypatch,active):
    cur=MagicMock()
    monkeypatch.setattr(service.db,'one',lambda *a:row(datetime(2026,12,11,12,4)))
    with pytest.raises(HTTPException) as exc:service.reject_print(cur,10,2,'اصلاح')
    assert exc.value.status_code==409
    cur.execute.assert_not_called()


def test_rejection_cannot_win_a_race_after_deadline(monkeypatch,active):
    cur=MagicMock();cur.rowcount=0
    monkeypatch.setattr(service.db,'one',lambda *a:row())
    with pytest.raises(HTTPException) as exc:service.reject_print(cur,10,2,'اصلاح')
    assert exc.value.status_code==409


@pytest.mark.parametrize('reason',['','   ','x'*1001])
def test_rejection_requires_valid_reason(reason):
    with pytest.raises(HTTPException) as exc:service.reject_print(MagicMock(),10,2,reason)
    assert exc.value.status_code==422


def test_cancelled_invoice_cannot_be_requested_or_printed(monkeypatch):
    monkeypatch.setattr(service.db,'one',lambda *a:None)
    with pytest.raises(HTTPException) as exc:service.require_active(MagicMock(),10,lock=True)
    assert exc.value.status_code==404


@pytest.mark.parametrize('permission',['reports.stock','reports.income'])
def test_report_access_includes_finance_approval(permission):
    assert 'invoice.approve_print' in effective_permissions(is_admin=False,granted=[permission])


def test_operator_does_not_gain_finance_approval():
    assert 'invoice.approve_print' not in effective_permissions(is_admin=False,granted=['invoice.issue'])


@pytest.mark.parametrize('approved',[False,True])
def test_print_data_endpoint_enforces_approval(monkeypatch,approved):
    from app.routers import invoice_print as api, invoice
    conn=MagicMock();conn.__enter__.return_value=conn
    monkeypatch.setattr(api,'get_connection',lambda:conn)
    monkeypatch.setattr(service,'require_active',lambda *a:None)
    monkeypatch.setattr(service,'read_status',lambda *a:{'can_print':approved})
    saved=MagicMock(return_value={'header':{'id':10}})
    monkeypatch.setattr(invoice,'get_invoice',saved)
    if approved:
        assert api.print_data(10)=={'header':{'id':10}}
    else:
        with pytest.raises(HTTPException) as exc:api.print_data(10)
        assert exc.value.status_code==403
        saved.assert_not_called()


@pytest.mark.parametrize('minutes',[0,'1.5',1441])
def test_settings_reject_invalid_print_timeout(minutes):
    from app.routers.settings import update_setting,SettingInput
    with pytest.raises(HTTPException) as exc:
        update_setting('invoice_print_timeout_minutes',SettingInput(value_number=minutes),{'id':1})
    assert exc.value.status_code==422
