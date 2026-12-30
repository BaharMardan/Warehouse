"""Receipt-specific services never consume the shared tally service pool."""
import os
from contextlib import contextmanager
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.routers import ghabz
from app.services import receipt_invoice as ri
from app.services.income_report import classify_row


@pytest.mark.parametrize('amount', [-1, '1.5', 'NaN', 'Infinity', '1000000000000000'])
def test_invalid_amount_is_rejected(amount):
    with pytest.raises(ValidationError):
        ghabz.GhabzExtrasInput(supplementary_amount=amount)


def test_optional_name_and_explicit_zero():
    item = ghabz.GhabzExtrasInput(supplementary_name='  ', supplementary_amount=0)
    assert item.supplementary_name is None and item.supplementary_amount == 0
    with pytest.raises(ValidationError):
        ghabz.GhabzExtrasInput(supplementary_name='manual')


@pytest.mark.parametrize('ratio', ['0.25', '0.75'])
def test_full_receipt_charge_added_to_proportional_tally_service_and_taxed(ratio):
    shared = ri.service_rows([dict(line_no=1, description=ri.SERVICE_LABELS['other_service'],
        total=1000, amount=Decimal(1000) * Decimal(ratio))], Decimal(ratio))
    extra = ri.receipt_supplementary_rows(dict(is_master='no', supplementary_amount=2000,
                                              supplementary_name='  آزمون  '))
    assert extra[0].price == 2000
    assert extra[0].service_line is None
    assert extra[0].description == 'خدمات تکمیلی و غیر متعارف (آزمون)'
    assert classify_row(extra[0].kind, extra[0].description) == 'other_service'
    rows, totals = ri.build_invoice(system_rate=0, storage=[], services=shared + extra, tax_rate=10)
    expected = Decimal(1000) * Decimal(ratio) + 2000
    assert totals.subtotal == expected
    assert totals.tax == expected * Decimal('.1')
    assert totals.payable == expected * Decimal('1.1')


def test_absent_service_does_not_spread_to_other_receipts_and_zero_is_visible():
    assert ri.receipt_supplementary_rows({'is_master': 'no'}) == []
    assert ri.receipt_supplementary_rows(dict(is_master='yes', supplementary_amount=2000)) == []
    row, = ri.receipt_supplementary_rows(dict(is_master='no', supplementary_amount=0))
    assert row.description == 'خدمات تکمیلی و غیر متعارف' and row.price == 0


def extras_connection(monkeypatch, *, master='no', status='created', active=0):
    conn = MagicMock()
    cur = conn.cursor.return_value.__enter__.return_value
    cur.fetchone.side_effect = [(10,), ('weight', None), (master, 10, status), (active,)]
    conn.__enter__.return_value = conn
    monkeypatch.setattr(ghabz, 'get_connection', lambda: conn)
    return conn, cur


@pytest.mark.parametrize('master,status,active,code', [
    ('yes', 'created', 0, 422), ('no', 'finalized', 1, 409),
    ('no', 'invoice_issued', 0, 409), ('no', 'created', 1, 409),
])
def test_master_or_invoiced_service_cannot_be_changed(monkeypatch, master, status, active, code):
    conn, cur = extras_connection(monkeypatch, master=master, status=status, active=active)
    with pytest.raises(HTTPException) as exc:
        ghabz.update_ghabz_extras(1, ghabz.GhabzExtrasInput(supplementary_amount=100), {'id': 1})
    assert exc.value.status_code == code
    assert not any(call.args[0].lstrip().startswith('UPDATE') for call in cur.execute.call_args_list)
    conn.commit.assert_not_called()


@pytest.mark.parametrize('amount', [0, 2000, None])
@pytest.mark.parametrize('status', ['created', 'sent_to_keeper', 'finalized'])
def test_service_can_be_saved_or_cleared_before_invoice(monkeypatch, amount, status):
    conn, cur = extras_connection(monkeypatch, status=status)
    monkeypatch.setattr(ghabz, '_rows_with_columns', lambda _: [{'supplementary_amount': amount}])
    result = ghabz.update_ghabz_extras(1, ghabz.GhabzExtrasInput(
        supplementary_name='name' if amount is not None else None, supplementary_amount=amount), {'id': 1})
    update = next(call for call in cur.execute.call_args_list if call.args[0].startswith('UPDATE'))
    assert update.args[1]['supplementary_amount'] == amount
    assert '"PALLET_QUANTITY"' not in update.args[0]
    assert result['supplementary_amount'] == amount
    conn.commit.assert_called_once()


def test_finalized_receipt_still_rejects_pallet_changes(monkeypatch):
    conn, cur = extras_connection(monkeypatch, status='finalized')
    with pytest.raises(HTTPException) as exc:
        ghabz.update_ghabz_extras(1, ghabz.GhabzExtrasInput(
            supplementary_amount=100, pallet_quantity=1), {'id': 1})
    assert exc.value.status_code == 409
    assert not any(call.args[0].lstrip().startswith('UPDATE') for call in cur.execute.call_args_list)
    conn.commit.assert_not_called()


def test_invoice_preview_keeps_full_extra_and_changes_hash(monkeypatch):
    from datetime import date
    from app.routers import receipt_workflow as api
    from app.services import receipt_db as db
    current = dict(id=1, tally_id=10, is_master='no', allocation_ratio=Decimal('.25'),
                   pallet_quantity=None, supplementary_amount=2000, supplementary_name='name')
    tally = dict(is_volumetric='weight', date_unloading=date(2026, 12, 1),
                 date_cargo_exit=date(2026, 12, 2))
    monkeypatch.setattr(api, 'get_pool', lambda *a: [dict(line_no=1, price=1000, description=ri.SERVICE_LABELS['other_service'])])
    monkeypatch.setattr(db, 'validate_header_dates', lambda *a: None)
    monkeypatch.setattr(api, 'missing_customs', lambda *a: [])
    monkeypatch.setattr(api, 'insurance_cover', lambda *a: None)
    monkeypatch.setattr(ri, 'insurance_row', lambda *a, **k: None)
    def one(cur, sql, params=None):
        if sql == api.DEDUCTIONS_SQL: return {}
        if 'SUM(h."ALLOCATION_RATIO")' in sql: return {'ratio': 0}
        return None
    def rows(cur, sql, params=None):
        if sql == api.RECEIPT_STORAGE_SQL:
            return [dict(id=1, hscode='1', kala_code='101', storage_price=1,
                         zarib_mahal='انبارداری مسقف', weight_kg=1000)]
        if sql == api.INVOICE_SETTINGS_SQL:
            return [dict(setting_key='system_service_rate', value_number=0),
                    dict(setting_key='tax_rate', value_number=10)]
        return []
    monkeypatch.setattr(db, 'one', one)
    monkeypatch.setattr(db, 'rows', rows)
    invoice_rows, preview = api.calculate_invoice(MagicMock(), current, tally, None)
    services = [r for r in invoice_rows if r.kind == 'service']
    assert [r.price for r in services] == [250, 2000]
    assert [r.service_line for r in services] == [1, None]
    current['supplementary_amount'] = 3000
    _, changed = api.calculate_invoice(MagicMock(), current, tally, None)
    assert changed['preview_hash'] != preview['preview_hash']


@pytest.mark.skipif(os.environ.get('WAREHOUSE_TEST_RECEIPTS_ORACLE') != '1', reason='opt-in local Oracle transaction test')
def test_real_oracle_save_reload_before_invoice_and_invoice_guard(monkeypatch):
    from app.core.config import settings
    from app.core.db import get_connection
    from app.services import receipt_db as db
    from run_local_migrations import validate_local_target
    validate_local_target(settings.oracle_user, settings.oracle_dsn)
    with get_connection() as connection:
        class Transaction:
            def cursor(self): return connection.cursor()
            def commit(self): pass
        @contextmanager
        def shared_connection():
            yield Transaction()
        monkeypatch.setattr(ghabz, 'get_connection', shared_connection)
        try:
            with connection.cursor() as cur:
                receipt = db.one(cur, '''SELECT h."ID_ghabz" AS id FROM "fa_ghabz_anbar_header" h
                    WHERE h."IS_DELETED"='no' AND NVL(h."IS_MASTER",'no')='no'
                    AND NOT EXISTS (SELECT 1 FROM "FA_SORAT_HESAB_HEADER" i
                        WHERE i."ID_GHABZ_ANBAR"=h."ID_ghabz" AND NVL(i."SORAT_IS_DELETED",'no')='no')
                    FETCH FIRST 1 ROWS ONLY''')
                assert receipt, 'Local fixture needs a detailed receipt without an active invoice'
                rid = receipt['id']
                actor = db.one(cur, 'SELECT "ID" AS id FROM "FA_USERS" FETCH FIRST 1 ROWS ONLY')['id']
                cur.execute('''UPDATE "fa_ghabz_anbar_header" SET "WORKFLOW_STATUS"='created'
                    WHERE "ID_ghabz"=:rid''', {'rid': rid})
            for amount in (2500000, 0, None):
                payload = ghabz.GhabzExtrasInput(supplementary_name='آزمون' if amount is not None else None,
                                               supplementary_amount=amount)
                result = ghabz.update_ghabz_extras(rid, payload, {'id': actor})
                assert result['supplementary_amount'] == amount
                with connection.cursor() as cur:
                    current, _, _ = db.receipt(cur, rid)
                    assert current['supplementary_amount'] == amount
                    rows = ri.receipt_supplementary_rows(current)
                    assert len(rows) == (amount is not None)
                    if rows: assert rows[0].price == amount and rows[0].service_line is None
            with connection.cursor() as cur:
                cur.execute('''UPDATE "fa_ghabz_anbar_header" SET "WORKFLOW_STATUS"='finalized'
                    WHERE "ID_ghabz"=:rid''', {'rid': rid})
            saved = ghabz.update_ghabz_extras(rid, ghabz.GhabzExtrasInput(
                supplementary_name='پس از ثبت نهایی', supplementary_amount=230000), {'id': actor})
            assert saved['supplementary_amount'] == 230000
            with connection.cursor() as cur:
                current, _, _ = db.receipt(cur, rid)
                assert current['status'] == 'finalized' and current['supplementary_amount'] == 230000
                cur.execute('''UPDATE "fa_ghabz_anbar_header" SET "WORKFLOW_STATUS"='invoice_issued'
                    WHERE "ID_ghabz"=:rid''', {'rid': rid})
            with pytest.raises(HTTPException) as exc:
                ghabz.update_ghabz_extras(rid, ghabz.GhabzExtrasInput(supplementary_amount=1), {'id': actor})
            assert exc.value.status_code == 409
        finally:
            connection.rollback()
