from decimal import Decimal as D
from copy import deepcopy
from unittest.mock import MagicMock

import pytest

from app.services import receipt_invoice as ri


def line(**changes):
    return dict({'id': 1, 'hscode': '1234', 'goods_group': 1, 'kala_code': '101',
                 'storage_price': 100, 'zarib_mahal': 'انبارداری مسقف',
                 'weight_kg': D('11800.25'), 'quantity': D(2)}, **changes)


def test_sum_before_rounding_to_whole_tons_and_preserve_source_weights():
    lines = [line(), line(id=2)]
    before = deepcopy(lines)
    result = ri.storage_rows('weight', lines, 30, group_weight_storage=True)
    assert len(result) == 1
    assert result[0].price == D(100 * 24 * 30) * D('1.5')
    assert result[0].weight == D('23600.5')
    assert result[0].quantity == 4
    assert '24 تن' in result[0].note
    assert lines == before


def test_disabled_rounds_each_row_separately():
    result = ri.storage_rows('weight', [line(), line(id=2)], 30)
    assert len(result) == 2
    assert all('گرد به بالا 12 تن' in r.note for r in result)
    assert all(r.price == D(54000) for r in result)


def test_hs_and_location_both_must_match():
    result = ri.storage_rows('weight', [line(), line(hscode='5678'),
        line(zarib_mahal='انبارداری محوطه')], 30, group_weight_storage=True)
    assert len(result) == 3
    assert result[0].price == D(100 * 12 * 30) * D('1.5')
    assert result[2].price == D(100 * 12 * 30) * D('1.1')


def test_different_rates_in_one_group_are_rejected():
    with pytest.raises(ValueError, match='نرخ'):
        ri.storage_rows('weight', [line(), line(storage_price=200)], 30, group_weight_storage=True)


def test_exact_tons_are_not_rounded_to_an_extra_ton():
    result = ri.storage_rows('weight', [line(weight_kg=10000)], 30, group_weight_storage=True)
    assert result[0].price == D(45000)


def test_toggle_has_no_effect_on_volumetric_storage():
    lines = [line(pallets=2)]
    assert ri.storage_rows('volumetric', lines, 30, pallets=2, group_weight_storage=True) == ri.storage_rows('volumetric', lines, 30, pallets=2)


def test_setting_defaults_off_and_saves_without_changing_receipt_layout(monkeypatch):
    from app.routers import tally_header as api
    monkeypatch.setattr(api, 'fetch_one', lambda *a: {'enabled': None})
    assert api.get_weight_storage(10) == {'group_weight_storage': False}
    conn = MagicMock()
    cur = conn.__enter__.return_value.cursor.return_value.__enter__.return_value
    monkeypatch.setattr(api, 'get_connection', lambda: conn)
    monkeypatch.setattr(api.receipt_db, 'lock_tally', lambda *a: None)
    for chosen in (True, False):
        result = api.set_weight_storage(10, api.WeightStorageInput(group_weight_storage=chosen), {'id': 9})
        assert result == {'group_weight_storage': chosen}
        sql, params = next(call.args for call in reversed(cur.execute.call_args_list) if 'MERGE INTO' in call.args[0])
        assert 'SEPARATE_ROWS' not in sql
        assert params == {'tid': 10, 'value': 'yes' if chosen else 'no', 'actor': 9}
    assert conn.__enter__.return_value.commit.call_count == 2
