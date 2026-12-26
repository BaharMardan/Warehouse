from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from app.auth.deps import require_permission
from app.core.db import get_connection
from app.services import receipt_db as db
from app.services import invoice_print_approval as approval
from app.services.report_json import serializable

router = APIRouter(tags=['invoice-print-approval'])


@router.get('/invoice/{invoice_id}/print-status', dependencies=[Depends(require_permission('invoice.view'))])
def print_status(invoice_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            approval.require_active(cur,invoice_id)
            return approval.read_status(cur,invoice_id)


@router.post('/invoice/{invoice_id}/print-request')
def request_print(invoice_id: int, user=Depends(require_permission('invoice.view'))):
    with get_connection() as conn:
        with conn.cursor() as cur:
            result=approval.request_print(cur,invoice_id,user['id'])
        conn.commit()
    return result


@router.get('/invoice-print-requests', dependencies=[Depends(require_permission('invoice.approve_print'))])
def inbox():
    with get_connection() as conn:
        with conn.cursor() as cur:
            rows=db.rows(cur,f'''SELECT r."INVOICE_ID" AS invoice_id, i."INVOICE_NUMBER" AS invoice_number,
                t."TALI_NUMBER" AS tally_number,
                ex."EXPORT_ID" AS export_id,
                COALESCE(u."FULL_NAME",u."USERNAME") AS requester,
                r."REQUESTED_AT" AS requested_at,r."DEADLINE_AT" AS deadline_at,
                (SELECT NVL(SUM(NVL(d."PRICE_DETAILS",0)-NVL(d."TAKHFIF_DETAILS",0)),0)
                    FROM "FA_SORA_HESAB_DETAILS" d WHERE d."ID_SORA_HEADER"=i."ID_SORAT"
                    AND NVL(d."IS_DELETED",'N') NOT IN ('Y','yes')) AS amount,
                CEIL((r."DEADLINE_AT"-{approval.NOW_SQL})*86400) AS remaining_seconds,
                COUNT(*) OVER () AS pending_count
                FROM "FA_INVOICE_PRINT_REQUEST" r
                JOIN "FA_SORAT_HESAB_HEADER" i ON i."ID_SORAT"=r."INVOICE_ID"
                LEFT JOIN "FA_TALI_HEADER" t ON t."ID_TALI"=i."TALI_ID_HEADER"
                LEFT JOIN "FA_EXPORT_INVOICE" ex ON ex."INVOICE_ID"=i."ID_SORAT"
                LEFT JOIN "FA_USERS" u ON u."ID"=r."REQUESTED_BY"
                WHERE NVL(i."SORAT_IS_DELETED",'no')='no' AND r."APPROVED_AT" IS NULL
                    AND r."REJECTED_AT" IS NULL
                    AND r."DEADLINE_AT">{approval.NOW_SQL}
                ORDER BY r."REQUESTED_AT",r."INVOICE_ID" FETCH FIRST 200 ROWS ONLY''')
    return serializable({'items':rows,'count':rows[0]['pending_count'] if rows else 0})


@router.post('/invoice/{invoice_id}/approve-print')
def approve_print(invoice_id: int, user=Depends(require_permission('invoice.approve_print'))):
    with get_connection() as conn:
        with conn.cursor() as cur:
            result=approval.approve_print(cur,invoice_id,user['id'])
        conn.commit()
    return result


class RejectInput(BaseModel):
    reason: str = Field(min_length=1,max_length=1000)


@router.post('/invoice/{invoice_id}/reject-print')
def reject_print(invoice_id: int,payload:RejectInput,user=Depends(require_permission('invoice.approve_print'))):
    with get_connection() as conn:
        with conn.cursor() as cur:
            result=approval.reject_print(cur,invoice_id,user['id'],payload.reason)
        conn.commit()
    return result


@router.get('/invoice/{invoice_id}/print-data', dependencies=[Depends(require_permission('invoice.view'))])
def print_data(invoice_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            approval.require_active(cur,invoice_id)
            if not approval.read_status(cur,invoice_id)['can_print']:
                raise HTTPException(403,'مجوز چاپ صورتحساب هنوز صادر نشده است؛ ابتدا درخواست چاپ ثبت کنید')
    from app.routers.invoice import get_invoice
    return get_invoice(invoice_id)
