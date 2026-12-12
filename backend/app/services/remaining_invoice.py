"""Pure remaining-cargo billing using the current storage rates and user-entered days."""
from dataclasses import asdict
from decimal import Decimal
import hashlib
import json
from uuid import UUID
from typing import Literal
from app.services.invoice_number import ManualInvoiceNumber
from pydantic import BaseModel, Field, ConfigDict
from app.services import storage_calc as sc, receipt_invoice as ri


class OtherServiceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_id: int = Field(gt=0, strict=True)
    quantity: Decimal = Field(gt=0, allow_inf_nan=False, max_digits=18, decimal_places=4)


class DemandInput(OtherServiceInput):
    pricing_type: Literal['off_hours','holiday'] = 'off_hours'


class SupplementaryServiceInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str | None = Field(default=None,max_length=200)
    amount: Decimal = Field(ge=0,allow_inf_nan=False,max_digits=18,decimal_places=0)


class RemainingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    other_services: list[OtherServiceInput] = Field(default_factory=list, max_length=100)
    demand_services: list[DemandInput] = Field(default_factory=list, max_length=100)
    supplementary_services: list[SupplementaryServiceInput] = Field(default_factory=list,max_length=100)
    days: int = Field(gt=0, strict=True)
    source_id: int = Field(gt=0)
    hscode: str = Field(min_length=1, max_length=100)
    kala_code: str = Field(min_length=1, max_length=50)
    amount: Decimal = Field(gt=0, allow_inf_nan=False, max_digits=18, decimal_places=4)
    insurance_percent: Decimal = Field(ge=0, le=100, allow_inf_nan=False, max_digits=7, decimal_places=4)


class RemainingCargoInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: int = Field(gt=0)
    hscode: str = Field(min_length=1, max_length=100)
    kala_code: str = Field(min_length=1, max_length=50)
    amount: Decimal = Field(gt=0, allow_inf_nan=False, max_digits=18, decimal_places=4)


class RemainingBatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rows: list[RemainingCargoInput] = Field(min_length=1, max_length=100)
    days: int = Field(gt=0, strict=True)
    insurance_percent: Decimal = Field(ge=0, le=100, allow_inf_nan=False, max_digits=7, decimal_places=4)
    other_services: list[OtherServiceInput] = Field(default_factory=list, max_length=100)
    demand_services: list[DemandInput] = Field(default_factory=list, max_length=100)
    supplementary_services: list[SupplementaryServiceInput] = Field(default_factory=list,max_length=100)


class RemainingBatchIssue(RemainingBatchInput, ManualInvoiceNumber):
    preview_hash: str = Field(min_length=64, max_length=64)
    request_id: UUID


class RemainingIssue(RemainingInput, ManualInvoiceNumber):
    preview_hash: str = Field(min_length=64, max_length=64)
    request_id: UUID


def serializable(value):
    return json.loads(json.dumps(value, default=str, ensure_ascii=False))


def calculate(*, payload: RemainingInput, source: dict, tariff: dict, cargo: str,
              settings: dict, original_id: int, original_insurance,
              receipt_id: int, tally_id: int, service_catalog=None, original_number=None, demand_catalog=None):
    if payload.source_id != int(source["id"]):
        raise ValueError("کالای انتخاب‌شده متعلق به این تالی نیست")
    if not payload.hscode.strip() or not payload.kala_code.strip():
        raise ValueError("HS Code و کد گروه کالا الزامی هستند")
    original_number = original_number or original_id
    cargo = ri.cargo_type(cargo)
    days = payload.days
    loc = sc.location(source.get("zarib_mahal"))
    capacity = {"118": 10, "120": 15}.get(str(tariff["kala_code"]))
    if cargo == "container" and capacity is not None:
        charge = sc.container_storage_charge(rate=tariff["storage_price"],
            excess_rate=tariff.get("excess_storage_price"), capacity_tons=capacity,
            weight_kg=payload.amount, share=Decimal(1), loc=loc, days=days)
    else:
        charge = sc.storage_charge(cargo, rate=tariff["storage_price"], loc=loc, days=days,
            weight_kg=payload.amount if cargo != "volumetric" else None,
            pallets=payload.amount if cargo == "volumetric" else None)
    storage = ri.InvoiceRow("storage", f"انبارداری باقی‌مانده — {source.get('description') or payload.hscode} (کد {payload.kala_code})",
        charge.amount, charge.note, quantity=payload.amount if cargo == "volumetric" else None,
        weight=payload.amount if cargo != "volumetric" else None)
    insurance_base = Decimal(str(original_insurance or 0))
    insurance_amount = sc.round_rial(insurance_base * payload.insurance_percent / 100)
    insurance = ri.InvoiceRow("insurance", "بیمه باقی‌مانده", insurance_amount,
        f"بیمه صورتحساب اصلی {original_number}: {sc.fmt(insurance_base)} × {sc.fmt(payload.insurance_percent)}٪ = {sc.fmt(insurance_amount)}")
    for name in ("system_service_rate", "tax_rate"):
        number = Decimal(str(settings.get(name)))
        if not number.is_finite() or number < 0:
            raise ValueError("تنظیمات خدمات سیستمی یا مالیات نامعتبر است")
    services, service_snapshot = [], []
    catalog = {int(item["id"]): item for item in (service_catalog or [])}
    for selected in payload.other_services:
        item = catalog.get(selected.service_id)
        if item is None:
            raise ValueError("خدمت انتخاب‌شده فعال نیست یا یافت نشد")
        rate = ri.to_decimal(item.get("price"))
        if rate is None or not rate.is_finite() or rate < 0:
            raise ValueError("تعرفهٔ سایر خدمات نامعتبر است")
        title = str(item.get("title") or "").strip()
        if not title:
            raise ValueError("نام خدمت ثبت نشده است")
        amount = sc.round_rial(rate * selected.quantity)
        services.append(ri.InvoiceRow("service", f"سایر خدمات — {title}", amount,
            f"{sc.fmt(rate)} × {sc.fmt(selected.quantity)} = {sc.fmt(amount)}",
            quantity=selected.quantity))
        service_snapshot.append({"service_id": selected.service_id, "title": title,
            "unit_price": rate, "quantity": selected.quantity, "amount": amount})
    demand_snapshot = []
    demands = {int(item['id']):item for item in (demand_catalog or [])}
    for selected in payload.demand_services:
        item = demands.get(selected.service_id)
        if item is None:
            raise ValueError('دیماند انتخاب‌شده فعال نیست یا یافت نشد')
        column = 'price_holiday' if selected.pricing_type == 'holiday' else 'price_gher_edari'
        rate = ri.to_decimal(item.get(column))
        if rate is None or not rate.is_finite() or rate < 0:
            raise ValueError('تعرفه دیماند انتخاب‌شده نامعتبر است')
        title = str(item.get('title') or '').strip()
        if not title:
            raise ValueError('عنوان دیماند ثبت نشده است')
        label = 'تعطیل' if selected.pricing_type == 'holiday' else 'خارج ساعات اداری'
        amount = sc.round_rial(rate * selected.quantity)
        services.append(ri.InvoiceRow('service',f'{ri.SERVICE_LABELS["diamound"]} — {title} ({label})',
            amount,f'{sc.fmt(rate)} × {sc.fmt(selected.quantity)} = {sc.fmt(amount)}',quantity=selected.quantity))
        demand_snapshot.append({'service_id':selected.service_id,'title':title,'pricing_type':selected.pricing_type,
            'unit_price':rate,'quantity':selected.quantity,'amount':amount})
    supplementary_snapshot = []
    for selected in payload.supplementary_services:
        name=(selected.name or '').strip()
        description=ri.SERVICE_LABELS['other_service'] + (f' ({name})' if name else '')
        services.append(ri.InvoiceRow('service',description,selected.amount,
            f'مبلغ واردشده: {sc.fmt(selected.amount)} ریال'))
        supplementary_snapshot.append({'name':name or None,'amount':selected.amount})
    rows, totals = ri.build_invoice(system_rate=settings["system_service_rate"], storage=[storage],
        services=services, tax_rate=settings["tax_rate"], insurance=insurance)
    snapshot = serializable({"inputs": payload.model_dump(include=set(RemainingInput.model_fields)),
        "other_services": service_snapshot, "demand_services": demand_snapshot,
        "supplementary_services": supplementary_snapshot, "source": source, "tariff": tariff, "cargo": cargo,
        "billed_days": days, "day_basis": "manual",
        "settings": settings, "original_invoice_id": original_id, "original_invoice_number": original_number, "original_insurance": insurance_base,
        "receipt_id": receipt_id, "tally_id": tally_id})
    result = {"rows": serializable([asdict(row) for row in rows]), "total": str(totals.payable),
              "subtotal": str(totals.subtotal), "tax": str(totals.tax), "snapshot": snapshot,
              "calc_note": f"صورتحساب باقی‌مانده؛ اصلی {original_number}؛ نوع بار: {ri.CARGO_LABELS[cargo]}؛ تعداد روز واردشده: {days} روز"}
    result["preview_hash"] = hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return result


def calculate_many(*, payload: RemainingBatchInput, sources: list[dict], tariffs: list[dict], **context):
    if len(sources) != len(payload.rows) or len(tariffs) != len(payload.rows):
        raise ValueError("اطلاعات تعرفه یا کالا کامل نیست")
    results = [calculate(payload=RemainingInput(**row.model_dump(), days=payload.days,
                         insurance_percent=payload.insurance_percent,
                         other_services=payload.other_services if index == 0 else [],
                         demand_services=payload.demand_services if index == 0 else [],
                         supplementary_services=payload.supplementary_services if index == 0 else []),
                         source=source, tariff=tariff, **context)
               for index, (row, source, tariff) in enumerate(zip(payload.rows, sources, tariffs))]
    storage = [ri.InvoiceRow(**{**item, "price": Decimal(item["price"]),
                  "quantity": Decimal(item["quantity"]) if item["quantity"] is not None else None,
                  "weight": Decimal(item["weight"]) if item["weight"] is not None else None})
               for result in results for item in result["rows"] if item["kind"] == "storage"]
    services = [ri.InvoiceRow(**{**item, "price": Decimal(item["price"]), "quantity": Decimal(item["quantity"]) if item["quantity"] is not None else None})
                for item in results[0]["rows"] if item["kind"] == "service"]
    insurance_item = next(item for item in results[0]["rows"] if item["kind"] == "insurance")
    insurance = ri.InvoiceRow(**{**insurance_item, "price": Decimal(insurance_item["price"])})
    rows, totals = ri.build_invoice(system_rate=context["settings"]["system_service_rate"], storage=storage,
        services=services, tax_rate=context["settings"]["tax_rate"], insurance=insurance)
    snapshot = {key: value for key, value in results[0]["snapshot"].items()
                if key not in ("inputs", "source", "tariff", "billed_days")}
    snapshot["inputs"] = serializable(payload.model_dump(include=set(RemainingBatchInput.model_fields)))
    snapshot["billed_days"] = payload.days
    snapshot["rows"] = [{"inputs": serializable(row.model_dump()), "source": source, "tariff": tariff}
                        for row, source, tariff in zip(payload.rows, sources, tariffs)]
    snapshot = serializable(snapshot)
    result = {"rows": serializable([asdict(row) for row in rows]), "total": str(totals.payable),
        "subtotal": str(totals.subtotal), "tax": str(totals.tax), "snapshot": snapshot,
        "calc_note": f"صورتحساب باقی‌مانده؛ اصلی {context.get('original_number') or context['original_id']}؛ نوع بار: {ri.CARGO_LABELS[snapshot['cargo']]}؛ " +
                     f"تعداد روز واردشده: {payload.days} روز"}
    result["preview_hash"] = hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return result
