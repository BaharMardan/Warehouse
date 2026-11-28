"""The customs-value share of one linked tally row, as the invoice SQL applies it.

Volumetric cargo must follow the exact pallets taken from each row
(FA_RECEIPT_PALLETS / that row's pallet count), never the declared-weight share
and never the receipt's pallet count spread over every linked row. Weight and
container cargo keep the declared-weight share.
"""
import sqlite3

import pytest

from app.routers import receipt_workflow as api


def share(*, master="no", cargo="volumetric", row_pallets=10, number_pallet=None,
          receipt_pallets=4, weight=1000, weight_share=0.5, quantity_share=0.25):
    """Evaluate CUSTOMS_SHARE_SQL with one row. REAL columns keep Oracle's
    decimal division (SQLite would divide two integers into an integer)."""
    with sqlite3.connect(":memory:") as db:
        db.create_function("NVL", 2, lambda value, default: default if value is None else value)
        db.execute('CREATE TABLE d ("ROW_PALLETS" REAL, "NUMBER_PALLET" REAL, "WEIGHTE" REAL)')
        db.execute('CREATE TABLE m ("WEIGHT_SHARE" REAL, "QUANTITY_SHARE" REAL)')
        db.execute('CREATE TABLE h ("IS_MASTER" TEXT)')
        db.execute('CREATE TABLE t ("IS_VOLUMETRIC" TEXT)')
        db.execute('CREATE TABLE a ("PALLETS" REAL)')
        db.execute('INSERT INTO d VALUES (?, ?, ?)', (row_pallets, number_pallet, weight))
        db.execute('INSERT INTO m VALUES (?, ?)', (weight_share, quantity_share))
        db.execute('INSERT INTO h VALUES (?)', (master,))
        db.execute('INSERT INTO t VALUES (?)', (cargo,))
        db.execute('INSERT INTO a VALUES (?)', (receipt_pallets,))
        return db.execute("SELECT " + api.CUSTOMS_SHARE_SQL + " FROM a, d, m, h, t").fetchone()[0]


def test_volumetric_uses_the_pallets_taken_from_the_row_not_its_weight():
    assert share(row_pallets=10, receipt_pallets=4, weight=7_500, weight_share=0.9) == 0.4


def test_volumetric_rows_are_apportioned_one_by_one():
    # Same receipt, two rows: 3 of 5 pallets and 9 of 10.
    assert share(row_pallets=5, receipt_pallets=3) == 0.6
    assert share(row_pallets=10, receipt_pallets=9) == 0.9


def test_volumetric_row_with_no_pallets_has_no_value_share():
    assert share(row_pallets=0, receipt_pallets=0, weight=5_000, weight_share=0.8) == 0


def test_volumetric_legacy_cargo_flag_is_treated_as_volumetric():
    assert share(cargo="yes", row_pallets=10, receipt_pallets=4) == 0.4


def test_legacy_row_without_row_pallets_falls_back_to_number_pallet():
    assert share(row_pallets=None, number_pallet=8, receipt_pallets=2) == 0.25


def test_volumetric_row_without_a_saved_allocation_contributes_nothing():
    assert share(row_pallets=10, receipt_pallets=None) == 0


def test_weight_cargo_keeps_the_declared_weight_share():
    assert share(cargo="weight", weight_share=0.5, row_pallets=10, receipt_pallets=4) == 0.5


def test_container_cargo_keeps_the_declared_weight_share():
    assert share(cargo="container", weight_share=0.7, row_pallets=10, receipt_pallets=4) == 0.7


def test_row_without_weight_falls_back_to_the_linked_quantity_share():
    assert share(cargo="weight", weight=0, quantity_share=0.25) == 0.25


@pytest.mark.parametrize("cargo", ["volumetric", "weight", "container"])
def test_general_receipt_takes_its_rows_in_full(cargo):
    assert share(master="yes", cargo=cargo, receipt_pallets=1, weight_share=0.1) == 1


def test_receipt_customs_value_sums_each_rows_own_pallet_share():
    with sqlite3.connect(":memory:") as db:
        db.create_function("NVL", 2, lambda value, default: default if value is None else value)
        db.execute('''CREATE TABLE "FA_GHABZ_TALLY_SOURCE" ("RECEIPT_ID" INT, "TALLY_DETAIL_ID" INT,
            "WEIGHT_SHARE" REAL, "QUANTITY_SHARE" REAL)''')
        db.execute('''CREATE TABLE "FA_TALI_DETAILES" ("ID_TALI_DETAILS" INT,
            "ID_HEADERS_TALI" INT, "CUSTOMS_VALUE" REAL, "WEIGHTE" REAL,
            "ROW_PALLETS" REAL, "NUMBER_PALLET" REAL, "IS_DELETED" TEXT)''')
        db.execute('''CREATE TABLE "fa_ghabz_anbar_header" ("ID_ghabz" INT, "TALI_ID" INT,
            "IS_MASTER" TEXT, "IS_DELETED" TEXT)''')
        db.execute('CREATE TABLE "FA_TALI_HEADER" ("ID_TALI" INT, "IS_VOLUMETRIC" TEXT)')
        db.execute('CREATE TABLE "FA_RECEIPT_PALLETS" ("RECEIPT_ID" INT, "TALLY_DETAIL_ID" INT, "PALLETS" REAL)')
        db.execute('CREATE TABLE "FA_SORAT_HESAB_HEADER" ("ID_GHABZ_ANBAR" INT, "SORAT_IS_DELETED" TEXT)')

        db.execute('INSERT INTO "FA_TALI_HEADER" VALUES (10, \'volumetric\')')
        db.execute('''INSERT INTO "FA_TALI_DETAILES" VALUES
            (11, 10, 1000000000, 5000, 5, 9, \'no\'),
            (12, 10, 500000000, 0, 10, 9, \'no\')''')
        for receipt in (1, 2, 3, 4):
            db.execute('INSERT INTO "fa_ghabz_anbar_header" VALUES (?, 10, \'no\', \'no\')', (receipt,))
        # Receipt 1: 3/5 of row 11 and 5/10 of row 12. Receipt 2: the rest.
        # Receipt 4 has no saved allocation at all. The weight shares stay at 1
        # so a weight-based base would be obvious.
        db.executemany('INSERT INTO "FA_GHABZ_TALLY_SOURCE" VALUES (?, ?, 1, 1)',
                       [(1, 11), (1, 12), (2, 11), (2, 12), (3, 11), (4, 11)])
        db.executemany('INSERT INTO "FA_RECEIPT_PALLETS" VALUES (?, ?, ?)',
                       [(1, 11, 3), (1, 12, 5), (2, 11, 2), (2, 12, 5), (3, 11, 1)])
        for receipt in (1, 2):
            db.execute('INSERT INTO "FA_SORAT_HESAB_HEADER" VALUES (?, \'no\')', (receipt,))

        rows = {row[0]: row for row in
                db.execute(api.RECEIPT_CUSTOMS_SQL, {"tid": 10, "rid": 3}).fetchall()}
        # 1,000,000,000 x 3/5 + 500,000,000 x 5/10 and the remainder of row 11.
        assert rows[1][1] == pytest.approx(600_000_000 + 250_000_000)
        assert rows[2][1] == pytest.approx(400_000_000 + 250_000_000)
        assert rows[3][1] == pytest.approx(200_000_000)
        assert [rows[i][2] for i in (1, 2, 3)] == [0, 0, 0]

        missing = {row[0]: row for row in
                   db.execute(api.RECEIPT_CUSTOMS_SQL, {"tid": 10, "rid": 4}).fetchall()}
        assert missing[4][1] == pytest.approx(0)      # no exact share, no guess
        assert missing[4][2] == 1                     # one row without an allocation

        # Missing bases cannot silently contribute zero, even with a saved
        # allocation. Explicit zero is valid only with zero taken from the row.
        for base, allocated, invalid in [
            (None, 0, 1), (0, 0, 0), (5, 0, 0), (0, 1, 1),
            (5, 6, 1), (-1, 0, 1), (5, -1, 1),
        ]:
            db.execute('UPDATE "FA_TALI_DETAILES" SET "ROW_PALLETS"=?, "NUMBER_PALLET"=NULL WHERE "ID_TALI_DETAILS"=11', (base,))
            db.execute('UPDATE "FA_RECEIPT_PALLETS" SET "PALLETS"=? WHERE "RECEIPT_ID"=3', (allocated,))
            row = next(r for r in db.execute(api.RECEIPT_CUSTOMS_SQL, {'tid': 10, 'rid': 3}) if r[0] == 3)
            assert row[2] == invalid, (base, allocated)
            if not invalid:
                assert row[1] == 0
