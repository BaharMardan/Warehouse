"""Repeated correction cycles restart suffixes without losing historical records."""
import importlib.util
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest

from app.services import ghabz_numbering as numbering


def migration():
    path = Path(__file__).parents[1] / 'migrations/versions/0016_receipt_reissue_numbers.py'
    spec = importlib.util.spec_from_file_location('receipt_reissue_migration', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def db():
    conn = sqlite3.connect(':memory:')
    conn.create_function('NVL', 2, lambda v, d: d if v is None else v, deterministic=True)
    conn.execute('''CREATE TABLE fa_ghabz_anbar_header (ID_ghabz INTEGER PRIMARY KEY,
        TALI_ID INTEGER, GHABZ_NUMBER TEXT, GHABZ_SEQ INTEGER, IS_MASTER TEXT, IS_DELETED TEXT)''')
    class IndexCursor:
        def execute(self, sql):
            if sql.startswith('CREATE UNIQUE INDEX'):
                conn.execute(sql)
        def fetchall(self): return []
    migration().upgrade(IndexCursor())
    yield conn
    conn.close()


class Cursor:
    def __init__(self, conn): self.conn = conn
    def execute(self, sql, params):
        if sql == numbering.LOCK_TALLY_SQL:
            self.result = (str(params['tali_id']), datetime(2026, 6, 9), None)
            self.cursor = None
        else:
            self.cursor = self.conn.execute(sql, params)
    def fetchone(self):
        return self.cursor.fetchone() if self.cursor else self.result


def insert_child(conn, tid=2344):
    number, sequence, _ = numbering.allocate_ghabz_number(Cursor(conn), tid)
    conn.execute('''INSERT INTO fa_ghabz_anbar_header
        (TALI_ID,GHABZ_NUMBER,GHABZ_SEQ,IS_MASTER,IS_DELETED) VALUES (?,?,?,'no','no')''',
        (tid, number, sequence))
    return number


def test_repeated_full_voids_restart_at_one_preserving_every_history_row(db):
    db.execute("INSERT INTO fa_ghabz_anbar_header VALUES (1,2344,'1405_2344',0,'yes','no')")
    for cycle in range(3):
        assert insert_child(db) == '1405_2344_1'
        assert insert_child(db) == '1405_2344_2'
        db.execute("UPDATE fa_ghabz_anbar_header SET IS_DELETED='yes' WHERE TALI_ID=2344 AND IS_MASTER='no'")
    assert insert_child(db) == '1405_2344_1'
    assert db.execute('SELECT COUNT(*) FROM fa_ghabz_anbar_header').fetchone()[0] == 8
    assert db.execute("SELECT COUNT(*) FROM fa_ghabz_anbar_header WHERE GHABZ_NUMBER='1405_2344_1'").fetchone()[0] == 4
    assert numbering.find_by_number(Cursor(db), '1405_2344_1')[2] == 'no'
    assert numbering.find_master(Cursor(db), 2344, '1405_2344')[0] == 1


def test_other_tallies_and_remaining_active_children_keep_their_sequence(db):
    assert insert_child(db, 100) == '1405_100_1'
    assert insert_child(db) == '1405_2344_1'
    assert insert_child(db) == '1405_2344_2'
    db.execute("UPDATE fa_ghabz_anbar_header SET IS_DELETED='yes' WHERE GHABZ_NUMBER='1405_2344_1'")
    assert insert_child(db) == '1405_2344_3'
    assert insert_child(db, 100) == '1405_100_2'


def test_database_rejects_live_sequence_and_number_duplicates(db):
    insert_child(db)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO fa_ghabz_anbar_header VALUES (9,2344,'other-number',1,'no','no')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO fa_ghabz_anbar_header VALUES (10,999,'1405_2344_1',2,'no','no')")


def test_deleted_master_keeps_its_slot_and_number(db):
    db.execute("INSERT INTO fa_ghabz_anbar_header VALUES (1,2344,'1405_2344',0,'yes','yes')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO fa_ghabz_anbar_header VALUES (2,2344,'other',0,'yes','no')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO fa_ghabz_anbar_header VALUES (3,999,'1405_2344',0,'yes','no')")
    assert insert_child(db) == '1405_2344_1'


@pytest.mark.skipif(os.environ.get('WAREHOUSE_TEST_RECEIPTS_ORACLE') != '1', reason='opt-in isolated local HR Oracle table')
def test_real_oracle_migration_and_repeated_number_reuse():
    import oracledb
    from app.core.config import settings
    from app.core.db import get_connection
    from run_local_migrations import validate_local_target
    validate_local_target(settings.oracle_user, settings.oracle_dsn)
    table = 'ZZ_RNUM_' + uuid4().hex[:8].upper()
    replacements = {
        'fa_ghabz_anbar_header': table,
        'UQ_FA_GHABZ_NUMBER': table + '_ON',
        'UQ_FA_GHABZ_TALI_SEQ': table + '_OS',
        'UQ_GHABZ_REISSUE_NUMBER': table + '_NN',
        'UQ_GHABZ_REISSUE_TALI_SEQ': table + '_NS',
    }
    with get_connection() as conn:
        with conn.cursor() as cur:
            created = False
            try:
                cur.execute(f'''CREATE TABLE "{table}" ("ID_ghabz" NUMBER PRIMARY KEY,
                    "TALI_ID" NUMBER, "GHABZ_NUMBER" VARCHAR2(100 CHAR), "GHABZ_SEQ" NUMBER,
                    "IS_MASTER" VARCHAR2(3 CHAR), "IS_DELETED" VARCHAR2(3 CHAR),
                    CONSTRAINT "{table}_ON" UNIQUE ("GHABZ_NUMBER"))''')
                created = True
                cur.execute(f'''CREATE UNIQUE INDEX "{table}_OS" ON "{table}" (
                    CASE WHEN "GHABZ_SEQ" IS NOT NULL THEN "TALI_ID" END,
                    CASE WHEN "GHABZ_SEQ" IS NOT NULL THEN "GHABZ_SEQ" END)''')
                class ProbeCursor:
                    def execute(self, sql):
                        for old, new in replacements.items(): sql = sql.replace(old, new)
                        cur.execute(sql)
                    def fetchall(self): return cur.fetchall()
                migration().upgrade(ProbeCursor())
                cur.execute(f'''INSERT INTO "{table}" VALUES (1,2344,'1405_2344',0,'yes','yes')''')
                for cycle in range(3):
                    for sequence in (1, 2):
                        cur.execute(numbering.NEXT_SEQUENCE_SQL.replace('fa_ghabz_anbar_header', table), {'tali_id': 2344})
                        assert cur.fetchone()[0] == sequence
                        cur.execute(f'''INSERT INTO "{table}" VALUES (:id,2344,:number_text,:seq,'no','no')''',
                                    {'id': 10 + cycle * 2 + sequence, 'number_text': f'1405_2344_{sequence}', 'seq': sequence})
                    # Live duplicates still fail, independently of the allocator.
                    with pytest.raises(oracledb.IntegrityError):
                        cur.execute(f'''INSERT INTO "{table}" VALUES (99,2344,'different',1,'no','no')''')
                    cur.execute(f'''UPDATE "{table}" SET "IS_DELETED"='yes' WHERE "GHABZ_SEQ">0''')
                with pytest.raises(oracledb.IntegrityError):
                    cur.execute(f'''INSERT INTO "{table}" VALUES (99,2344,'other-master',0,'yes','no')''')
                cur.execute(f'SELECT COUNT(*) FROM "{table}"')
                assert cur.fetchone()[0] == 7
            finally:
                conn.rollback()
                if created:
                    assert table.startswith('ZZ_RNUM_')
                    cur.execute(f'DROP TABLE "{table}" PURGE')
