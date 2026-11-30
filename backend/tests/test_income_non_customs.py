import json
import sqlite3
import pytest
from app.routers.reports import INCOME_ROWS_SQL


@pytest.mark.parametrize('marker,registered,created,expected', [
    (True,False,'2026-01-01',1),
    (False,True,'2026-01-01',0),
    (None,True,'2026-01-01',1),
    (None,False,'2026-01-01',0),
    (None,True,'2026-03-01',0),
])
def test_non_customs_marker_and_legacy_registration_match(marker,registered,created,expected):
    expression=INCOME_ROWS_SQL.split('CASE WHEN COALESCE(JSON_VALUE',1)[1].split(' AS is_non_customs',1)[0]
    expression='CASE WHEN COALESCE(JSON_VALUE'+expression
    expression=expression.replace("'$.non_customs' NULL ON ERROR", "'$.non_customs'")
    with sqlite3.connect(':memory:') as db:
        def json_value(value,path):
            marker=json.loads(value or '{}').get('non_customs')
            return None if marker is None else str(marker).lower()
        db.create_function('JSON_VALUE',2,json_value)
        db.execute('CREATE TABLE rem (SNAPSHOT_JSON TEXT,ORIGINAL_INVOICE_ID INT)')
        db.execute('CREATE TABLE s (ID_GHABZ_ANBAR INT,SORAT_CREATE_AT TEXT)')
        db.execute('CREATE TABLE FA_NON_CUSTOMS (RECEIPT_ID INT,ORIGINAL_INVOICE_ID INT,CREATED_AT TEXT)')
        db.execute('INSERT INTO rem VALUES (?,30)',(json.dumps({} if marker is None else {'non_customs':marker}),))
        db.execute("INSERT INTO s VALUES (7,'2026-02-01')")
        if registered: db.execute('INSERT INTO FA_NON_CUSTOMS VALUES (7,30,?)',(created,))
        assert db.execute('SELECT '+expression+' FROM rem,s').fetchone()[0]==expected
