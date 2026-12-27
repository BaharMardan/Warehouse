from copy import deepcopy
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError
from app.services.exports import ExportInput, ExportIssue, calculate
from uuid import uuid4


def test_export_invoice_number_must_be_entered_manually():
    data = {'request_id':str(uuid4()), 'preview_hash':'a' * 64}
    with pytest.raises(ValidationError):
        ExportIssue(**data)
    for value in [None, '', ' ', 0]:
        with pytest.raises(ValidationError):
            ExportIssue(**data, invoice_number=value)
    assert ExportIssue(**data, invoice_number='۴۶').invoice_number == 46
from app.auth.permissions import effective_permissions


def test_export_permissions_separate_editing_issuing_and_finance():
    viewer = effective_permissions(is_admin=False, granted=['exports.view'])
    editor = effective_permissions(is_admin=False, granted=['exports.edit'])
    issuer = effective_permissions(is_admin=False, granted=['exports.issue'])
    finance = effective_permissions(is_admin=False, granted=['exports.reports'])
    assert 'exports.edit' not in viewer
    assert 'exports.issue' not in editor
    assert {'exports.view', 'exports.edit', 'exports.issue', 'invoice.view'} <= issuer
    assert 'exports.reports' not in issuer
    assert 'invoice.approve_print' not in issuer
    assert {'exports.view', 'exports.reports', 'invoice.approve_print'} <= finance
    assert 'exports.edit' not in finance


def input_data(**changes):
    return dict(owner_name='صاحب کالای دستی', plate='۱۲-الف-۳۴۵-۶۷', driver_name='راننده', driver_mobile='۰۹۱۲۳۴۵۶۷۸۹',
                kotazh='۱۲۳۴', declared_weight='۲۳٫۵', scale_weight='۰', record_date='2026-12-26', **changes)


def test_persian_decimal_weights_and_zero_scale_weight():
    row = ExportInput(**input_data())
    assert row.declared_weight == Decimal('23.5')
    assert row.scale_weight == 0
    assert row.kotazh == '1234'
    assert row.driver_mobile == '09123456789'
    assert row.plate == '12-الف-345-67'


@pytest.mark.parametrize('field,value', [('declared_weight', -1),
    ('scale_weight', -1), ('scale_weight', 'NaN'), ('declared_weight', 'Infinity'),
    ('record_date', '2026-02-31')])
def test_invalid_registration_is_rejected(field, value):
    data = input_data()
    data[field] = value
    with pytest.raises(ValidationError):
        ExportInput(**data)


def test_export_billing_rounds_tons_up_before_applying_rate():
    row = ExportInput(**input_data()).model_dump()
    settings = dict(export_operation_rate=Decimal('10'), system_service_rate=Decimal('100'), tax_rate=Decimal('10'))
    result = calculate(row, {'buyer_name': 'صاحب کالا'}, settings)
    assert [r['price'] for r in result['rows']] == ['100', '10', '11']
    assert result['total'] == '121'
    assert result['snapshot']['record']['scale_weight'] == '0'
    assert result['snapshot']['record']['record_date'] == '2026-12-26'
    assert Decimal(result['total']) == sum(Decimal(r['price']) for r in result['rows'])
    changed = deepcopy(settings)
    changed['export_operation_rate'] = Decimal('20')
    assert calculate(row, {'buyer_name': 'صاحب کالا'}, changed)['preview_hash'] != result['preview_hash']
    assert calculate(row, {'buyer_name': 'نام اصلاح‌شده'}, settings)['preview_hash'] != result['preview_hash']
    row['scale_weight'] = Decimal('1')
    assert calculate(row, {'buyer_name': 'صاحب کالا'}, settings)['preview_hash'] != result['preview_hash']


@pytest.mark.parametrize('weight,tons', [('42700', '43'), ('43000', '43'), ('43000.0001', '44'), ('0.1', '1')])
def test_whole_ton_boundaries(weight, tons):
    row = ExportInput(**input_data()).model_dump()
    row['declared_weight'] = Decimal(weight)
    result = calculate(row, {}, dict(export_operation_rate=860000, system_service_rate=0, tax_rate=0))
    assert result['snapshot']['billed_tons'] == tons
    assert Decimal(result['rows'][1]['price']) == Decimal(tons) * 860000
    assert '۱۰۰۰' in result['rows'][1]['note']


def test_zero_export_rate_is_supported_without_removing_tax_row():
    result = calculate(ExportInput(**input_data()).model_dump(), {},
                       dict(export_operation_rate=0, system_service_rate=0, tax_rate=0))
    assert result['total'] == '0'
    assert [r['kind'] for r in result['rows']] == ['system', 'service', 'tax']


def test_empty_export_header_is_valid_and_bills_zero_operations():
    row = ExportInput()
    assert all(value is None for value in row.model_dump().values())
    assert ExportInput(declared_weight='', driver_name=' ').driver_name is None
    result = calculate(row.model_dump(), {}, dict(export_operation_rate=860000, system_service_rate=100, tax_rate=10))
    assert result['rows'][1]['price'] == '0'
    assert result['total'] == '110'


@pytest.mark.parametrize('value', ['NaN', 'Infinity', '-1'])
def test_invalid_tariffs_are_not_billed(value):
    with pytest.raises(ValueError):
        calculate(ExportInput(**input_data()).model_dump(), {},
                  dict(export_operation_rate=value, system_service_rate=0, tax_rate=10))
