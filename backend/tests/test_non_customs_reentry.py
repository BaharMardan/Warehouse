"""Re-entry, historical invoices and deletion of mistaken registrations."""
from datetime import date, datetime
from unittest.mock import MagicMock
import sqlite3

import pytest
from fastapi import HTTPException

from app.routers import non_customs as api
from app.services.non_customs import Registration


def candidate_database():
    db = sqlite3.connect(':memory:')
    db.create_function('NVL', 2, lambda value, fallback: fallback if value is None else value)
    db.create_function('GREATEST', -1, max)
    db.create_function('TRUNC', 1, lambda value: value)
    for table, columns in {
        'fa_ghabz_anbar_header': 'ID_ghabz INT, TALI_ID INT, GHABZ_NUMBER TEXT, IS_MASTER TEXT, IS_DELETED TEXT',
        'FA_TALI_HEADER': 'ID_TALI INT, TALI_NUMBER TEXT, IS_VOLUMETRIC TEXT, IS_DELETED TEXT, ID_PRODUCT_OWNEAR INT',
        'FA_GHABZ_TALLY_SOURCE': 'RECEIPT_ID INT, TALLY_DETAIL_ID INT, WEIGHT_SHARE REAL, QUANTITY_SHARE REAL',
        'FA_TALI_DETAILES': 'ID_TALI_DETAILS INT, ID_HEADERS_TALI INT, DESCRIPTION_KALA TEXT, ZARIB_MAHAL TEXT, HSCODE TEXT, NUMBER_HAMEL TEXT, WEIGHTE REAL, NUMBER_KALA REAL, ROW_PALLETS REAL, NUMBER_PALLET REAL, IS_DELETED TEXT',
        'FA_SORAT_HESAB_HEADER': 'ID_SORAT INT, ID_GHABZ_ANBAR INT, SORAT_CREATE_AT TEXT, SORAT_IS_DELETED TEXT',
        'FA_RECEIPT_PALLETS': 'RECEIPT_ID INT, TALLY_DETAIL_ID INT, PALLETS REAL',
        'FA_NON_CUSTOMS': 'RECEIPT_ID INT, SOURCE_ID INT, WEIGHT REAL, QUANTITY REAL, PALLETS REAL',
        'FA_NON_CUSTOMS_EXIT': 'RECEIPT_ID INT, SOURCE_ID INT, WEIGHT REAL, QUANTITY REAL, PALLETS REAL',
        'FA_REMAINING_INVOICE': 'INVOICE_ID INT',
        'FA_PRODUCT_OWNER': 'ID_OWNER INT, COMPANY_NAME TEXT, NAME TEXT, FAMILY TEXT',
        'FA_ghabz_anbar_DETAILES': 'ID_GHABZ_ANBAR_HEADAR INT, IS_DELETED TEXT',
    }.items():
        db.execute(f'CREATE TABLE "{table}" ({columns})')
    db.execute("INSERT INTO fa_ghabz_anbar_header VALUES (7,10,'1405_10_1','no','no')")
    db.execute("INSERT INTO FA_TALI_HEADER VALUES (10,'10','weight','no',NULL)")
    db.execute("INSERT INTO FA_GHABZ_TALLY_SOURCE VALUES (7,9,1,1)")
    db.execute("INSERT INTO FA_TALI_DETAILES VALUES (9,10,'goods','1.5','1234',NULL,100,20,5,NULL,'no')")
    db.execute("INSERT INTO FA_SORAT_HESAB_HEADER VALUES (30,7,'2026-01-01','yes')")
    db.execute('INSERT INTO FA_RECEIPT_PALLETS VALUES (7,9,5)')
    return db


def read_candidates(db):
    cur = db.execute(api.CANDIDATES_SQL)
    return [dict(zip([c[0] for c in cur.description], row)) for row in cur.fetchall()]


def test_fully_exited_row_with_cancelled_invoice_is_selectable_again():
    with candidate_database() as db:
        db.execute('INSERT INTO FA_NON_CUSTOMS VALUES (7,9,100,20,5)')
        db.execute('INSERT INTO FA_NON_CUSTOMS_EXIT VALUES (7,9,100,20,5)')
        row, = read_candidates(db)
        assert (row['weight'],row['quantity'],row['pallets']) == (100,20,5)
        assert row['invoice_id'] == 30
        assert row['current_weight'] == 0


def test_existing_stock_remains_selectable_but_only_free_capacity_can_be_added():
    with candidate_database() as db:
        db.execute('INSERT INTO FA_NON_CUSTOMS VALUES (7,9,100,20,5)')
        db.execute('INSERT INTO FA_NON_CUSTOMS_EXIT VALUES (7,9,40,8,2)')
        row, = read_candidates(db)
        assert (row['weight'],row['quantity'],row['pallets']) == (40,8,2)
        assert row['current_weight'] == 60


def test_prefer_active_original_invoice_and_exclude_remaining_invoices():
    with candidate_database() as db:
        db.execute("INSERT INTO FA_SORAT_HESAB_HEADER VALUES (31,7,'2026-01-02','no')")
        db.execute("INSERT INTO FA_SORAT_HESAB_HEADER VALUES (32,7,'2026-01-03','yes')")
        db.execute("INSERT INTO FA_SORAT_HESAB_HEADER VALUES (33,7,'2026-01-04','no')")
        db.execute('INSERT INTO FA_REMAINING_INVOICE VALUES (33)')
        row, = read_candidates(db)
        assert row['invoice_id'] == 31


def test_reentry_updates_totals_without_removing_exit_history(monkeypatch):
    cur = MagicMock()
    monkeypatch.setattr(api.db, 'rows', lambda *a: [{
        'receipt_id':7,'source_id':9,'tally_id':10,'invoice_id':31,
        'invoice_date':datetime(2026,1,1),'cargo':'weight',
        'weight':100,'quantity':20,'pallets':5,'current_weight':0,
        'current_quantity':0,'current_pallets':0}])
    api.insert_registrations(cur, [(7,Registration(source_id=9,weight=40,
        start_date=date(2026,1,2),settlement_confirmed=True))],date(2026,1,2),1,tally_id=10)
    sql, params = cur.execute.call_args.args
    assert 'MERGE INTO' in sql and 'n."WEIGHT"+:weight' in sql
    assert params['new_period'] == 1
    assert 'DELETE' not in sql


@pytest.mark.parametrize('found,exits,invoices,status', [
    (False,False,False,404), (True,True,False,None), (True,True,True,409),
    (True,False,True,409), (True,False,False,None),
])
def test_delete_checks_history_and_active_billing(monkeypatch,found,exits,invoices,status):
    conn = MagicMock()
    conn.__enter__.return_value = conn
    cur = conn.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(api,'get_connection',lambda:conn)
    lock=MagicMock()
    monkeypatch.setattr(api.db,'receipt',lock)
    def one(cursor,sql,params):
        flag = exits if 'FA_NON_CUSTOMS_EXIT' in sql else invoices if 'FA_REMAINING_INVOICE' in sql else found
        return {'found':1} if flag else None
    monkeypatch.setattr(api.db,'one',one)
    if status:
        with pytest.raises(HTTPException) as exc: api.delete_registration(7,9,{'id':1})
        assert exc.value.status_code == status
        conn.commit.assert_not_called()
        cur.execute.assert_not_called()
    else:
        assert api.delete_registration(7,9,{'id':1}) == {'deleted':True}
        conn.commit.assert_called_once()
        assert ('UPDATE' if exits else 'DELETE FROM') in cur.execute.call_args.args[0]
    lock.assert_called_once_with(cur,7,lock=True)


@pytest.mark.parametrize('exited,blocked', [(40,True),(100,False)])
def test_invoice_cancellation_checks_remaining_balance_not_registration_history(monkeypatch,exited,blocked):
    from app.routers import invoice
    with sqlite3.connect(':memory:') as data:
        data.create_function('NVL',2,lambda value,fallback:fallback if value is None else value)
        data.execute('CREATE TABLE FA_NON_CUSTOMS (RECEIPT_ID INT,SOURCE_ID INT,ORIGINAL_INVOICE_ID INT,WEIGHT REAL,QUANTITY REAL,PALLETS REAL)')
        data.execute('CREATE TABLE FA_NON_CUSTOMS_EXIT (RECEIPT_ID INT,SOURCE_ID INT,WEIGHT REAL,QUANTITY REAL,PALLETS REAL)')
        data.execute('CREATE TABLE FA_REMAINING_INVOICE (ORIGINAL_INVOICE_ID INT,INVOICE_ID INT)')
        data.execute('CREATE TABLE FA_SORAT_HESAB_HEADER (ID_SORAT INT,ID_GHABZ_ANBAR INT,SORAT_IS_DELETED TEXT)')
        data.execute("INSERT INTO FA_SORAT_HESAB_HEADER VALUES (30,7,'no')")
        data.execute('INSERT INTO FA_NON_CUSTOMS VALUES (7,9,30,100,0,0)')
        data.execute('INSERT INTO FA_NON_CUSTOMS_EXIT VALUES (7,9,?,0,0)',(exited,))
        conn=MagicMock();conn.__enter__.return_value=conn
        monkeypatch.setattr(invoice,'get_connection',lambda:conn)
        def one(cur,sql,params):
            if 'AS tally_id' in sql: return {'tally_id':10}
            if 'AS non_customs_count' not in sql: return {'id_tali':10}
            cursor=data.execute(sql.replace('FOR UPDATE',''),params)
            return dict(zip([c[0] for c in cursor.description],cursor.fetchone()))
        monkeypatch.setattr(invoice.db,'one',one)
        monkeypatch.setattr(invoice.db,'active_invoice_count',lambda *a:1)
        if blocked:
            with pytest.raises(HTTPException) as exc: invoice.cancel_invoice(30,{'id':1})
            assert exc.value.status_code==409
            conn.commit.assert_not_called()
        else:
            invoice.cancel_invoice(30,{'id':1})
            conn.commit.assert_called_once()


def test_delete_after_reentry_clears_only_balance_and_keeps_old_exits(monkeypatch):
    with candidate_database() as data:
        # 100 units were exited; another 40 were subsequently added by mistake.
        data.execute('INSERT INTO FA_NON_CUSTOMS VALUES (7,9,140,28,7)')
        data.execute('INSERT INTO FA_NON_CUSTOMS_EXIT VALUES (7,9,60,12,3)')
        data.execute('INSERT INTO FA_NON_CUSTOMS_EXIT VALUES (7,9,40,8,2)')
        conn=MagicMock();conn.__enter__.return_value=conn
        cur=conn.cursor.return_value.__enter__.return_value
        monkeypatch.setattr(api,'get_connection',lambda:conn)
        monkeypatch.setattr(api.db,'receipt',lambda *a,**kw:None)
        def one(cursor,sql,params):
            if 'FA_REMAINING_INVOICE' in sql: return None
            cursor=data.execute(sql.replace('FETCH FIRST 1 ROWS ONLY','LIMIT 1'),params)
            result=cursor.fetchone()
            return {'found':1} if result else None
        monkeypatch.setattr(api.db,'one',one)
        cur.execute.side_effect=lambda sql,params:data.execute(sql.replace('"FA_NON_CUSTOMS" n SET','"FA_NON_CUSTOMS" AS n SET'),params)
        assert api.delete_registration(7,9,{'id':1}) == {'deleted':True}
        assert data.execute('SELECT WEIGHT,QUANTITY,PALLETS FROM FA_NON_CUSTOMS').fetchone()==(100,20,5)
        assert data.execute('SELECT COUNT(*) FROM FA_NON_CUSTOMS_EXIT').fetchone()==(2,)
        row,=read_candidates(data)
        assert row['current_weight']==0
        assert (row['weight'],row['quantity'],row['pallets'])==(100,20,5)
        conn.commit.assert_called_once()
