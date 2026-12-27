"""Export billing: exact decimal weights, snapshotted tariffs, whole-rial totals."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING
from hashlib import sha256
import json
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.services.invoice_number import ManualInvoiceNumber


def digits(value):
    return str(value).translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789'))


class ExportInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    owner_name: str | None = Field(default=None, max_length=250)
    owner_national_id: str | None = Field(default=None, max_length=100)
    owner_economic_code: str | None = Field(default=None, max_length=100)
    owner_phone: str | None = Field(default=None, max_length=100)
    owner_address: str | None = Field(default=None, max_length=550)
    vehicle_type: str | None = Field(default=None, max_length=100)
    plate: str | None = Field(default=None, max_length=80)
    driver_name: str | None = Field(default=None, max_length=200)
    driver_mobile: str | None = Field(default=None, max_length=30)
    kotazh: str | None = Field(default=None, max_length=100)
    declared_weight: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4, allow_inf_nan=False)
    scale_weight: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=4, allow_inf_nan=False)
    record_date: date | None = None

    @field_validator('*', mode='before')
    @classmethod
    def optional_empty(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator('plate', 'driver_mobile', 'kotazh', mode='before')
    @classmethod
    def normalize_text(cls, value):
        return digits(value).strip() if value is not None else None

    @field_validator('declared_weight', 'scale_weight', mode='before')
    @classmethod
    def normalize_weight(cls, value):
        return digits(value).replace('٫', '.').replace('٬', '').replace(',', '') if value not in (None, '') else None


class ExportCreate(ExportInput):
    request_id: UUID


class ExportIssue(ManualInvoiceNumber):
    model_config = ConfigDict(extra='forbid')
    invoice_number: int = Field(gt=0, le=999999999999999, strict=True)
    request_id: UUID
    preview_hash: str = Field(pattern=r'^[a-f0-9]{64}$')


def json_values(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: json_values(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_values(v) for v in value]
    return value


def calculate(record, owner, settings):
    required = ('export_operation_rate', 'system_service_rate', 'tax_rate')
    values = {key: Decimal(str(settings[key])) for key in required}
    if any(not value.is_finite() or value < 0 for value in values.values()):
        raise ValueError('نرخ‌های صادرات نامعتبر است')
    weight = Decimal(str(record.get('declared_weight') or 0))
    rial = lambda value: value.quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    tons = weight / Decimal('1000')
    billed_tons = tons.to_integral_value(rounding=ROUND_CEILING)
    operations = rial(billed_tons * values['export_operation_rate'])
    system = rial(values['system_service_rate'])
    tax = rial((system + operations) * values['tax_rate'] / 100)
    rows = [
        dict(kind='system', description='خدمات سیستمی', price=system, weight=None, quantity=None,
             note=f"مبلغ ثابت از تنظیمات = {system}"),
        dict(kind='service', description='عملیات صادرات', price=operations, weight=weight, quantity=None,
             note=f"{weight} کیلوگرم ÷ ۱۰۰۰ = {tons} تن؛ گرد به بالا: {billed_tons} تن × {values['export_operation_rate']} ریال = {operations}"),
        dict(kind='tax', description='مالیات بر ارزش افزوده', price=tax, weight=None, quantity=None,
             note=f"{values['tax_rate']}٪ × {system + operations} = {tax}"),
    ]
    snapshot = json_values(dict(record=record, owner=owner, settings=values, billing_basis='rounded_up_tons', billed_tons=billed_tons))
    result = json_values(dict(snapshot=snapshot, rows=rows, subtotal=system + operations, tax=tax,
                              total=system + operations + tax))
    result['preview_hash'] = sha256(json.dumps(result, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return result
