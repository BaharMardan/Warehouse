from decimal import Decimal as D
from copy import deepcopy
from unittest.mock import MagicMock
import pytest
from fastapi import HTTPException
from app.services.grouped_handling import grouped_handling, adjusted_handling


def services():
    return [{'id':i,'number_hamel':carrier,'service_kind':kind,'pricing_type':pricing,
             pricing+'_amount':D(1),'calculated_amount':D(1)}
            for i,(carrier,kind,pricing) in enumerate(
                [(c,k,p) for c in ['A','B','C'] for k,p in [('strip','unloading'),('stuffing','loading')]])]


def goods():
    return [{'id':i,'number_hamel':c,'hscode':'40103600','weight':w,
             'unloading_rate':3049623,'loading_rate':3049623}
            for i,(c,w) in enumerate([('A',23760),('B',21430),('C',43540)])]


def total(rows,pricing):
    return sum((r[pricing+'_amount'] for r in rows if r.get('pricing_type')==pricing),D(0))


def test_example_both_services_sum_before_rounding():
    selections=services(); before=deepcopy(selections)
    result=grouped_handling(selections,goods())
    assert total(result,'unloading')==total(result,'loading')==D(271416447)
    assert selections==before


def test_service_not_selected_for_carrier_excludes_its_weight():
    selected=[r for r in services() if not (r['number_hamel']=='C' and r['pricing_type']=='loading')]
    result=grouped_handling(selected,goods())
    assert total(result,'loading')==46*3049623
    assert total(result,'unloading')==89*3049623


@pytest.mark.parametrize('field,value', [('hscode','other'),('unloading_rate',100)])
def test_different_hs_or_rate_is_rounded_in_separate_groups(field,value):
    lines=goods(); lines[2][field]=value
    result=grouped_handling(services(),lines)
    assert total(result,'unloading')==46*3049623+44*(100 if field=='unloading_rate' else 3049623)


def test_other_services_untouched():
    row={'id':20,'pricing_type':'normal','service_kind':'strip','normal':500,'number_hamel':'A'}
    assert grouped_handling([row],goods())==[row]


@pytest.mark.parametrize('cargo,enabled',[('weight','no'),('volumetric','yes'),('container','yes')])
def test_disabled_and_other_cargo_keep_existing_calculation(monkeypatch,cargo,enabled):
    from app.services import receipt_db
    monkeypatch.setattr(receipt_db,'one',lambda *a:{'cargo':cargo,'enabled':enabled})
    rows=services()
    assert adjusted_handling(None,1,rows)==rows


def test_setting_cannot_change_with_active_invoice(monkeypatch):
    from app.routers import tally_header as api
    conn=MagicMock();conn.__enter__.return_value=conn
    monkeypatch.setattr(api,'get_connection',lambda:conn)
    monkeypatch.setattr(api.receipt_db,'lock_tally',lambda *a:None)
    monkeypatch.setattr(api.receipt_db,'one',lambda c,sql,p:{'cnt':1} if 'COUNT(*)' in sql else {'enabled':'no'})
    with pytest.raises(HTTPException) as exc:
        api.set_weight_storage(1,api.WeightStorageInput(group_weight_storage=True),{'id':1})
    assert exc.value.status_code==409
    conn.commit.assert_not_called()


def test_changed_setting_rebuilds_existing_service_pool(monkeypatch):
    from app.routers import tally_header as api, receipt_workflow as workflow
    from app.services.receipt_invoice import ServiceCharge
    conn=MagicMock();conn.__enter__.return_value=conn
    cur=conn.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(api,'get_connection',lambda:conn)
    monkeypatch.setattr(api.receipt_db,'lock_tally',lambda *a:None)
    monkeypatch.setattr(api.receipt_db,'one',lambda c,sql,p:{'cnt':0} if 'COUNT(*)' in sql else {'enabled':'no'})
    monkeypatch.setattr(workflow,'get_pool',lambda *a:[{'line_no':0}])
    monkeypatch.setattr(api.receipt_db,'receipts',lambda *a:[{'id':10,'line_count':3}])
    monkeypatch.setattr(workflow,'snapshot_services',lambda *a:[ServiceCharge('تخلیه',None,D(271416447))])
    api.set_weight_storage(1,api.WeightStorageInput(group_weight_storage=True),{'id':1})
    inserted=cur.executemany.call_args.args[1]
    assert inserted[1]['price']==D(271416447)
    assert inserted[0]['line_no']==0
    conn.commit.assert_called_once()
