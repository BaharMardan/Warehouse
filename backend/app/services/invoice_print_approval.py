"""A print request expires into approval using database time, without a worker."""
from datetime import timezone
from fastapi import HTTPException
from app.services import receipt_db as db

NOW_SQL = "CAST(SYS_EXTRACT_UTC(SYSTIMESTAMP) AS DATE)"
STATUS_SQL = f'''SELECT r."REQUESTED_AT" AS requested_at, r."DEADLINE_AT" AS deadline_at,
    r."APPROVED_AT" AS approved_at, r."APPROVED_BY" AS approved_by,
    r."REJECTED_AT" AS rejected_at, r."REJECTED_BY" AS rejected_by, r."REJECT_REASON" AS reject_reason,
    {NOW_SQL} AS server_now FROM "FA_INVOICE_PRINT_REQUEST" r WHERE r."INVOICE_ID"=:id'''


def serialize_status(row):
    if not row:
        return {'status':'not_requested','can_print':False,'remaining_seconds':None,
                'requested_at':None,'deadline_at':None,'approved_by':None}
    manual = row.get('approved_at') is not None
    expired = row['server_now'] >= row['deadline_at']
    rejected = row.get('rejected_at') is not None
    status = 'rejected' if rejected else 'approved' if manual else 'auto_approved' if expired else 'pending'
    def iso(value):
        return value.replace(tzinfo=timezone.utc).isoformat() if value else None
    return {'status':status,'can_print':not rejected and (manual or expired),
            'remaining_seconds':max(0,int((row['deadline_at']-row['server_now']).total_seconds())),
            'requested_at':iso(row['requested_at']),'deadline_at':iso(row['deadline_at']),
            'approved_by':row.get('approved_by'), 'reject_reason':row.get('reject_reason'),
            'rejected_by':row.get('rejected_by'), 'rejected_at':iso(row.get('rejected_at'))}


def require_active(cur, invoice_id, lock=False):
    header = db.one(cur, '''SELECT "TALI_ID_HEADER" AS tally_id FROM "FA_SORAT_HESAB_HEADER"
        WHERE "ID_SORAT"=:id AND NVL("SORAT_IS_DELETED",'no')='no' ''', {'id':invoice_id})
    if not header:
        raise HTTPException(404,'صورتحساب یافت نشد یا باطل شده است')
    if lock:
        if header.get('tally_id') is not None:
            db.lock_tally(cur, header['tally_id'])
        header = db.one(cur, '''SELECT "ID_SORAT" AS id FROM "FA_SORAT_HESAB_HEADER"
            WHERE "ID_SORAT"=:id AND NVL("SORAT_IS_DELETED",'no')='no' FOR UPDATE''', {'id':invoice_id})
        if not header:
            raise HTTPException(404,'صورتحساب باطل شده است')


def read_status(cur, invoice_id):
    return serialize_status(db.one(cur,STATUS_SQL,{'id':invoice_id}))


def request_print(cur, invoice_id, actor):
    require_active(cur,invoice_id,lock=True)
    existing=db.one(cur,STATUS_SQL,{'id':invoice_id})
    if existing:
        return serialize_status(existing)  # Retries never reset the deadline.
    setting=db.one(cur,'''SELECT "VALUE_NUMBER" AS minutes FROM "FA_APP_SETTINGS"
        WHERE "SETTING_KEY"='invoice_print_timeout_minutes' ''')
    minutes=setting['minutes'] if setting else 3
    if minutes != int(minutes) or not 1 <= minutes <= 1440:
        raise HTTPException(422,'مهلت تأیید چاپ در تنظیمات باید عدد صحیح بین ۱ و ۱۴۴۰ دقیقه باشد')
    cur.execute(f'''INSERT INTO "FA_INVOICE_PRINT_REQUEST"
        ("INVOICE_ID","REQUESTED_BY","REQUESTED_AT","DEADLINE_AT")
        VALUES (:id,:actor,{NOW_SQL},{NOW_SQL}+:minutes/1440)''',
        {'id':invoice_id,'actor':actor,'minutes':int(minutes)})
    return read_status(cur,invoice_id)


def approve_print(cur,invoice_id,actor):
    require_active(cur,invoice_id,lock=True)
    row=db.one(cur,STATUS_SQL,{'id':invoice_id})
    if not row:
        raise HTTPException(404,'درخواست چاپی برای این صورتحساب ثبت نشده است')
    if row.get('rejected_at') is not None:
        raise HTTPException(409,'مجوز چاپ این صورتحساب رد شده است؛ صورتحساب باید بررسی و اصلاح شود')
    if not serialize_status(row)['can_print']:
        cur.execute(f'''UPDATE "FA_INVOICE_PRINT_REQUEST" SET "APPROVED_BY"=:actor,
            "APPROVED_AT"={NOW_SQL} WHERE "INVOICE_ID"=:id AND "APPROVED_AT" IS NULL
            AND "DEADLINE_AT">{NOW_SQL}''',{'actor':actor,'id':invoice_id})
    return read_status(cur,invoice_id)


def reject_print(cur,invoice_id,actor,reason):
    reason=reason.strip()
    if not reason or len(reason)>1000:
        raise HTTPException(422,'دلیل رد مجوز چاپ را وارد کنید؛ حداکثر ۱۰۰۰ کاراکتر')
    require_active(cur,invoice_id,lock=True)
    row=db.one(cur,STATUS_SQL,{'id':invoice_id})
    if not row:
        raise HTTPException(404,'درخواست چاپی برای این صورتحساب ثبت نشده است')
    if row.get('rejected_at') is not None:
        return serialize_status(row)
    if serialize_status(row)['can_print']:
        raise HTTPException(409,'مجوز چاپ قبلاً صادر شده است و درخواست دیگر در انتظار تأیید نیست')
    cur.execute(f'''UPDATE "FA_INVOICE_PRINT_REQUEST" SET "REJECTED_BY"=:actor,
        "REJECTED_AT"={NOW_SQL},"REJECT_REASON"=:reason WHERE "INVOICE_ID"=:id
        AND "APPROVED_AT" IS NULL AND "REJECTED_AT" IS NULL AND "DEADLINE_AT">{NOW_SQL}''',
        {'id':invoice_id,'actor':actor,'reason':reason})
    if cur.rowcount != 1:
        raise HTTPException(409,'مهلت درخواست پایان یافته است؛ وضعیت چاپ را دوباره بررسی کنید')
    return read_status(cur,invoice_id)
