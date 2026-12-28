# """One model + one make_crud_router() call per table.

# To add a simple table:
#   1. DESC the table (or read the column dump) - note pk + writable columns + their EXACT case.
#   2. Add a Pydantic model with the writable columns (lowercase field names = JSON keys).
#   3. Add a make_crud_router(...) call below and append the result to `crud_routers`.

# Casing rule: pk and audit names are passed EXACTLY as stored (UPPERCASE for the
# upper-named FA_ tables). For fields, the column defaults to FIELD.upper(); list any
# column whose stored name isn't that (lowercase/mixed-case, or a rename) in
# column_overrides with its exact spelling.
# """
# from decimal import Decimal
# from typing import Literal

# from pydantic import BaseModel, Field

# from app.crud.factory import make_crud_router, Audit
# from app.services.base import fetch_one


# # ----- FA_KALA : goods (standard uppercase table) -----
# class KalaInput(BaseModel):
#     name_kala: str | None = None
#     unite: str | None = None


# # ----- FA_ANBAR : warehouses (rename responsible -> NAME_MASOL) -----
# class AnbarInput(BaseModel):
#     name_anbar: str | None = None
#     address: str | None = None
#     responsible: str | None = None
#     phone: str | None = None


# # ----- FA_SYS_TERM_CATEGORIES : coding categories (prefixed audit column names) -----
# class TermCategoryInput(BaseModel):
#     key: str | None = None
#     title: str | None = None
#     parent_id: int | None = None
#     status: str | None = None
#     language: str | None = None


# # ----- fa_kala_price : storage price rows (lowercase table, mixed-case cols, FK id_kala) -----
# class KalaPriceInput(BaseModel):
#     id_kala: int | None = None            # FK -> FA_KALA (plain number for now)
#     goods_group: str | None = None        # گروه کالا (Table 1 row label, unit embedded)
#     storage_price: float | None = None    # انبارداری (Table 1 storage rate)
#     price_unloding: float | None = None   # تخلیه و بارگیری (Table 1 handling rate)
#     description: str | None = None
#     code: str | None = None
#     is_dangerous: str | None = None

# # ----- FA_TRANSPORT_COMPANY : transport companies -----
# class TransportCompanyInput(BaseModel):
#     company_name: str | None = None
#     address: str | None = None
#     phone: str | None = None
#     national_id: str | None = None
#     economic_code: str | None = None


# # ----- FA_REPRESENTATIVE_COMPANY : representatives linked to a company -----
# class CompanyRepresentativeInput(BaseModel):
#     id_company: int | None = None
#     name: str | None = None
#     family: str | None = None
#     national_code: str | None = None
#     mobile: str | None = None


# # ----- FA_TAGH_ANBAR : racks (standard + FK id_anbar) -----
# class TaghInput(BaseModel):
#     name_tagh: str | None = None
#     id_anbar: int | None = None
#     description: str | None = None


# # ----- FA_SYS_TERMS : coding terms (prefixed audit, like categories) -----
# class TermInput(BaseModel):
#     category_id: int | None = None
#     key: str | None = None
#     value: str | None = None
#     parent_id: int | None = None
#     status: str | None = None
#     order_no: int | None = None
#     description: str | None = None


# def prepare_term_create(params: dict) -> dict:
#     """Fill technical term fields while the operator only enters the title."""
#     category_id = params.get("category_id")
#     row = fetch_one(
#         """
#         SELECT
#             (
#                 SELECT NVL(MAX("SYS_TERM_ID"), 0) + 1
#                   FROM "FA_SYS_TERMS"
#             ) AS next_code,
#             (
#                 SELECT NVL(MAX("SYS_TERM_ORDER"), 0) + 1
#                   FROM "FA_SYS_TERMS"
#                  WHERE "SYS_TERM_CATEGORY_ID" = :category_id
#                    AND "SYS_TERM_IS_DELETED" = 'no'
#             ) AS next_order
#           FROM dual
#         """,
#         {"category_id": category_id},
#     )
#     params["key"] = str(row["next_code"]) if row else "1"
#     params["order_no"] = int(row["next_order"]) if row else 1

#     return params


# # ----- fa_kala_dangerous : dangerous-goods rates (numeric prices, no id_kala) -----
# class KalaDangerousInput(BaseModel):
#     code: str | None = None
#     title: str | None = None
#     storage_price: float | None = None    # انبارداری (Table storage rate)
#     price_30_day: float | None = None
#     price_60_day: float | None = None
#     price_90_day: float | None = None
#     price_unloding: float | None = None   # تخلیه و بارگیری (Table handling rate)
#     description: str | None = None


# # ----- fa_kala_diamound : demand rates (string prices; renamed columns) -----
# class KalaDiamoundInput(BaseModel):
#     code: str | None = None
#     title: str | None = None
#     price_gher_edari: str | None = None
#     price_holiday: str | None = None
#     description: str | None = None


# # ----- fa_kala_other_service : other-service rates (string price) -----
# class KalaOtherServiceInput(BaseModel):
#     code: str | None = None
#     title: str | None = None
#     price: str | None = None
#     description: str | None = None


# # ----- fa_kala_strip : strip/stuffing rates (normal/non-standard/dangerous strings) -----
# class KalaStripInput(BaseModel):
#     code: str | None = None
#     title: str | None = None
#     normal: str | None = None
#     non_standard: str | None = None
#     dangerous: str | None = None
#     description: str | None = None


# # ----- fa_kala_time_stop_vehicle : night-stop rates (string price) -----
# class KalaTimeStopInput(BaseModel):
#     code: str | None = None
#     title: str | None = None
#     price: str | None = None
#     description: str | None = None


# # ----- fa_kala_vehicle_enter_price : entry/yard fee (string price) -----
# class KalaVehicleEnterInput(BaseModel):
#     code: str | None = None
#     title: str | None = None
#     price: str | None = None
#     description: str | None = None


# # ----- FA_TALI_HEADER : tally shipment header -----
# # UPLOAD_DOCUMENT remains deferred. DESCRIPTION is exposed as plain text because
# # the Oracle connection is configured with fetch_lobs=False.
# class TaliHeaderInput(BaseModel):
#     number_karaneh: str | None = None       # شماره کارنه / ترانزیت
#     tracking_number: str | None = None      # شماره پیگیری
#     customs_procedure: Literal["واردات", "صادرات", "حمل یکسره"] | None = None
#     radef_marze: int | None = None          # ردیف مرزی
#     date_enter_marze: str | None = None     # تاریخ ورود به مرز (ISO date string)
#     date_unloading: str | None = None       # تاریخ تخلیه (ISO date string)
#     id_marze: int | None = None             # نام مرز ورودی → terms cat 1
#     id_company: int | None = None           # نام شرکت حمل → companies
#     id_respons_company: int | None = None   # نام نماینده شرکت حمل → companies
#     id_product_ownear: int | None = None    # صاحب کالا → owners (note: DB spelling)
#     owner_national_code: str | None = None  # کد ملی/شناسه ملی صاحب کالا، snapshot روی تالی
#     id_country: int | None = None           # مبدا حمل (کشور) → terms cat 2
#     number_bimeh: str | None = None         # شماره بیمه نامه
#     tali_number: str | None = None          # شماره تالی خودکار و پیوسته، مانند 1074
#     name_arzyab: str | None = None          # نام ارزیاب
#     number_barnameh: str | None = None      # شماره بارنامه
#     is_bimeh: str | None = None             # آیا بیمه دارد؟ (بله/خیر)
#     name_anbardar: str | None = None        # نام انبار دار
#     accepted_gomrok: str | None = None      # تایید گمرک
#     company_bimeh: str | None = None        # شرکت بیمه گر
#     description: str | None = None          # توضیحات چاپ تالی

# # ----- FA_TALI_DETAILES : tally goods-lines (master-detail under a header) -----
# class TaliDetailInput(BaseModel):
#     id_headers_tali: int                      # hidden parent link supplied by the page
#     id_anbar: int | None = None               # انبار → FA_ANBAR
#     id_tagh_anbar: int | None = None          # طاق → FA_TAGH_ANBAR
#     number_ghabze_anbar: int | None = None    # قبض انبار
#     code_groupe_kala: int | None = None        # کد گروه کالا
#     description_kala: str | None = None       # شرح کالا
#     hscode: str | None = None                 # Hscode
#     type_bastem: str | None = None            # نوع بسته‌بندی
#     number_kala: int | None = None             # تعداد
#     number_pallet: int | None = Field(default=None, ge=0)  # تعداد پالت
#     value_kala: Decimal | None = Field(default=None, ge=0)  # ارزش کالا
#     customs_value: Decimal | None = Field(default=None, ge=0)  # ارزش کالای گمرکی
#     insured_value: Decimal | None = Field(default=None, ge=0)  # ارزش کالای بیمه‌شده
#     insurance_expiry_date: str | None = None   # تاریخ اتمام بیمه (ISO)
#     weighte: float | None = None               # وزن اظهار
#     type_number_kantiner: str | None = None   # نوع و شماره حامل
#     number_ghabze_bskol: int | None = Field(default=None, ge=0)  # شماره قبض باسکول
#     weighte_baskol: float | None = None        # وزن باسکول
#     number_hamel: str | None = None           # شماره حامل
#     zarib_mahal: str | None   = None          # ضریب محل
#     container_type: str | None = None         # نوع کانتینر
#     container_number: str | None = None       # شماره کانتینر

# # ----- fa_tali_kala_diamound : demand-rate junction (tally ↔ diamound catalog) -----
# class TaliKalaDiamoundInput(BaseModel):
#     tali_id: int
#     kala_diamound_id: int | None = None
#     code: str | None = None
#     number_service: int | None = None
#     pricing_type: Literal["off_hours", "holiday"] | None = None
#     description: str | None = None

# # ----- fa_tali_kala_price -----
# class TaliKalaPriceInput(BaseModel):
#     tali_id: int
#     kala_price_id: int | None = None
#     code: str | None = None
#     description: str | None = None

# # ----- fa_tali_kala_dangerous -----
# class TaliKalaDangerousInput(BaseModel):
#     tali_id: int
#     kala_dangerous_id: int | None = None
#     code: str | None = None
#     description: str | None = None

# # ----- fa_tali_kala_other_service (has a count) -----
# class TaliKalaOtherServiceInput(BaseModel):
#     tali_id: int
#     kala_other_service_id: int | None = None
#     code: str | None = None
#     number_service: int | None = None
#     description: str | None = None

# # ----- fa_tali_kala_strip -----
# class TaliKalaStripInput(BaseModel):
#     tali_id: int
#     kala_strip_id: int | None = None
#     code: str | None = None
#     number_service: int | None = None
#     pricing_type: str | None = None   # normal | non_standard | dangerous (which rate column to bill)
#     description: str | None = None

# # ----- fa_tali_kala_time_stop_vehicle -----
# class TaliKalaTimeStopInput(BaseModel):
#     tali_id: int
#     kala_time_stop_vehicle_id: int | None = None
#     code: str | None = None
#     number_service: int | None = None
#     description: str | None = None

# # ----- fa_tali_kala_vehicle_enter_price -----
# class TaliKalaVehicleEnterInput(BaseModel):
#     tali_id: int
#     kala_vehicle_enter_price_id: int | None = None
#     code: str | None = None
#     number_service: int | None = None
#     description: str | None = None


# # ----- fa_ghabz_anbar_header : warehouse receipt header (BLOB/CLOB deferred) -----
# class GhabzHeaderInput(BaseModel):
#     number_ghabz: int | None = None
#     number_ghabz_uniqe: int | None = None
#     number_karaneh: str | None = None
#     number_tali: str | None = None
#     number_royea: str | None = None
#     number_kantiner: int | None = None
#     number_mantaghe_azad: int | None = None
#     date_unloading: str | None = None
#     number_mojavez_uuloading: int | None = None
#     id_marze: int | None = None
#     number_marze: int | None = None
#     date_enter_marze: str | None = None
#     id_country: int | None = None
#     weight: str | None = None
#     number_sanad: str | None = None
#     date_sanad: str | None = None
#     number_pigiri_anbar: int | None = None
#     status_bimeh: str | None = None
#     number_bimeh: str | None = None
#     id_company_bimeh: int | None = None
#     id_anbar: int | None = None
#     id_tagh_anbara: int | None = None
#     id_anbar_response: int | None = None
#     id_company: int | None = None
#     id_product_ownear: int | None = None
#     asnad_rasmi: str | None = None
#     name_anbardar: str | None = None
#     name_maneger: str | None = None
#     company_bimeh: str | None = None
#     tali_id: int | None = None


# # ----- FA_ghabz_anbar_DETAILES : receipt line items -----
# class GhabzDetailInput(BaseModel):
#     id_ghabz_anbar_headar: int
#     code_kala: int | None = None
#     code_kala_kantiner: int | None = None
#     description_kala: str | None = None
#     hscode: str | None = None
#     type_basteh: str | None = None
#     number_kala: int | None = None
#     number_kantiner: int | None = None
#     weighte_asnad: float | None = None
#     weighte_baskol: float | None = None
#     number_hamel: str | None = None
#     id_tagh_anbar: int | None = None
    
# crud_routers = [
#     make_crud_router(
#         prefix="/items", table="FA_KALA", pk="ID_KALA",
#         model=KalaInput, tag="kala", not_found="کالا یافت نشد",
#     ),
#     make_crud_router(
#         prefix="/anbar", table="FA_ANBAR", pk="ID_ANBAR",
#         model=AnbarInput, tag="anbar", not_found="انبار یافت نشد",
#         column_overrides={"responsible": "NAME_MASOL"},
#         order_by="SORT_ORDER",            # explicit display order, not the pk
#     ),
#     # /owners uses the custom transactional router in app.routers.owners because
#     # legal owners and their representatives are saved together.
#     make_crud_router(
#         prefix="/term-categories", table="FA_SYS_TERM_CATEGORIES", pk="SYS_TERM_CATEGORY_ID",
#         model=TermCategoryInput, tag="term_categories", not_found="دسته یافت نشد",
#         column_overrides={
#             "key": "SYS_TERM_CATEGORY_KEY",
#             "title": "SYS_TERM_CATEGORY_TITLE",
#             "parent_id": "SYS_TERM_CATEGORY_PARENT_ID",
#             "status": "SYS_TERM_CATEGORY_STATUS",
#             # language -> LANGUAGE (already FIELD.upper(), no override needed)
#         },
#         audit=Audit(
#             is_deleted="SYS_TERM_CATEGORY_IS_DELETED",
#             create_at="SYS_TERM_CATEGORY_CREATED_AT",
#             create_by="SYS_TERM_CATEGORY_CREATED_BY",
#             modify_at="SYS_TERM_CATEGORY_MODIFIED_AT",
#             modify_by="SYS_TERM_CATEGORY_MODIFIED_BY",
#         ),
#     ),
#     make_crud_router(
#         prefix="/kala-price", table="fa_kala_price", pk="id_kala_price",
#         model=KalaPriceInput, tag="kala_price", not_found="ردیف قیمت یافت نشد",
#         order_by="CODE",
#         column_overrides={
#             # columns the original devs stored lowercase -> quote them exactly as-is
#             "id_kala": "id_kala",
#             "goods_group": "goods_group",
#             "storage_price": "storage_price",
#             "price_unloding": "price_unloding",
#             # code/description/is_dangerous are UPPERCASE in the DB -> default handles them
#         },
#     ),
#     make_crud_router(
#         prefix="/transport-companies", table="FA_TRANSPORT_COMPANY", pk="ID_COMPANY",
#         model=TransportCompanyInput, tag="transport_companies", not_found="شرکت حمل و نقل یافت نشد",
#         order_by="COMPANY_NAME",
#     ),
#     make_crud_router(
#         prefix="/company-representatives", table="FA_REPRESENTATIVE_COMPANY", pk="ID_REPRE_COMPANY",
#         model=CompanyRepresentativeInput, tag="company_representatives", not_found="نماینده شرکت حمل‌ونقل یافت نشد",
#         order_by=["ID_COMPANY", "FAMILY", "NAME"],
#     ),
#     make_crud_router(
#         prefix="/tagh", table="FA_TAGH_ANBAR", pk="ID_TAGH",
#         model=TaghInput, tag="tagh", not_found="طاق یافت نشد",
#     ),
#     make_crud_router(
#         prefix="/terms", table="FA_SYS_TERMS", pk="SYS_TERM_ID",
#         model=TermInput, tag="terms", not_found="ترم یافت نشد",
#         column_overrides={
#             "category_id": "SYS_TERM_CATEGORY_ID",
#             "key": "SYS_TERM_KEY",
#             "value": "SYS_TERM_VALUE",
#             "parent_id": "SYS_TERM_PARENT_ID",
#             "status": "SYS_TERM_STATUS",
#             "order_no": "SYS_TERM_ORDER",
#             "description": "SYS_TERM_DESCRIPTION",
#         },
#         audit=Audit(
#             is_deleted="SYS_TERM_IS_DELETED",
#             create_at="SYS_TERM_CREATED_AT",
#             create_by="SYS_TERM_CREATED_BY",
#             modify_at="SYS_TERM_MODIFIED_AT",
#             modify_by="SYS_TERM_MODIFIED_BY",
#         ),
#         order_by=["SYS_TERM_CATEGORY_ID", "SYS_TERM_ORDER"],
#         prepare_create=prepare_term_create,
#     ),
#     make_crud_router(
#         prefix="/kala-dangerous", table="fa_kala_dangerous", pk="id_kala_dangerous",
#         model=KalaDangerousInput, tag="kala_dangerous", not_found="ردیف یافت نشد",
#         column_overrides={
#             "code": "code",
#             "storage_price": "storage_price",
#             "price_30_day": "price_30_day", "price_60_day": "price_60_day",
#             "price_90_day": "price_90_day", "price_unloding": "price_unloding",
#         },
#     ),
#     make_crud_router(
#         prefix="/kala-diamound", table="fa_kala_diamound", pk="id_kala_diamound",
#         model=KalaDiamoundInput, tag="kala_diamound", not_found="ردیف یافت نشد",
#         column_overrides={
#             "code": "code", "title": "title",
#             "price_gher_edari": "price_gher_edari", "price_holiday": "price_holiday",
#         },
#     ),
#     make_crud_router(
#         prefix="/kala-other-service", table="fa_kala_other_service", pk="id_kala_other_service",
#         model=KalaOtherServiceInput, tag="kala_other_service", not_found="ردیف یافت نشد",
#         column_overrides={"code": "code", "title": "title", "price": "price"},
#     ),
#     make_crud_router(
#         prefix="/kala-strip", table="fa_kala_strip", pk="id_kala_strip",
#         model=KalaStripInput, tag="kala_strip", not_found="ردیف یافت نشد",
#         column_overrides={
#             "code": "code", "title": "title", "normal": "normal",
#             "non_standard": "non_standard", "dangerous": "dangerous",
#         },
#     ),
#     make_crud_router(
#         prefix="/kala-time-stop", table="fa_kala_time_stop_vehicle", pk="id_kala_time_stop_vehicle",
#         model=KalaTimeStopInput, tag="kala_time_stop", not_found="ردیف یافت نشد",
#         column_overrides={"code": "code", "title": "title", "price": "price"},
#     ),
#     make_crud_router(
#         prefix="/kala-vehicle-enter", table="fa_kala_vehicle_enter_price", pk="id_kala_vehicle_enter_price",
#         model=KalaVehicleEnterInput, tag="kala_vehicle_enter", not_found="ردیف یافت نشد",
#         column_overrides={"code": "code", "title": "title", "price": "price"},
#     ),
#     # /tally-header has a dedicated router because its business number must be
#     # allocated atomically by the backend. See app/routers/tally_header.py.
#     make_crud_router(
#         prefix="/tally-details", table="FA_TALI_DETAILES", pk="ID_TALI_DETAILS",
#         model=TaliDetailInput, tag="tally_details", not_found="ردیف تالی یافت نشد",
#     ),
#     make_crud_router(
#         prefix="/tali-kala-diamound", table="fa_tali_kala_diamound", pk="id_tali_kala_diamound",
#         model=TaliKalaDiamoundInput, tag="tali_kala_diamound", not_found="ردیف دیماند یافت نشد",
#         column_overrides={
#             "tali_id": "tali_id",
#             "kala_diamound_id": "kala_diamound_id",
#             "code": "code",
#             "number_service": "NUMBER_SERVICE",
#             "pricing_type": "pricing_type",
#         },
#     ),

#     make_crud_router(
#         prefix="/tali-kala-price", table="fa_tali_kala_price", pk="id_tali_kala_price",
#         model=TaliKalaPriceInput, tag="tali_kala_price", not_found="ردیف قیمت یافت نشد",
#         column_overrides={"tali_id": "tali_id", "kala_price_id": "kala_price_id", "code": "code"},
#     ),
#     make_crud_router(
#         prefix="/tali-kala-dangerous", table="fa_tali_kala_dangerous", pk="id_tali_kala_dangerous",
#         model=TaliKalaDangerousInput, tag="tali_kala_dangerous", not_found="ردیف خطرناک یافت نشد",
#         column_overrides={"tali_id": "tali_id", "kala_dangerous_id": "kala_dangerous_id", "code": "code"},
#     ),
#     make_crud_router(
#         prefix="/tali-kala-other-service", table="fa_tali_kala_other_service", pk="id_tali_kala_other_service",
#         model=TaliKalaOtherServiceInput, tag="tali_kala_other_service", not_found="ردیف خدمات یافت نشد",
#         column_overrides={
#             "tali_id": "tali_id", "kala_other_service_id": "kala_other_service_id", "code": "code",
#             "number_service": "NUMBER_SERVICE",
#         },
#     ),
#     make_crud_router(
#         prefix="/tali-kala-strip", table="fa_tali_kala_strip", pk="id_tali_kala_strip",
#         model=TaliKalaStripInput, tag="tali_kala_strip", not_found="ردیف استریپ یافت نشد",
#         column_overrides={
#             "tali_id": "tali_id", "kala_strip_id": "kala_strip_id",
#             "code": "code", "number_service": "NUMBER_SERVICE", "pricing_type": "pricing_type",
#         },
#     ),
#     make_crud_router(
#         prefix="/tali-kala-time-stop", table="fa_tali_kala_time_stop_vehicle", pk="id_tali_kala_time_stop_vehicle",
#         model=TaliKalaTimeStopInput, tag="tali_kala_time_stop", not_found="ردیف توقف شبانه یافت نشد",
#         column_overrides={
#             "tali_id": "tali_id", "kala_time_stop_vehicle_id": "kala_time_stop_vehicle_id",
#             "code": "code", "number_service": "NUMBER_SERVICE",
#         },
#     ),
#     make_crud_router(
#         prefix="/tali-kala-vehicle-enter", table="fa_tali_kala_vehicle_enter_price", pk="id_tali_kala_vehicle_enter_price",
#         model=TaliKalaVehicleEnterInput, tag="tali_kala_vehicle_enter", not_found="ردیف ورود خودرو یافت نشد",
#         column_overrides={
#             "tali_id": "tali_id", "kala_vehicle_enter_price_id": "kala_vehicle_enter_price_id",
#             "code": "code", "number_service": "NUMBER_SERVICE",
#         },
#     ),
#     make_crud_router(
#         prefix="/ghabz-header", table="fa_ghabz_anbar_header", pk="ID_ghabz",
#         model=GhabzHeaderInput, tag="ghabz_header", not_found="قبض یافت نشد",
#         column_overrides={
#             "number_ghabz": "number_ghabz", "number_ghabz_uniqe": "number_ghabz_uniqe",
#             "number_tali": "NUMBER_tali", "number_royea": "number_royea",
#             "number_kantiner": "number_kantiner", "number_mantaghe_azad": "number_mantaghe_azad",
#             "number_mojavez_uuloading": "number_mojavez_uuloading", "number_marze": "number_MARZE",
#             "weight": "weight", "number_sanad": "number_sanad", "date_sanad": "date_sanad",
#             "number_pigiri_anbar": "number_pigiri_anbar", "status_bimeh": "status_BIMEH",
#             "id_company_bimeh": "ID_COMPANY_bimeh", "id_anbar": "ID_anbar",
#             "id_tagh_anbara": "ID_tagh_anbara", "id_anbar_response": "ID_anbar_response",
#             "asnad_rasmi": "asnad_rasmi", "name_maneger": "NAME_maneger",
#         },
#     ),
#     make_crud_router(
#         prefix="/ghabz-details", table="FA_ghabz_anbar_DETAILES", pk="ID_ghabz_anbar_DETAILS",
#         model=GhabzDetailInput, tag="ghabz_details", not_found="ردیف قبض یافت نشد",
#         column_overrides={
#             "code_kala": "code_kala", "code_kala_kantiner": "code_kala_kantiner",
#             "type_basteh": "TYPE_BASTEh", "number_kantiner": "NUMBER_KAntiner",
#             "weighte_asnad": "WEIGHTE_asnad",
#         },
#     ),
# ]

"""One model + one make_crud_router() call per table.

To add a simple table:
  1. DESC the table (or read the column dump) - note pk + writable columns + their EXACT case.
  2. Add a Pydantic model with the writable columns (lowercase field names = JSON keys).
  3. Add a make_crud_router(...) call below and append the result to `crud_routers`.
  4. Pass access= to say who may read, create, update and delete (see CrudAccess).

Casing rule: pk and audit names are passed EXACTLY as stored (UPPERCASE for the
upper-named FA_ tables). For fields, the column defaults to FIELD.upper(); list any
column whose stored name isn't that (lowercase/mixed-case, or a rename) in
column_overrides with its exact spelling.
"""
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from fastapi import HTTPException

from app.crud.factory import make_crud_router, Audit, CrudAccess, LOGGED_IN
from app.services.base import fetch_one


# ----- FA_KALA : goods (standard uppercase table) -----
class KalaInput(BaseModel):
    name_kala: str | None = None
    unite: str | None = None


# ----- FA_ANBAR : warehouses (rename responsible -> NAME_MASOL) -----
class AnbarInput(BaseModel):
    name_anbar: str | None = None
    address: str | None = None
    responsible: str | None = None
    phone: str | None = None


# ----- FA_SYS_TERM_CATEGORIES : coding categories (prefixed audit column names) -----
class TermCategoryInput(BaseModel):
    key: str | None = None
    title: str | None = None
    parent_id: int | None = None
    status: str | None = None
    language: str | None = None


# ----- fa_kala_price : storage price rows (lowercase table, mixed-case cols, FK id_kala) -----
class KalaPriceInput(BaseModel):
    id_kala: int | None = None            # FK -> FA_KALA (plain number for now)
    goods_group: str | None = None        # گروه کالا (Table 1 row label, unit embedded)
    storage_price: float | None = None    # انبارداری (Table 1 storage rate)
    price_loading: float | None = None
    price_unloding: float | None = None   # تخلیه و بارگیری (Table 1 handling rate)
    description: str | None = None
    code: str | None = None
    is_dangerous: str | None = None

# ----- FA_TRANSPORT_COMPANY : transport companies -----
class TransportCompanyInput(BaseModel):
    company_name: str | None = None
    address: str | None = None
    phone: str | None = None
    national_id: str | None = None
    economic_code: str | None = None


# ----- FA_REPRESENTATIVE_COMPANY : representatives linked to a company -----
class CompanyRepresentativeInput(BaseModel):
    id_company: int | None = None
    name: str | None = None
    family: str | None = None
    national_code: str | None = None
    mobile: str | None = None


# ----- FA_TAGH_ANBAR : racks (standard + FK id_anbar) -----
class TaghInput(BaseModel):
    name_tagh: str | None = None
    id_anbar: int | None = None
    description: str | None = None


# ----- FA_SYS_TERMS : coding terms (prefixed audit, like categories) -----
class TermInput(BaseModel):
    category_id: int | None = None
    key: str | None = None
    value: str | None = None
    parent_id: int | None = None
    status: str | None = None
    order_no: int | None = None
    description: str | None = None


def prepare_term_create(params: dict) -> dict:
    """Fill technical term fields while the operator only enters the title."""
    category_id = params.get("category_id")
    row = fetch_one(
        """
        SELECT
            (
                SELECT NVL(MAX("SYS_TERM_ID"), 0) + 1
                  FROM "FA_SYS_TERMS"
            ) AS next_code,
            (
                SELECT NVL(MAX("SYS_TERM_ORDER"), 0) + 1
                  FROM "FA_SYS_TERMS"
                 WHERE "SYS_TERM_CATEGORY_ID" = :category_id
                   AND "SYS_TERM_IS_DELETED" = 'no'
            ) AS next_order
          FROM dual
        """,
        {"category_id": category_id},
    )
    params["key"] = str(row["next_code"]) if row else "1"
    params["order_no"] = int(row["next_order"]) if row else 1

    return params


# ----- fa_kala_dangerous : dangerous-goods rates (numeric prices, no id_kala) -----
class KalaDangerousInput(BaseModel):
    code: str | None = None
    title: str | None = None
    storage_price: float | None = None    # انبارداری (Table storage rate)
    price_unloding: float | None = None   # تخلیه و بارگیری (Table handling rate)
    description: str | None = None


# ----- fa_kala_diamound : demand rates (string prices; renamed columns) -----
class KalaDiamoundInput(BaseModel):
    code: str | None = None
    title: str | None = None
    price_gher_edari: str | None = None
    price_holiday: str | None = None
    description: str | None = None


# ----- fa_kala_other_service : other-service rates (string price) -----
class KalaOtherServiceInput(BaseModel):
    code: str | None = None
    title: str | None = None
    price: str | None = None
    description: str | None = None


# ----- fa_kala_strip : strip/stuffing rates (normal/non-standard/dangerous strings) -----
class KalaStripInput(BaseModel):
    code: str | None = None
    title: str | None = None
    normal: str | None = None
    non_standard: str | None = None
    dangerous: str | None = None
    description: str | None = None


# ----- fa_kala_time_stop_vehicle : night-stop rates (string price) -----
class KalaTimeStopInput(BaseModel):
    code: str | None = None
    title: str | None = None
    price: str | None = None
    description: str | None = None


# ----- fa_kala_vehicle_enter_price : entry/yard fee (string price) -----
class KalaVehicleEnterInput(BaseModel):
    code: str | None = None
    title: str | None = None
    price: str | None = None
    description: str | None = None


# ----- FA_INSURANCE_COMPANY : insurance-company lookup used by tally headers -----
class InsuranceCompanyInput(BaseModel):
    name: str | None = None
    logo_url: str | None = None
    website_url: str | None = None
    description: str | None = None


# ----- FA_TALI_HEADER : tally shipment header -----
# UPLOAD_DOCUMENT remains deferred. DESCRIPTION is exposed as plain text because
# the Oracle connection is configured with fetch_lobs=False.
class TaliHeaderInput(BaseModel):
    date_cargo_exit: date | None = None  # تاریخ خروج بار
    prepayment: int | None = Field(default=None, ge=0, le=9007199254740991)
    discount: int | None = Field(default=None, ge=0, le=9007199254740991)  # تخفیف (ریال)
    has_transportation: Literal["yes", "no"] | None = None
    number_karaneh: str | None = None       # شماره کارنه / ترانزیت
    tracking_number: str | None = None      # شماره پیگیری
    customs_procedure: Literal["واردات", "صادرات", "حمل یکسره"] | None = None
    radef_marze: int | None = None          # ردیف مرزی
    date_enter_marze: str | None = None     # تاریخ ورود به مرز (ISO date string)
    date_unloading: str | None = None       # تاریخ تخلیه (ISO date string)
    id_marze: int | None = None             # نام مرز ورودی → terms cat 1
    id_company: int | None = None           # نام شرکت حمل → companies
    id_respons_company: int | None = None   # نام نماینده شرکت حمل → companies
    has_power_of_attorney: str | None = None
    power_of_attorney_validity: str | None = None
    id_product_ownear: int | None = None    # صاحب کالا → owners (note: DB spelling)
    owner_national_code: str | None = None  # کد ملی/شناسه ملی صاحب کالا، snapshot روی تالی
    id_country: int | None = None           # مبدا حمل (کشور) → terms cat 2
    number_bimeh: str | None = None         # شماره بیمه نامه
    sabt_sefaresh_number: str | None = None  # شماره ثبت سفارش، هم‌راستا خط‌به‌خط با NUMBER_BIMEH
    tali_number: str | None = None          # شماره تالی خودکار و پیوسته، مانند 1074
    name_arzyab: str | None = None          # نام ارزیاب
    number_barnameh: str | None = None      # شماره بارنامه
    is_bimeh: str | None = None             # آیا بیمه دارد؟ (بله/خیر)
    name_anbardar: str | None = None        # نام انبار دار
    accepted_gomrok: str | None = None      # تایید گمرک
    company_bimeh: str | None = None        # شرکت بیمه گر
    description: str | None = None          # توضیحات چاپ تالی

# ----- FA_TALI_DETAILES : tally goods-lines (master-detail under a header) -----
class TaliDetailInput(BaseModel):
    id_headers_tali: int                      # hidden parent link supplied by the page
    id_anbar: int | None = None               # انبار → FA_ANBAR
    id_tagh_anbar: int | None = None          # طاق → FA_TAGH_ANBAR
    number_ghabze_anbar: int | None = None    # قبض انبار
    code_groupe_kala: int | None = None        # کد گروه کالا
    description_kala: str | None = None       # شرح کالا
    hscode: str | None = None                 # Hscode
    type_bastem: str | None = None            # نوع بسته‌بندی
    number_kala: float | None = Field(default=None, ge=0, allow_inf_nan=False)             # تعداد
    number_pallet: int | None = Field(default=None, ge=0)  # تعداد پالت
    value_kala: Decimal | None = Field(default=None, ge=0)  # ارزش کالا
    customs_value: Decimal | None = Field(default=None, ge=0)  # ارزش کالای گمرکی
    insured_value: Decimal | None = Field(default=None, ge=0)  # ارزش کالای بیمه‌شده
    insurance_expiry_date: str | None = None   # تاریخ اتمام بیمه (ISO)
    weighte: float | None = None               # وزن اظهار
    type_number_kantiner: str | None = None   # نوع و شماره حامل
    number_ghabze_bskol: int | None = Field(default=None, ge=0)  # شماره قبض باسکول
    weighte_baskol: float | None = None        # وزن باسکول
    number_hamel: str | None = None           # شماره حامل
    zarib_mahal: str | None   = None          # ضریب محل
    container_type: str | None = None         # نوع کانتینر
    container_number: str | None = None       # شماره کانتینر

# ----- fa_tali_kala_diamound : demand-rate junction (tally ↔ diamound catalog) -----
class TaliKalaDiamoundInput(BaseModel):
    tali_id: int
    kala_diamound_id: int | None = None
    code: str | None = None
    number_service: int | None = None
    pricing_type: Literal["off_hours", "holiday"] | None = None
    description: str | None = None

# ----- fa_tali_kala_price -----
class TaliKalaPriceInput(BaseModel):
    tali_id: int
    kala_price_id: int | None = None
    code: str | None = None
    description: str | None = None

# ----- fa_tali_kala_dangerous -----
class TaliKalaDangerousInput(BaseModel):
    tali_id: int
    kala_dangerous_id: int | None = None
    code: str | None = None
    description: str | None = None

# ----- fa_tali_kala_other_service (has a count) -----
class TaliKalaOtherServiceInput(BaseModel):
    tali_id: int
    kala_other_service_id: int | None = None
    code: str | None = None
    number_service: int | None = None
    description: str | None = None
    custom_name: str | None = Field(default=None,max_length=200)
    custom_amount: Decimal | None = Field(default=None,ge=0,allow_inf_nan=False,max_digits=18,decimal_places=0)

    @model_validator(mode='after')
    def validate_manual_service(self):
        if self.custom_amount is not None and self.kala_other_service_id is not None:
            raise ValueError('خدمات تکمیلی و غیر متعارف نباید به تعرفه ثابت متصل باشد')
        if self.custom_name and self.custom_amount is None:
            raise ValueError('مبلغ خدمات تکمیلی و غیر متعارف الزامی است')
        return self

# ----- fa_tali_kala_strip -----
class TaliKalaStripInput(BaseModel):
    tali_id: int
    kala_strip_id: int | None = None
    code: str | None = None
    number_hamel: str | None = None
    number_service: int | None = None
    service_kind: Literal["strip", "stuffing", "crane"] = "strip"
    pricing_type: str | None = None   # normal | non_standard | dangerous (which rate column to bill)
    description: str | None = None

# ----- fa_tali_kala_time_stop_vehicle -----
class TaliKalaTimeStopInput(BaseModel):
    tali_id: int
    kala_time_stop_vehicle_id: int | None = None
    code: str | None = None
    number_service: int | None = None
    description: str | None = None

# ----- fa_tali_kala_vehicle_enter_price -----
class TaliKalaVehicleEnterInput(BaseModel):
    tali_id: int
    kala_vehicle_enter_price_id: int | None = None
    code: str | None = None
    number_service: int | None = None
    description: str | None = None


# ----- fa_ghabz_anbar_header : warehouse receipt header (BLOB/CLOB deferred) -----
class GhabzHeaderInput(BaseModel):
    number_ghabz: int | None = None
    number_ghabz_uniqe: int | None = None
    number_karaneh: str | None = None
    number_tali: str | None = None
    number_royea: str | None = None
    number_kantiner: int | None = None
    number_mantaghe_azad: int | None = None
    date_unloading: str | None = None
    number_mojavez_uuloading: int | None = None
    id_marze: int | None = None
    number_marze: int | None = None
    date_enter_marze: str | None = None
    id_country: int | None = None
    weight: str | None = None
    number_sanad: str | None = None
    date_sanad: str | None = None
    number_pigiri_anbar: int | None = None
    status_bimeh: str | None = None
    number_bimeh: str | None = None
    id_company_bimeh: int | None = None
    id_anbar: int | None = None
    id_tagh_anbara: int | None = None
    id_anbar_response: int | None = None
    id_company: int | None = None
    id_product_ownear: int | None = None
    asnad_rasmi: str | None = None
    name_anbardar: str | None = None
    name_maneger: str | None = None
    company_bimeh: str | None = None
    description: str | None = None
    tali_id: int | None = None


# ----- FA_ghabz_anbar_DETAILES : receipt line items -----
class GhabzDetailInput(BaseModel):
    id_ghabz_anbar_headar: int
    code_kala: int | None = None
    code_kala_kantiner: int | None = None
    description_kala: str | None = None
    hscode: str | None = None
    type_basteh: str | None = None
    number_kala: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    number_kantiner: int | None = None
    weighte_asnad: float | None = None
    weighte_baskol: float | None = None
    number_hamel: str | None = None
    id_tagh_anbar: int | None = None
    
# Who may call each generated endpoint (see CrudAccess in app/crud/factory.py).
# Lookup tables feed the dropdowns on the tally and receipt forms, so every
# logged-in user reads them; only base-data editors change them.
LOOKUP_ACCESS = CrudAccess.read_write(read=LOGGED_IN, write="base_data.edit")
# Goods lines and service rows are part of the tally they belong to.
TALLY_PART_ACCESS = CrudAccess.read_write(read="tally.view", write="tally.edit")
# The five service sections are the warehouse keeper's part of a tally.
TALLY_SERVICE_ACCESS = CrudAccess.read_write(read="tally.view", write="tally.services")
# Receipt rows: adding one is issuing; changing or removing one is editing.
GHABZ_PART_ACCESS = CrudAccess(
    read="ghabz.view",
    create="ghabz.issue",
    update="ghabz.edit",
    delete="ghabz.edit",
)

def reject_manual_receipt(params: dict) -> dict:
    """Receipts are issued from the tally page (POST /ghabz/from-tally/...), which
    numbers them, draws against the tally's allotments and requires the warehouse
    keeper to have returned the tally. A bare header created here would skip all
    three, so the generic create is refused."""
    raise HTTPException(status_code=409, detail="قبض انبار فقط از صفحه تالی صادر می‌شود")

crud_routers = [
    make_crud_router(
        prefix="/items", table="FA_KALA", pk="ID_KALA",
        model=KalaInput, tag="kala", not_found="کالا یافت نشد",
        access=LOOKUP_ACCESS,
    ),
    make_crud_router(
        prefix="/anbar", table="FA_ANBAR", pk="ID_ANBAR",
        model=AnbarInput, tag="anbar", not_found="انبار یافت نشد",
        access=LOOKUP_ACCESS,
        column_overrides={"responsible": "NAME_MASOL"},
        order_by="SORT_ORDER",            # explicit display order, not the pk
    ),
    # /owners uses the custom transactional router in app.routers.owners because
    # legal owners and their representatives are saved together.
    make_crud_router(
        prefix="/term-categories", table="FA_SYS_TERM_CATEGORIES", pk="SYS_TERM_CATEGORY_ID",
        model=TermCategoryInput, tag="term_categories", not_found="دسته یافت نشد",
        access=LOOKUP_ACCESS,
        column_overrides={
            "key": "SYS_TERM_CATEGORY_KEY",
            "title": "SYS_TERM_CATEGORY_TITLE",
            "parent_id": "SYS_TERM_CATEGORY_PARENT_ID",
            "status": "SYS_TERM_CATEGORY_STATUS",
            # language -> LANGUAGE (already FIELD.upper(), no override needed)
        },
        audit=Audit(
            is_deleted="SYS_TERM_CATEGORY_IS_DELETED",
            create_at="SYS_TERM_CATEGORY_CREATED_AT",
            create_by="SYS_TERM_CATEGORY_CREATED_BY",
            modify_at="SYS_TERM_CATEGORY_MODIFIED_AT",
            modify_by="SYS_TERM_CATEGORY_MODIFIED_BY",
        ),
    ),
    make_crud_router(
        prefix="/kala-price", table="fa_kala_price", pk="id_kala_price",
        model=KalaPriceInput, tag="kala_price", not_found="ردیف قیمت یافت نشد",
        access=LOOKUP_ACCESS,
        order_by="CODE",
        column_overrides={
            # columns the original devs stored lowercase -> quote them exactly as-is
            "id_kala": "id_kala",
            "goods_group": "goods_group",
            "storage_price": "storage_price",
            "price_unloding": "price_unloding", "price_loading": "price_loading",
            # code/description/is_dangerous are UPPERCASE in the DB -> default handles them
        },
    ),
    make_crud_router(
        prefix="/transport-companies", table="FA_TRANSPORT_COMPANY", pk="ID_COMPANY",
        model=TransportCompanyInput, tag="transport_companies", not_found="شرکت حمل و نقل یافت نشد",
        access=LOOKUP_ACCESS,
        order_by="COMPANY_NAME",
    ),
    make_crud_router(
        prefix="/company-representatives", table="FA_REPRESENTATIVE_COMPANY", pk="ID_REPRE_COMPANY",
        model=CompanyRepresentativeInput, tag="company_representatives", not_found="نماینده شرکت حمل‌ونقل یافت نشد",
        access=LOOKUP_ACCESS,
        order_by=["ID_COMPANY", "FAMILY", "NAME"],
    ),
    make_crud_router(
        prefix="/tagh", table="FA_TAGH_ANBAR", pk="ID_TAGH",
        model=TaghInput, tag="tagh", not_found="طاق یافت نشد",
        access=LOOKUP_ACCESS,
    ),
    make_crud_router(
        prefix="/terms", table="FA_SYS_TERMS", pk="SYS_TERM_ID",
        model=TermInput, tag="terms", not_found="ترم یافت نشد",
        access=LOOKUP_ACCESS,
        column_overrides={
            "category_id": "SYS_TERM_CATEGORY_ID",
            "key": "SYS_TERM_KEY",
            "value": "SYS_TERM_VALUE",
            "parent_id": "SYS_TERM_PARENT_ID",
            "status": "SYS_TERM_STATUS",
            "order_no": "SYS_TERM_ORDER",
            "description": "SYS_TERM_DESCRIPTION",
        },
        audit=Audit(
            is_deleted="SYS_TERM_IS_DELETED",
            create_at="SYS_TERM_CREATED_AT",
            create_by="SYS_TERM_CREATED_BY",
            modify_at="SYS_TERM_MODIFIED_AT",
            modify_by="SYS_TERM_MODIFIED_BY",
        ),
        order_by=["SYS_TERM_CATEGORY_ID", "SYS_TERM_ORDER"],
        prepare_create=prepare_term_create,
    ),
    make_crud_router(
        prefix="/kala-dangerous", table="fa_kala_dangerous", pk="id_kala_dangerous",
        model=KalaDangerousInput, tag="kala_dangerous", not_found="ردیف یافت نشد",
        access=LOOKUP_ACCESS,
        column_overrides={
            "code": "code",
            "storage_price": "storage_price",
            "price_unloding": "price_unloding", "price_loading": "price_loading",
        },
    ),
    make_crud_router(
        prefix="/kala-diamound", table="fa_kala_diamound", pk="id_kala_diamound",
        model=KalaDiamoundInput, tag="kala_diamound", not_found="ردیف یافت نشد",
        access=LOOKUP_ACCESS,
        column_overrides={
            "code": "code", "title": "title",
            "price_gher_edari": "price_gher_edari", "price_holiday": "price_holiday",
        },
    ),
    make_crud_router(
        prefix="/kala-other-service", table="fa_kala_other_service", pk="id_kala_other_service",
        model=KalaOtherServiceInput, tag="kala_other_service", not_found="ردیف یافت نشد",
        access=LOOKUP_ACCESS,
        column_overrides={"code": "code", "title": "title", "price": "price"},
    ),
    make_crud_router(
        prefix="/kala-strip", table="fa_kala_strip", pk="id_kala_strip",
        model=KalaStripInput, tag="kala_strip", not_found="ردیف یافت نشد",
        access=LOOKUP_ACCESS,
        column_overrides={
            "code": "code", "title": "title", "normal": "normal",
            "non_standard": "non_standard", "dangerous": "dangerous",
        },
    ),
    make_crud_router(
        prefix="/kala-time-stop", table="fa_kala_time_stop_vehicle", pk="id_kala_time_stop_vehicle",
        model=KalaTimeStopInput, tag="kala_time_stop", not_found="ردیف یافت نشد",
        access=LOOKUP_ACCESS,
        column_overrides={"code": "code", "title": "title", "price": "price"},
    ),
    make_crud_router(
        prefix="/kala-vehicle-enter", table="fa_kala_vehicle_enter_price", pk="id_kala_vehicle_enter_price",
        model=KalaVehicleEnterInput, tag="kala_vehicle_enter", not_found="ردیف یافت نشد",
        access=LOOKUP_ACCESS,
        column_overrides={"code": "code", "title": "title", "price": "price"},
    ),
    make_crud_router(
        prefix="/insurance-companies", table="FA_INSURANCE_COMPANY", pk="ID_INSURANCE_COMPANY",
        model=InsuranceCompanyInput, tag="insurance_companies", not_found="شرکت بیمه یافت نشد",
        access=LOOKUP_ACCESS,
        order_by="NAME",
    ),
    # /tally-header has a dedicated router because its business number must be
    # allocated atomically by the backend. See app/routers/tally_header.py.
    make_crud_router(
        prefix="/tally-details", table="FA_TALI_DETAILES", pk="ID_TALI_DETAILS",
        model=TaliDetailInput, tag="tally_details", not_found="ردیف تالی یافت نشد",
        access=TALLY_PART_ACCESS,
    ),
    make_crud_router(
        prefix="/tali-kala-diamound", table="fa_tali_kala_diamound", pk="id_tali_kala_diamound",
        model=TaliKalaDiamoundInput, tag="tali_kala_diamound", not_found="ردیف دیماند یافت نشد",
        access=TALLY_SERVICE_ACCESS,
        column_overrides={
            "tali_id": "tali_id",
            "kala_diamound_id": "kala_diamound_id",
            "code": "code",
            "number_service": "NUMBER_SERVICE",
            "pricing_type": "pricing_type",
        },
    ),

    make_crud_router(
        prefix="/tali-kala-price", table="fa_tali_kala_price", pk="id_tali_kala_price",
        model=TaliKalaPriceInput, tag="tali_kala_price", not_found="ردیف قیمت یافت نشد",
        access=TALLY_PART_ACCESS,
        column_overrides={"tali_id": "tali_id", "kala_price_id": "kala_price_id", "code": "code"},
    ),
    make_crud_router(
        prefix="/tali-kala-dangerous", table="fa_tali_kala_dangerous", pk="id_tali_kala_dangerous",
        model=TaliKalaDangerousInput, tag="tali_kala_dangerous", not_found="ردیف خطرناک یافت نشد",
        access=TALLY_PART_ACCESS,
        column_overrides={"tali_id": "tali_id", "kala_dangerous_id": "kala_dangerous_id", "code": "code"},
    ),
    make_crud_router(
        prefix="/tali-kala-other-service", table="fa_tali_kala_other_service", pk="id_tali_kala_other_service",
        model=TaliKalaOtherServiceInput, tag="tali_kala_other_service", not_found="ردیف خدمات یافت نشد",
        access=TALLY_SERVICE_ACCESS,
        column_overrides={
            "tali_id": "tali_id", "kala_other_service_id": "kala_other_service_id", "code": "code",
            "number_service": "NUMBER_SERVICE",
        },
    ),
    make_crud_router(
        prefix="/tali-kala-strip", table="fa_tali_kala_strip", pk="id_tali_kala_strip",
        model=TaliKalaStripInput, tag="tali_kala_strip", not_found="ردیف استریپ یافت نشد",
        access=TALLY_SERVICE_ACCESS,
        column_overrides={
            "tali_id": "tali_id", "kala_strip_id": "kala_strip_id",
            "code": "code", "number_hamel": "number_hamel", "number_service": "NUMBER_SERVICE", "pricing_type": "pricing_type", "service_kind": "service_kind",
        },
    ),
    make_crud_router(
        prefix="/tali-kala-time-stop", table="fa_tali_kala_time_stop_vehicle", pk="id_tali_kala_time_stop_vehicle",
        model=TaliKalaTimeStopInput, tag="tali_kala_time_stop", not_found="ردیف توقف شبانه یافت نشد",
        access=TALLY_SERVICE_ACCESS,
        column_overrides={
            "tali_id": "tali_id", "kala_time_stop_vehicle_id": "kala_time_stop_vehicle_id",
            "code": "code", "number_service": "NUMBER_SERVICE",
        },
    ),
    make_crud_router(
        prefix="/tali-kala-vehicle-enter", table="fa_tali_kala_vehicle_enter_price", pk="id_tali_kala_vehicle_enter_price",
        model=TaliKalaVehicleEnterInput, tag="tali_kala_vehicle_enter", not_found="ردیف ورود خودرو یافت نشد",
        access=TALLY_SERVICE_ACCESS,
        column_overrides={
            "tali_id": "tali_id", "kala_vehicle_enter_price_id": "kala_vehicle_enter_price_id",
            "code": "code", "number_service": "NUMBER_SERVICE",
        },
    ),
    make_crud_router(
        prefix="/ghabz-header", table="fa_ghabz_anbar_header", pk="ID_ghabz",
        model=GhabzHeaderInput, tag="ghabz_header", not_found="قبض یافت نشد",
        access=GHABZ_PART_ACCESS,
        prepare_create=reject_manual_receipt,
        column_overrides={
            "number_ghabz": "number_ghabz", "number_ghabz_uniqe": "number_ghabz_uniqe",
            "number_tali": "NUMBER_tali", "number_royea": "number_royea",
            "number_kantiner": "number_kantiner", "number_mantaghe_azad": "number_mantaghe_azad",
            "number_mojavez_uuloading": "number_mojavez_uuloading", "number_marze": "number_MARZE",
            "weight": "weight", "number_sanad": "number_sanad", "date_sanad": "date_sanad",
            "number_pigiri_anbar": "number_pigiri_anbar", "status_bimeh": "status_BIMEH",
            "id_company_bimeh": "ID_COMPANY_bimeh", "id_anbar": "ID_anbar",
            "id_tagh_anbara": "ID_tagh_anbara", "id_anbar_response": "ID_anbar_response",
            "asnad_rasmi": "asnad_rasmi", "name_maneger": "NAME_maneger",
        },
    ),
    make_crud_router(
        prefix="/ghabz-details", table="FA_ghabz_anbar_DETAILES", pk="ID_ghabz_anbar_DETAILS",
        model=GhabzDetailInput, tag="ghabz_details", not_found="ردیف قبض یافت نشد",
        access=GHABZ_PART_ACCESS,
        column_overrides={
            "code_kala": "code_kala", "code_kala_kantiner": "code_kala_kantiner",
            "type_basteh": "TYPE_BASTEh", "number_kantiner": "NUMBER_KAntiner",
            "weighte_asnad": "WEIGHTE_asnad",
        },
    ),
]
