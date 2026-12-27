"""Opt-in transaction tests; all business rows are rolled back, never committed.

Run locally after migration 0012 with WAREHOUSE_TEST_EXPORTS_ORACLE=1.
Oracle sequences/identities may advance, as on any rolled-back transaction.
"""
import os
from contextlib import contextmanager
from datetime import date
from uuid import uuid4

import pytest

pytestmark = pytest.mark.skipif(os.environ.get('WAREHOUSE_TEST_EXPORTS_ORACLE') != '1', reason='opt-in local Oracle test')


def test_export_lifecycle_with_print_approval_and_reports(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.auth.deps import get_current_user
    from app.auth.permissions import ALL_CODES
    from app.core.db import get_connection
    from app.routers import exports, invoice, invoice_print
    from app.services import receipt_db as db
    with get_connection() as connection:
        # Prevent endpoint commits; the entire scenario is one rolled-back transaction.
        class Transaction:
            def cursor(self):
                return connection.cursor()
            def commit(self):
                pass
        @contextmanager
        def shared_connection():
            yield Transaction()
        try:
            with connection.cursor() as cur:
                actor = db.one(cur, 'SELECT "ID" AS id FROM "FA_USERS" WHERE "IS_ACTIVE"=\'yes\' FETCH FIRST 1 ROWS ONLY')['id']
                cur.execute('''UPDATE "FA_APP_SETTINGS" SET "VALUE_NUMBER"=CASE "SETTING_KEY"
                    WHEN 'export_operation_rate' THEN 10 WHEN 'system_service_rate' THEN 100 WHEN 'tax_rate' THEN 10
                    ELSE "VALUE_NUMBER" END WHERE "SETTING_KEY" IN ('export_operation_rate','system_service_rate','tax_rate')''')
            for module in (exports, invoice, invoice_print):
                monkeypatch.setattr(module, 'get_connection', shared_connection)
            def fetch_one(sql, binds):
                with connection.cursor() as cur:
                    return db.one(cur, sql, binds)
            def fetch_all(sql, binds=None):
                with connection.cursor() as cur:
                    return db.rows(cur, sql, binds)
            monkeypatch.setattr(invoice, 'fetch_one', fetch_one)
            monkeypatch.setattr(invoice, 'fetch_all', fetch_all)
            app.dependency_overrides[get_current_user] = lambda: {'id': actor, 'permissions': ALL_CODES, 'is_admin': 'yes'}
            client = TestClient(app)
            today = client.get('/exports/today').json()['today']
            catalog = client.get('/admin/permissions')
            assert catalog.status_code == 200
            assert {p['code'] for p in catalog.json() if p['module'] == 'exports'} == {
                'exports.view', 'exports.edit', 'exports.delete', 'exports.issue', 'exports.reports'}
            body = dict(request_id=str(uuid4()), owner_name='صاحب کالای دستی', owner_national_id='1234567890',
                owner_phone='09123456789', owner_economic_code='1234', owner_address='نشانی دستی', vehicle_type='تریلی',
                plate='12-الف-345-67', driver_name='آزمون صادرات',
                driver_mobile='09123456789', kotazh='TEST-'+str(uuid4())[:8], declared_weight='23.5', scale_weight='0', record_date=today)
            created = client.post('/exports', json=body)
            assert created.status_code == 201, created.text
            eid = created.json()['id']
            assert client.post('/exports', json=body).json()['id'] == eid
            preview = client.post(f'/exports/{eid}/preview').json()
            number = 800000000000000 + uuid4().int % 99999999
            issue = dict(request_id=str(uuid4()), invoice_number=number, preview_hash=preview['preview_hash'])
            with connection.cursor() as cur:
                cur.execute('''UPDATE "FA_APP_SETTINGS" SET "VALUE_NUMBER"=11 WHERE "SETTING_KEY"='export_operation_rate' ''')
            assert client.post(f'/exports/{eid}/invoice', json=issue).status_code == 409
            preview = client.post(f'/exports/{eid}/preview').json()
            issue['preview_hash'] = preview['preview_hash']
            issued = client.post(f'/exports/{eid}/invoice', json=issue)
            assert issued.status_code == 201, issued.text
            iid = issued.json()['invoice_id']
            assert client.post(f'/exports/{eid}/invoice', json=issue).json()['invoice_id'] == iid
            assert client.post(f'/exports/{eid}/invoice', json={**issue, 'request_id': str(uuid4())}).status_code == 409
            changed = {k: v for k, v in body.items() if k != 'request_id'}
            assert client.put(f'/exports/{eid}', json=changed).status_code == 409
            saved = client.get(f'/invoice/{iid}').json()
            from export_live_migration import select_column, encode, decode
            with connection.cursor() as cur:
                cur.execute('SELECT ' + select_column({'name':'SNAPSHOT_JSON','type':'CLOB'}) +
                            ' FROM "FA_EXPORT_INVOICE" WHERE "INVOICE_ID"=:id', {'id':iid})
                snapshot_text = cur.fetchone()[0]
            assert isinstance(snapshot_text, str)
            assert decode(encode(snapshot_text)) == snapshot_text
            assert saved['export']['record']['plate'] == body['plate']
            assert saved['header']['buyer_name'] == body['owner_name']
            assert saved['grand_total'] == preview['total']
            assert client.get(f'/invoice/{iid}/print-data').status_code == 403
            assert client.post(f'/invoice/{iid}/print-request').json()['status'] == 'pending'
            inbox = client.get('/invoice-print-requests').json()
            assert any(item['invoice_id'] == iid and item['export_id'] == eid for item in inbox['items'])
            assert client.post(f'/invoice/{iid}/approve-print').json()['status'] == 'approved'
            assert client.get(f'/invoice/{iid}/print-data').status_code == 200
            report = client.get('/exports/reports/data', params=dict(start=today, end=today, kotazh=body['kotazh'], date_basis='invoice'))
            assert report.status_code == 200, report.text
            assert report.json()['totals']['invoices'] == 1
            assert report.json()['totals']['income'] == saved['grand_total']
            assert len(report.json()['income']['month']) == 1
            assert client.get('/exports/reports/data', params=dict(start=today, end=today, kotazh=body['kotazh'], plate='wrong')).json()['items'] == []
            assert len(client.get('/exports/reports/data', params=dict(start=today, end=today, kotazh=body['kotazh'], plate='12--345-')).json()['items']) == 1
            assert client.get('/exports/reports/data', params=dict(start='2026-01-02', end='2026-01-01')).status_code == 422
            assert client.delete(f'/invoice/{iid}').status_code == 204
            assert client.get(f'/exports/{eid}').json()['invoice_id'] is None
            assert client.get('/exports/reports/data', params=dict(start=today, end=today, kotazh=body['kotazh'])) .json()['totals']['income'] == '0'
            assert client.put(f'/exports/{eid}', json=changed).status_code == 200
            preview = client.post(f'/exports/{eid}/preview').json()
            reissue = client.post(f'/exports/{eid}/invoice', json=dict(request_id=str(uuid4()), invoice_number=number, preview_hash=preview['preview_hash']))
            assert reissue.status_code == 201, reissue.text
            second = reissue.json()['invoice_id']
            assert second != iid
            assert client.get(f'/invoice/{second}/print-status').json()['status'] == 'not_requested'
            client.post(f'/invoice/{second}/print-request')
            with connection.cursor() as cur:
                cur.execute('UPDATE "FA_INVOICE_PRINT_REQUEST" SET "DEADLINE_AT"=SYSDATE-1 WHERE "INVOICE_ID"=:id', {'id': second})
            assert client.get(f'/invoice/{second}/print-status').json()['status'] == 'auto_approved'
            assert client.get(f'/invoice/{second}/print-data').status_code == 200
            assert client.delete(f'/exports/{eid}').status_code == 204
            assert client.get(f'/exports/{eid}').status_code == 404
            assert client.get(f'/invoice/{second}/print-data').status_code == 404
            assert all(r['id'] != eid for r in client.get('/exports').json())
            blank = client.post('/exports', json={'request_id':str(uuid4())})
            assert blank.status_code == 201, blank.text
            bid = blank.json()['id']
            assert client.put(f'/exports/{bid}', json={'declared_weight':'0','scale_weight':'0'}).status_code == 200
            bp = client.post(f'/exports/{bid}/preview').json()
            manual_issue = {'request_id':str(uuid4()), 'preview_hash':bp['preview_hash']}
            assert client.post(f'/exports/{bid}/invoice',json=manual_issue).status_code == 422
            manual_issue['invoice_number'] = number + 1
            issued_blank = client.post(f'/exports/{bid}/invoice',json=manual_issue)
            assert issued_blank.status_code == 201, issued_blank.text
            assert client.post(f'/exports/{bid}/invoice',json=manual_issue).json() == issued_blank.json()
            assert client.delete(f'/exports/{bid}').status_code == 204
        finally:
            app.dependency_overrides.pop(get_current_user, None)
            connection.rollback()
