"""Independent export records, billing and date-filtered reports."""
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
import oracledb
from fastapi import APIRouter, Depends, HTTPException, Query

from app.auth.deps import require_permission
from app.core.db import get_connection
from app.services import receipt_db as db
from app.services.exports import ExportInput, ExportCreate, ExportIssue, calculate, json_values, digits
from app.services.invoice_number import ensure_available, insert_numbered_header
from app.services.invoice_seller import SELLER

router = APIRouter(prefix='/exports', tags=['exports'])
FIELDS = '''e."ID" AS id, e."OWNER_ID" AS owner_id, e."PLATE" AS plate,
    e."OWNER_NAME" AS owner_name, e."OWNER_NATIONAL_ID" AS owner_national_id,
    e."OWNER_ECONOMIC_CODE" AS owner_economic_code, e."OWNER_PHONE" AS owner_phone,
    e."OWNER_ADDRESS" AS owner_address, e."VEHICLE_TYPE" AS vehicle_type,
    e."DRIVER_NAME" AS driver_name, e."DRIVER_MOBILE" AS driver_mobile,
    e."KOTAZH" AS kotazh, e."DECLARED_WEIGHT" AS declared_weight,
    e."SCALE_WEIGHT" AS scale_weight, e."RECORD_DATE" AS record_date'''
LIST_SQL = f'''SELECT {FIELDS},
    h."ID_SORAT" AS invoice_id, h."INVOICE_NUMBER" AS invoice_number,
    h."SORAT_CREATE_AT" AS invoice_date,
    CASE WHEN h."ID_SORAT" IS NULL THEN NULL ELSE
      (SELECT NVL(SUM(NVL(d."PRICE_DETAILS",0)-NVL(d."TAKHFIF_DETAILS",0)),0)
       FROM "FA_SORA_HESAB_DETAILS" d WHERE d."ID_SORA_HEADER"=h."ID_SORAT"
       AND NVL(d."IS_DELETED",'N') NOT IN ('Y','yes')) END AS total,
    CASE WHEN p."REJECTED_AT" IS NOT NULL THEN 'rejected'
      WHEN p."APPROVED_AT" IS NOT NULL THEN 'approved'
      WHEN p."DEADLINE_AT"<=CAST(SYS_EXTRACT_UTC(SYSTIMESTAMP) AS DATE) THEN 'auto_approved'
      WHEN p."INVOICE_ID" IS NOT NULL THEN 'pending' ELSE 'not_requested' END AS print_status
    FROM "FA_EXPORTS" e
    LEFT JOIN ("FA_EXPORT_INVOICE" x JOIN "FA_SORAT_HESAB_HEADER" h
      ON h."ID_SORAT"=x."INVOICE_ID" AND NVL(h."SORAT_IS_DELETED",'no')='no')
      ON x."EXPORT_ID"=e."ID"
    LEFT JOIN "FA_INVOICE_PRINT_REQUEST" p ON p."INVOICE_ID"=h."ID_SORAT"
'''


def record(cur, export_id, lock=False):
    if lock and not db.one(cur, 'SELECT "ID" FROM "FA_EXPORTS" WHERE "ID"=:id AND "IS_DELETED"=\'no\' FOR UPDATE', {'id': export_id}):
        raise HTTPException(404, 'کالای صادراتی یافت نشد')
    row = db.one(cur, f'SELECT {FIELDS} FROM "FA_EXPORTS" e WHERE e."ID"=:id AND e."IS_DELETED"=\'no\'', {'id': export_id})
    if not row:
        raise HTTPException(404, 'کالای صادراتی یافت نشد')
    return row


def active_invoice(cur, export_id):
    return db.one(cur, '''SELECT h."ID_SORAT" AS id FROM "FA_EXPORT_INVOICE" x
        JOIN "FA_SORAT_HESAB_HEADER" h ON h."ID_SORAT"=x."INVOICE_ID"
        WHERE x."EXPORT_ID"=:id AND NVL(h."SORAT_IS_DELETED",'no')='no' ''', {'id': export_id})


def preview(cur, row):
    owner = {dest: row.get(src) for src, dest in (
        ('owner_name','buyer_name'),('owner_national_id','buyer_national_id'),
        ('owner_economic_code','buyer_economic_code'),('owner_phone','buyer_phone'),('owner_address','buyer_address'))}
    settings = {r['key']: r['value'] for r in db.rows(cur, '''SELECT "SETTING_KEY" AS key,
        "VALUE_NUMBER" AS value FROM "FA_APP_SETTINGS" WHERE "SETTING_KEY" IN
        ('export_operation_rate','system_service_rate','tax_rate')''')}
    if not all(k in settings for k in ('export_operation_rate','system_service_rate','tax_rate')):
        raise HTTPException(422, 'نرخ عملیات صادرات، خدمات سیستمی یا مالیات در تنظیمات کامل نیست')
    try:
        return calculate(row, owner, settings)
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get('/today', dependencies=[Depends(require_permission('exports.view'))])
def today():
    with get_connection() as conn:
        with conn.cursor() as cur:
            return db.one(cur, '''SELECT TO_CHAR(CAST(SYSTIMESTAMP AT TIME ZONE 'Asia/Tehran' AS DATE),
                'YYYY-MM-DD','NLS_CALENDAR=Gregorian') AS today FROM dual''')


@router.get('', dependencies=[Depends(require_permission('exports.view'))])
def list_exports():
    with get_connection() as conn:
        with conn.cursor() as cur:
            return json_values(db.rows(cur, LIST_SQL + ' WHERE e."IS_DELETED"=\'no\' ORDER BY e."ID" DESC'))


@router.post('', status_code=201)
def create_export(payload: ExportCreate, user=Depends(require_permission('exports.edit'))):
    data = payload.model_dump(exclude={'request_id'})
    with get_connection() as conn:
        with conn.cursor() as cur:
            prior = db.one(cur, 'SELECT "ID" AS id FROM "FA_EXPORTS" WHERE "REQUEST_ID"=:request_id',
                           {'request_id': str(payload.request_id)})
            if prior:
                saved = record(cur, prior['id'])
                if any((saved[k].date() if isinstance(saved[k], datetime) else saved[k]) != v
                       for k, v in data.items()):
                    raise HTTPException(409, 'شناسه درخواست قبلاً برای کالا دیگری استفاده شده است')
                return {'id': prior['id']}
            out = cur.var(int)
            try:
                cur.execute('''INSERT INTO "FA_EXPORTS"
                    ("REQUEST_ID","OWNER_NAME","OWNER_NATIONAL_ID","OWNER_ECONOMIC_CODE","OWNER_PHONE","OWNER_ADDRESS","VEHICLE_TYPE","PLATE","DRIVER_NAME","DRIVER_MOBILE","KOTAZH",
                     "DECLARED_WEIGHT","SCALE_WEIGHT","RECORD_DATE","CREATED_BY")
                    VALUES (:request_id,:owner_name,:owner_national_id,:owner_economic_code,:owner_phone,:owner_address,:vehicle_type,:plate,:driver_name,:driver_mobile,:kotazh,
                     :declared_weight,:scale_weight,TO_DATE(:record_date,'YYYY-MM-DD'),:actor)
                    RETURNING "ID" INTO :new_id''',
                    {**data, 'record_date': data['record_date'].isoformat() if data['record_date'] else None, 'request_id': str(payload.request_id),
                     'actor': user['id'], 'new_id': out})
            except oracledb.IntegrityError as exc:
                raise HTTPException(409, 'درخواست هم‌زمان ثبت شده است؛ فهرست را تازه کنید') from exc
            export_id = int(out.getvalue()[0])
        conn.commit()
    return {'id': export_id}


@router.put('/{export_id}')
def update_export(export_id: int, payload: ExportInput, user=Depends(require_permission('exports.edit'))):
    with get_connection() as conn:
        with conn.cursor() as cur:
            record(cur, export_id, lock=True)
            if active_invoice(cur, export_id):
                raise HTTPException(409, 'کالا دارای صورتحساب فعال است؛ ابتدا صورتحساب را باطل کنید')
            cur.execute('''UPDATE "FA_EXPORTS" SET "OWNER_NAME"=:owner_name,"OWNER_NATIONAL_ID"=:owner_national_id,
                "OWNER_ECONOMIC_CODE"=:owner_economic_code,"OWNER_PHONE"=:owner_phone,"OWNER_ADDRESS"=:owner_address,
                "VEHICLE_TYPE"=:vehicle_type,"PLATE"=:plate,
                "DRIVER_NAME"=:driver_name,"DRIVER_MOBILE"=:driver_mobile,"KOTAZH"=:kotazh,
                "DECLARED_WEIGHT"=:declared_weight,"SCALE_WEIGHT"=:scale_weight,
                "RECORD_DATE"=TO_DATE(:record_date,'YYYY-MM-DD'),"MODIFIED_AT"=SYSDATE,"MODIFIED_BY"=:actor
                WHERE "ID"=:id''', {**payload.model_dump(), 'record_date': payload.record_date.isoformat() if payload.record_date else None,
                                    'actor': user['id'], 'id': export_id})
        conn.commit()
    return {'id': export_id}


@router.post('/{export_id}/preview', dependencies=[Depends(require_permission('exports.issue'))])
def preview_invoice(export_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            current = record(cur, export_id)
            if active_invoice(cur, export_id):
                raise HTTPException(409, 'صورتحساب فعال قبلاً صادر شده است')
            return preview(cur, current)


@router.post('/{export_id}/invoice', status_code=201)
def issue_invoice(export_id: int, payload: ExportIssue, user=Depends(require_permission('exports.issue'))):
    with get_connection() as conn:
        with conn.cursor() as cur:
            current = record(cur, export_id, lock=True)
            prior = db.one(cur, '''SELECT x."EXPORT_ID" AS export_id,x."PREVIEW_HASH" AS preview_hash,
                h."ID_SORAT" AS invoice_id,h."INVOICE_NUMBER" AS invoice_number,h."SORAT_IS_DELETED" AS deleted
                FROM "FA_EXPORT_INVOICE" x JOIN "FA_SORAT_HESAB_HEADER" h ON h."ID_SORAT"=x."INVOICE_ID"
                WHERE x."REQUEST_ID"=:request_id''', {'request_id': str(payload.request_id)})
            if prior:
                if (prior['export_id'] != export_id or prior['deleted'] != 'no'
                    or prior['preview_hash'] != payload.preview_hash or prior['invoice_number'] != payload.invoice_number):
                    raise HTTPException(409, 'شناسه درخواست قبلاً استفاده شده است')
                return {'invoice_id': prior['invoice_id']}
            if active_invoice(cur, export_id):
                raise HTTPException(409, 'برای این کالا صورتحساب فعال وجود دارد')
            result = preview(cur, current)
            if result['preview_hash'] != payload.preview_hash:
                raise HTTPException(409, 'اطلاعات یا نرخ‌ها تغییر کرده‌اند؛ پیش‌نمایش را دوباره محاسبه کنید')
            number = payload.invoice_number
            ensure_available(cur, number)
            cur.execute('SELECT "SEQ_FA_INVOICE_RECORD".NEXTVAL FROM dual')
            invoice_id = int(cur.fetchone()[0])
            owner = result['snapshot']['owner']
            insert_numbered_header(cur, '''INSERT INTO "FA_SORAT_HESAB_HEADER"
                ("ID_SORAT","INVOICE_NUMBER","BUYER_COMPANY_ID","BUYER_COMPANY_ADDRESS","BUYER_COMPANY_PHONE",
                 "BUYER_EGHTESADI_CODE","BUYER_SHENASE_MELLI","BUYER_KOTATH_CODE",
                 "SORAT_CREATE_AT","SORAT_CREATE_BY","SORAT_IS_DELETED","IS_ACCEPTED","CALC_NOTE",
                 "COMPANY_NAME","SELLER_COMPANY_ADDRESS","SELLER_SHENASE_MELLI")
                VALUES (:iid,:invoice_number,:buyer,:address,:phone,:economic,:national,:kotazh,
                 CAST(SYSTIMESTAMP AT TIME ZONE 'Asia/Tehran' AS DATE),:actor,'no','no',:note,
                 :seller_name,:seller_address,:seller_national_id)''',
                {**SELLER, 'iid': invoice_id, 'invoice_number': number, 'buyer': None,
                 'address': owner['buyer_address'].encode('utf-8')[:550].decode('utf-8','ignore') if owner['buyer_address'] else None, 'phone': owner['buyer_phone'],
                 'economic': owner['buyer_economic_code'], 'national': owner['buyer_national_id'],
                 'kotazh': current['kotazh'], 'actor': user['id'], 'note': f"صورتحساب صادرات — کالا {export_id}"})
            cur.executemany('''INSERT INTO "FA_SORA_HESAB_DETAILS"
                ("ID_SORA_HEADER","DESCRIPTION","NUMBER_KALA","WEIGHTE","PRICE_DETAILS","ROW_KIND",
                 "CALC_NOTE","TAKHFIF_DETAILS","TAKHFIF_ALL","CREATE_AT","CREATE_BY","IS_DELETED")
                VALUES (:iid,:description,:quantity,:weight,:price,:kind,:note,0,:price,SYSDATE,:actor,'N')''',
                [{**row, 'price': Decimal(row['price']), 'weight': Decimal(row['weight']) if row['weight'] else None,
                  'iid': invoice_id, 'actor': user['id']} for row in result['rows']])
            cur.execute('''INSERT INTO "FA_EXPORT_INVOICE" ("INVOICE_ID","EXPORT_ID","REQUEST_ID","PREVIEW_HASH","SNAPSHOT_JSON")
                VALUES (:iid,:eid,:request_id,:hash,:snapshot)''',
                {'iid': invoice_id, 'eid': export_id, 'request_id': str(payload.request_id),
                 'hash': result['preview_hash'], 'snapshot': json.dumps(result['snapshot'], ensure_ascii=False)})
        conn.commit()
    return {'invoice_id': invoice_id}


@router.get('/reports/data', dependencies=[Depends(require_permission('exports.reports'))])
def report(start: date, end: date, date_basis: Literal['record', 'invoice'] = 'record',
           owner: str = Query('', max_length=200), plate: str = Query('', max_length=80),
           kotazh: str = Query('', max_length=100), driver_name: str = Query('', max_length=200),
           driver_mobile: str = Query('', max_length=30), declared_weight: Decimal | None = Query(None, ge=0),
           scale_weight: Decimal | None = Query(None, ge=0), invoice_number: str = Query('', max_length=15),
           state: Literal['all', 'issued', 'draft'] = 'all'):
    if end < start:
        raise HTTPException(422, 'تاریخ پایان باید پس از تاریخ شروع باشد')
    # Only these fixed identifiers can enter the SQL; all user text is bound.
    date_column = 'e."RECORD_DATE"' if date_basis == 'record' else 'h."SORAT_CREATE_AT"'
    where = ['e."IS_DELETED"=\'no\'', f"{date_column} >= TO_DATE(:start_date,'YYYY-MM-DD')",
             f"{date_column} < TO_DATE(:end_date,'YYYY-MM-DD')+1"]
    binds = {'start_date': start.isoformat(), 'end_date': end.isoformat()}
    if plate.strip():
        iran, _, foreign = digits(plate).partition('|')
        parts = iran.split('-')
        if len(parts) == 4:
            escape = lambda text: text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            where.append('e."PLATE" LIKE :plate_pattern ESCAPE \'\\\'')
            binds['plate_pattern'] = '-'.join(escape(p) if p else '%' for p in parts) + '%'
        elif iran:
            where.append('INSTR(e."PLATE", :plate)>0')
            binds['plate'] = iran
        if foreign:
            where.append('INSTR(e."PLATE", :foreign_plate)>0')
            binds['foreign_plate'] = foreign
    for key, value, column in [('kotazh', kotazh, 'e."KOTAZH"'),
        ('driver_name', driver_name, 'e."DRIVER_NAME"'), ('driver_mobile', driver_mobile, 'e."DRIVER_MOBILE"'),
        ('invoice_number', invoice_number, 'TO_CHAR(h."INVOICE_NUMBER")'),
        ('owner', owner, 'e."OWNER_NAME"')]:
        if value.strip():
            where.append(f"INSTR({column}, :{key})>0")
            binds[key] = digits(value).strip()
    for key, value, column in [('declared_weight', declared_weight, 'e."DECLARED_WEIGHT"'),
                               ('scale_weight', scale_weight, 'e."SCALE_WEIGHT"')]:
        if value is not None:
            where.append(f'{column}=:{key}')
            binds[key] = value
    if state != 'all':
        where.append('h."ID_SORAT" IS ' + ('NOT NULL' if state == 'issued' else 'NULL'))
    # Persian periods are based on invoice issuance, independently of the registration date.
    period_columns = '''TO_CHAR(h."SORAT_CREATE_AT",'YYYY/MM/DD','NLS_CALENDAR=Persian') AS income_day,
        TO_CHAR(h."SORAT_CREATE_AT",'YYYY/MM','NLS_CALENDAR=Persian') AS income_month,
        TO_CHAR(h."SORAT_CREATE_AT",'YYYY','NLS_CALENDAR=Persian') AS income_year, '''
    sql = LIST_SQL.replace('SELECT ', 'SELECT ' + period_columns, 1)
    with get_connection() as conn:
        with conn.cursor() as cur:
            items = db.rows(cur, sql + ' WHERE ' + ' AND '.join(where) + ' ORDER BY e."RECORD_DATE",e."ID"', binds)
    periods = {}
    for kind in ('day', 'month', 'year'):
        grouped = {}
        for item in items:
            if item['invoice_id'] is not None:
                key = item['income_' + kind]
                bucket = grouped.setdefault(key, {'period': key, 'count': 0, 'total': Decimal(0)})
                bucket['count'] += 1
                bucket['total'] += Decimal(str(item['total'] or 0))
        periods[kind] = [grouped[k] for k in sorted(grouped)]
    return json_values({'items': items, 'income': periods, 'totals': {
        'count': len(items), 'invoices': sum(item['invoice_id'] is not None for item in items),
        'declared_weight': sum((Decimal(str(item['declared_weight'] or 0)) for item in items), Decimal(0)),
        'scale_weight': sum((Decimal(str(item['scale_weight'] or 0)) for item in items), Decimal(0)),
        'income': sum((Decimal(str(item['total'] or 0)) for item in items), Decimal(0))}})


@router.get('/{export_id}', dependencies=[Depends(require_permission('exports.view'))])
def get_export(export_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            row = db.one(cur, LIST_SQL + ' WHERE e."ID"=:id AND e."IS_DELETED"=\'no\'', {'id': export_id})
            if not row:
                raise HTTPException(404, 'کالای صادراتی یافت نشد')
            return json_values(row)


@router.delete('/{export_id}', status_code=204)
def delete_export(export_id: int, user=Depends(require_permission('exports.delete'))):
    with get_connection() as conn:
        with conn.cursor() as cur:
            record(cur, export_id, lock=True)
            cur.execute('''UPDATE "FA_SORAT_HESAB_HEADER" SET "SORAT_IS_DELETED"='yes',
                "SORAT_MODIFY_AT"=SYSDATE,"SORAT_MODIFY_BY"=:actor
                WHERE "ID_SORAT" IN (SELECT "INVOICE_ID" FROM "FA_EXPORT_INVOICE" WHERE "EXPORT_ID"=:id)
                AND NVL("SORAT_IS_DELETED",'no')='no' ''', {'id':export_id,'actor':user['id']})
            cur.execute('''UPDATE "FA_EXPORTS" SET "IS_DELETED"='yes',"MODIFIED_AT"=SYSDATE,
                "MODIFIED_BY"=:actor WHERE "ID"=:id''', {'id':export_id,'actor':user['id']})
        conn.commit()
