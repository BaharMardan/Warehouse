"""Finalization reports the selected failing service and tolerates carrier padding."""
import math
import sqlite3

import pytest

from app.routers.receipt_workflow import STRIP_SQL
from app.services.receipt_invoice import service_charges, ServiceTariffError


def charges(**overrides):
    values = dict(other=[], strip=[], night=[], diamound=[], vehicle=[],
                  container_weights={}, excess_catalog={}, freight_rate=0, carrier_count=0)
    return service_charges(**{**values, **overrides})


@pytest.mark.parametrize('bad', [None, '', 'bad', -1, 'NaN', 'Infinity'])
def test_invalid_handling_price_names_service_and_carrier(bad):
    with pytest.raises(ServiceTariffError) as exc:
        charges(strip=[dict(service_kind='stuffing', pricing_type='loading',
                            loading_amount=bad, number_hamel=' TEST-1 ', number_service=1)])
    assert 'بارگیری' in str(exc.value)
    assert 'TEST-1' in str(exc.value)
    assert 'نرخ گروه کالای مرتبط' in str(exc.value)


def test_all_bad_categories_are_identified_and_zero_remains_valid():
    with pytest.raises(ServiceTariffError) as exc:
        charges(other=[dict(title='selected', price=None)], diamound=[dict(price='bad')])
    assert 'selected' in str(exc.value) and 'دیماند' in str(exc.value)
    assert charges(other=[dict(title='free', price=0, number_service=1)])


@pytest.mark.parametrize('goods_carrier,service_carrier', [(' TEST-1 ', 'TEST-1'),
    ('TEST-1', ' TEST-1 '), ('TEST-1', 'TEST-1')])
def test_actual_invoice_query_matches_carriers_with_outer_spaces(goods_carrier, service_carrier):
    with sqlite3.connect(':memory:') as conn:
        conn.row_factory = sqlite3.Row
        conn.create_function('NVL', 2, lambda v, default: default if v is None else v)
        conn.create_function('CEIL', 1, math.ceil)
        conn.executescript('''
            CREATE TABLE "FA_TALI_HEADER" ("ID_TALI" INTEGER, "IS_VOLUMETRIC" TEXT);
            CREATE TABLE "FA_TALI_DETAILES" ("ID_HEADERS_TALI" INTEGER, "NUMBER_HAMEL" TEXT,
                "WEIGHTE" REAL, "ROW_PALLETS" REAL, "NUMBER_PALLET" REAL,
                "CODE_GROUPE_KALA" INTEGER, "IS_DELETED" TEXT);
            CREATE TABLE "fa_kala_price" ("id_kala_price" INTEGER,
                "price_unloding" REAL, "price_loading" REAL);
            CREATE TABLE "fa_kala_strip" ("id_kala_strip" INTEGER, "code" TEXT,
                "title" TEXT, "normal" REAL, "non_standard" REAL, "dangerous" REAL);
            CREATE TABLE "fa_tali_kala_strip" ("id_tali_kala_strip" INTEGER,
                "pricing_type" TEXT, "service_kind" TEXT, "number_hamel" TEXT,
                "NUMBER_SERVICE" REAL, "code" TEXT, "kala_strip_id" INTEGER,
                "tali_id" INTEGER, "IS_DELETED" TEXT);
            INSERT INTO "FA_TALI_HEADER" VALUES (10, 'weight');
            INSERT INTO "fa_kala_price" VALUES (7, 100, 200);
        ''')
        conn.execute('INSERT INTO "FA_TALI_DETAILES" VALUES (10, ?, 22310, NULL, NULL, 7, \'no\')', (goods_carrier,))
        conn.execute('INSERT INTO "fa_tali_kala_strip" VALUES (1, \'loading\', \'stuffing\', ?, 1, NULL, NULL, 10, \'no\')', (service_carrier,))
        row = dict(conn.execute(STRIP_SQL, {'tid': 10}).fetchone())
        assert row['unloading_amount'] == 2300
        assert row['loading_amount'] == 4600
        result = charges(strip=[row])
        assert next(r for r in result if r.description == 'بارگیری').price == 4600
