# """Dedicated CRUD endpoints for the tally header.

# Creation is intentionally not handled by the generic CRUD factory: ID_TALI
# comes from an Oracle sequence and TALI_NUMBER is allocated atomically per
# Jalali year inside the same transaction as the insert.
# """

# from datetime import datetime

# import oracledb
# from fastapi import APIRouter, Depends, HTTPException

# from app.auth.deps import get_current_user
# from app.core.db import get_connection
# from app.crud.registry import TaliHeaderInput
# from app.crud.sql import Audit, plan
# from app.services.base import execute, fetch_all, fetch_one
# from app.services.tally_numbering import (
#     allocate_next_tally_number,
#     jalali_year_for,
# )


# router = APIRouter(prefix="/tally-header", tags=["tally_header"])

# _FIELDS = list(TaliHeaderInput.model_fields.keys())
# _WRITABLE_FIELDS = [field for field in _FIELDS if field != "tali_number"]
# _PLAN = plan(
#     table="FA_TALI_HEADER",
#     pk="ID_TALI",
#     fields=_FIELDS,
#     audit=Audit(),
# )

# _INSERT_COLUMNS = ", ".join(f'"{field.upper()}"' for field in _WRITABLE_FIELDS)
# _INSERT_VALUES = ", ".join(f":{field}" for field in _WRITABLE_FIELDS)
# INSERT_TALLY_SQL = f"""
# INSERT INTO "FA_TALI_HEADER" (
#     "ID_TALI", {_INSERT_COLUMNS}, "TALI_NUMBER",
#     "IS_DELETED", "CREATE_AT", "CREATE_BY"
# ) VALUES (
#     "SEQ_FA_TALI_HEADER".NEXTVAL, {_INSERT_VALUES}, :tali_number,
#     'no', :create_at, :actor_id
# )
# RETURNING "ID_TALI" INTO :new_id
# """


# def _coerce_dates(params: dict) -> dict:
#     converted = dict(params)
#     for key, value in converted.items():
#         if (
#             isinstance(value, str)
#             and value
#             and ("date" in key.lower() or key.lower().endswith("_at"))
#         ):
#             converted[key] = datetime.fromisoformat(value).date()
#     return converted


# def _fetch_one_with_cursor(cursor, sql: str, params: dict) -> dict | None:
#     cursor.execute(sql, params)
#     row = cursor.fetchone()
#     if row is None:
#         return None
#     columns = [column[0].lower() for column in cursor.description]
#     return dict(zip(columns, row))


# def _returned_int(value) -> int:
#     result = value.getvalue()
#     if isinstance(result, (list, tuple)):
#         result = result[0]
#     return int(result)


# @router.get("", dependencies=[Depends(get_current_user)])
# def list_tally_headers():
#     return fetch_all(_PLAN["list"])


# @router.get("/{row_id}", dependencies=[Depends(get_current_user)])
# def get_tally_header(row_id: int):
#     row = fetch_one(_PLAN["one"], {"id": row_id})
#     if row is None:
#         raise HTTPException(status_code=404, detail="تالی یافت نشد")
#     return row


# @router.post("", status_code=201)
# def create_tally_header(
#     item: TaliHeaderInput,
#     current_user: dict = Depends(get_current_user),
# ):
#     # Always discard a client value. TALI_NUMBER is a server-owned identifier.
#     payload = item.model_dump()
#     payload.pop("tali_number", None)
#     params = _coerce_dates(payload)
#     params["actor_id"] = current_user["id"]

#     with get_connection() as conn:
#         try:
#             with conn.cursor() as cursor:
#                 cursor.execute("SELECT SYSDATE FROM DUAL")
#                 database_now = cursor.fetchone()[0]
#                 params["create_at"] = database_now
#                 params["tali_number"] = allocate_next_tally_number(
#                     cursor,
#                     jalali_year_for(database_now.date()),
#                 )

#                 new_id_var = cursor.var(int)
#                 cursor.execute(
#                     INSERT_TALLY_SQL,
#                     {**params, "new_id": new_id_var},
#                 )
#                 new_id = _returned_int(new_id_var)
#                 created = _fetch_one_with_cursor(
#                     cursor,
#                     _PLAN["one"],
#                     {"id": new_id},
#                 )
#             conn.commit()
#             return created
#         except HTTPException:
#             conn.rollback()
#             raise
#         except (oracledb.DatabaseError, ValueError, RuntimeError) as exc:
#             conn.rollback()
#             raise HTTPException(
#                 status_code=500,
#                 detail="تخصیص شماره و ایجاد تالی ناموفق بود.",
#             ) from exc


# @router.put("/{row_id}")
# def update_tally_header(
#     row_id: int,
#     item: TaliHeaderInput,
#     current_user: dict = Depends(get_current_user),
# ):
#     provided = item.model_dump(exclude_unset=True)
#     provided.pop("tali_number", None)  # immutable even if a caller sends it manually
#     params = {**_coerce_dates(provided), "id": row_id, "actor_id": current_user["id"]}

#     if execute(_PLAN["build_update"](provided.keys()), params) == 0:
#         raise HTTPException(status_code=404, detail="تالی یافت نشد")
#     return fetch_one(_PLAN["one"], {"id": row_id})


# @router.delete("/{row_id}", status_code=204)
# def delete_tally_header(
#     row_id: int,
#     current_user: dict = Depends(get_current_user),
# ):
#     params = {"id": row_id, "actor_id": current_user["id"]}
#     if execute(_PLAN["delete"], params) == 0:
#         raise HTTPException(status_code=404, detail="تالی یافت نشد")


"""Dedicated CRUD endpoints for the tally header.

Creation is intentionally not handled by the generic CRUD factory: ID_TALI
comes from an Oracle sequence and TALI_NUMBER is allocated atomically from one
continuous counter inside the same transaction as the insert.
"""

from datetime import datetime

import oracledb
from fastapi import APIRouter, Depends, HTTPException

from app.auth.deps import require_permission
from app.core.db import get_connection
from pydantic import BaseModel, Field
from app.services import receipt_db
from app.crud.registry import TaliHeaderInput
from app.crud.sql import Audit, plan
from app.services.base import execute, fetch_all, fetch_one
from app.services.tally_numbering import choose_tally_number, manual_numbering
from app.services.receipt_db import guarded_write, validate_header_dates


router = APIRouter(prefix="/tally-header", tags=["tally_header"])

_FIELDS = list(TaliHeaderInput.model_fields.keys())
_WRITABLE_FIELDS = [field for field in _FIELDS if field != "tali_number"]
_PLAN = plan(
    table="FA_TALI_HEADER",
    pk="ID_TALI",
    fields=_FIELDS,
    audit=Audit(),
)
GET_BY_NUMBER_SQL = _PLAN["one"].replace(
    'WHERE "ID_TALI" = :id',
    'WHERE "TALI_NUMBER" = :tali_number',
)

_INSERT_COLUMNS = ", ".join(f'"{field.upper()}"' for field in _WRITABLE_FIELDS)
_INSERT_VALUES = ", ".join(f":{field}" for field in _WRITABLE_FIELDS)
INSERT_TALLY_SQL = f"""
INSERT INTO "FA_TALI_HEADER" (
    {_INSERT_COLUMNS}, "TALI_NUMBER",
    "IS_DELETED", "CREATE_AT", "CREATE_BY"
) VALUES (
    {_INSERT_VALUES}, :tali_number,
    'no', :create_at, :actor_id
)
RETURNING "ID_TALI" INTO :new_id
"""


def _coerce_dates(params: dict) -> dict:
    converted = dict(params)
    for key, value in converted.items():
        if (
            isinstance(value, str)
            and value
            and ("date" in key.lower() or key.lower().endswith("_at"))
        ):
            converted[key] = datetime.fromisoformat(value).date()
    return converted


def _fetch_one_with_cursor(cursor, sql: str, params: dict) -> dict | None:
    cursor.execute(sql, params)
    row = cursor.fetchone()
    if row is None:
        return None
    columns = [column[0].lower() for column in cursor.description]
    return dict(zip(columns, row))


def _returned_int(value) -> int:
    result = value.getvalue()
    if isinstance(result, (list, tuple)):
        result = result[0]
    return int(result)


@router.get("", dependencies=[Depends(require_permission("tally.view"))])
def list_tally_headers():
    return fetch_all(_PLAN["list"])


@router.get("/today", dependencies=[Depends(require_permission("tally.edit"))])
def tally_server_today():
    """Authoritative current date for new tally defaults.

    Read the server clock in the application's Asia/Tehran timezone rather than
    trusting an operator workstation's clock. The browser displays this ISO
    date as Jalali, but submits the same ISO value.
    """
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT CAST(SYSTIMESTAMP AT TIME ZONE 'Asia/Tehran' AS DATE) FROM DUAL")
            database_now = cursor.fetchone()[0]
    return {"date": database_now.date().isoformat()}


@router.get("/by-number/{tali_number}", dependencies=[Depends(require_permission("tally.view"))])
def get_tally_header_by_number(tali_number: str):
    """Resolve the public tally number to its header and internal relational ID."""
    row = fetch_one(GET_BY_NUMBER_SQL, {"tali_number": tali_number})
    if row is None:
        raise HTTPException(status_code=404, detail="تالی یافت نشد")
    return row


@router.get("/numbering", dependencies=[Depends(require_permission("tally.edit"))])
def tally_numbering_mode():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            return {"manual": manual_numbering(cursor)}


@router.get("/{row_id}", dependencies=[Depends(require_permission("tally.view"))])
def get_tally_header(row_id: int):
    row = fetch_one(_PLAN["one"], {"id": row_id})
    if row is None:
        raise HTTPException(status_code=404, detail="تالی یافت نشد")
    return row


@router.post("", status_code=201)
def create_tally_header(
    item: TaliHeaderInput,
    current_user: dict = Depends(require_permission("tally.edit")),
):
    # The configured numbering mode is enforced inside the creation transaction.
    payload = item.model_dump()
    payload.pop("tali_number", None)
    params = _coerce_dates(payload)
    validate_header_dates(params)
    params["actor_id"] = current_user["id"]

    with get_connection() as conn:
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT SYSDATE FROM DUAL")
                database_now = cursor.fetchone()[0]
                params["create_at"] = database_now
                params["tali_number"] = choose_tally_number(cursor, item.tali_number)

                new_id_var = cursor.var(int)
                cursor.execute(
                    INSERT_TALLY_SQL,
                    {**params, "new_id": new_id_var},
                )
                new_id = _returned_int(new_id_var)
                created = _fetch_one_with_cursor(
                    cursor,
                    _PLAN["one"],
                    {"id": new_id},
                )
            conn.commit()
            return created
        except HTTPException:
            conn.rollback()
            raise
        except oracledb.IntegrityError as exc:
            conn.rollback()
            if exc.args and getattr(exc.args[0], 'code', None) == 1:
                raise HTTPException(409, 'این شماره تالی قبلاً ثبت شده است') from exc
            raise
        except (oracledb.DatabaseError, ValueError, RuntimeError) as exc:
            conn.rollback()
            raise HTTPException(
                status_code=500,
                detail="تخصیص شماره و ایجاد تالی ناموفق بود.",
            ) from exc


@router.put("/{row_id}")
def update_tally_header(
    row_id: int,
    item: TaliHeaderInput,
    current_user: dict = Depends(require_permission("tally.edit")),
):
    provided = item.model_dump(exclude_unset=True)
    existing = fetch_one(_PLAN["one"], {"id": row_id})
    if existing is None:
        raise HTTPException(status_code=404, detail="تالی یافت نشد")
    params = {**_coerce_dates(provided), "id": row_id, "actor_id": current_user["id"]}

    if guarded_write("FA_TALI_HEADER", "ID_TALI", "update",
                     _PLAN["build_update"](provided.keys()), params, row_id=row_id, values=provided) == 0:
        raise HTTPException(status_code=404, detail="تالی یافت نشد")
    return fetch_one(_PLAN["one"], {"id": row_id})


@router.delete("/{row_id}", status_code=204)
def delete_tally_header(
    row_id: int,
    current_user: dict = Depends(require_permission("tally.delete")),
):
    params = {"id": row_id, "actor_id": current_user["id"]}
    if guarded_write("FA_TALI_HEADER", "ID_TALI", "delete",
                     _PLAN["delete"], params, row_id=row_id) == 0:
        raise HTTPException(status_code=404, detail="تالی یافت نشد")


# Presentation preferences may change for existing finalized receipts too.


class ReceiptLayoutInput(BaseModel):
    separate_rows: bool


class WeightStorageInput(BaseModel):
    group_weight_storage: bool


class ForkliftDriverInput(BaseModel):
    name: str | None = Field(default=None, max_length=200)


@router.get('/{row_id}/forklift-driver', dependencies=[Depends(require_permission('tally.view'))])
def get_forklift_driver(row_id: int):
    row = fetch_one('''SELECT "FORKLIFT_DRIVER_NAME" AS name FROM "FA_TALI_HEADER"
        WHERE "ID_TALI" = :id AND "IS_DELETED" = 'no' ''', {'id': row_id})
    if row is None:
        raise HTTPException(404, 'تالی یافت نشد')
    return {'name': row['name']}


@router.put('/{row_id}/forklift-driver')
def set_forklift_driver(row_id: int, item: ForkliftDriverInput,
                        current_user: dict = Depends(require_permission('tally.services'))):
    name = (item.name or '').strip() or None
    with get_connection() as conn:
        with conn.cursor() as cur:
            receipt_db.lock_tally(cur, row_id)
            cur.execute('''UPDATE "FA_TALI_HEADER" SET "FORKLIFT_DRIVER_NAME" = :name,
                "MODIFY_AT" = SYSDATE, "MODIFY_BY" = :actor WHERE "ID_TALI" = :id''',
                {'name': name, 'id': row_id, 'actor': current_user['id']})
        conn.commit()
    return {'name': name}


@router.get('/{row_id}/weight-storage', dependencies=[Depends(require_permission('tally.view'))])
def get_weight_storage(row_id: int):
    row = fetch_one('''SELECT p."GROUP_WEIGHT_STORAGE" AS enabled
        FROM "FA_TALI_HEADER" t LEFT JOIN "FA_TALLY_RECEIPT_LAYOUT" p ON p."TALLY_ID" = t."ID_TALI"
        WHERE t."ID_TALI" = :id AND t."IS_DELETED" = 'no' ''', {'id': row_id})
    if row is None:
        raise HTTPException(404, 'تالی یافت نشد')
    return {'group_weight_storage': row['enabled'] == 'yes'}


@router.put('/{row_id}/weight-storage')
def set_weight_storage(row_id: int, item: WeightStorageInput,
                       current_user: dict = Depends(require_permission('tally.edit'))):
    with get_connection() as conn:
        with conn.cursor() as cur:
            receipt_db.lock_tally(cur, row_id)
            previous = receipt_db.one(cur, '''SELECT "GROUP_WEIGHT_STORAGE" AS enabled
                FROM "FA_TALLY_RECEIPT_LAYOUT" WHERE "TALLY_ID"=:tid''', {'tid': row_id})
            changed = bool(previous and previous.get('enabled') == 'yes') != item.group_weight_storage
            if changed:
                active = receipt_db.one(cur, '''SELECT COUNT(*) AS cnt FROM "FA_SORAT_HESAB_HEADER"
                    WHERE "TALI_ID_HEADER"=:tid AND NVL("SORAT_IS_DELETED",'no')='no' ''', {'tid':row_id})
                if active and active.get('cnt', 0):
                    raise HTTPException(409, 'برای تغییر روش محاسبه، ابتدا صورتحساب‌های فعال این تالی را باطل کنید')
            cur.execute('''MERGE INTO "FA_TALLY_RECEIPT_LAYOUT" p
                USING (SELECT :tid AS tid FROM DUAL) s ON (p."TALLY_ID" = s.tid)
                WHEN MATCHED THEN UPDATE SET p."GROUP_WEIGHT_STORAGE" = :value,
                    p."MODIFY_AT" = SYSTIMESTAMP, p."MODIFY_BY" = :actor
                WHEN NOT MATCHED THEN INSERT ("TALLY_ID", "GROUP_WEIGHT_STORAGE", "MODIFY_BY")
                    VALUES (:tid, :value, :actor)''',
                {'tid': row_id, 'value': 'yes' if item.group_weight_storage else 'no', 'actor': current_user['id']})
            if changed:
                from app.routers.receipt_workflow import get_pool, snapshot_services
                if get_pool(cur, row_id):
                    receipts = receipt_db.receipts(cur, row_id)
                    current = next((r for r in receipts if r.get('line_count', 0) > 0), None)
                    if not current:
                        raise HTTPException(409, 'قبض مرتبط برای محاسبه مجدد هزینه‌ها یافت نشد')
                    charges = snapshot_services(cur, {**current, 'tally_id': row_id})
                    cur.execute('DELETE FROM "FA_RECEIPT_SERVICE_POOL" WHERE "TALLY_ID"=:tid', {'tid':row_id})
                    cur.executemany('''INSERT INTO "FA_RECEIPT_SERVICE_POOL"
                        ("TALLY_ID","LINE_NO","DESCRIPTION","TOTAL_PRICE") VALUES (:tid,:line_no,:description,:price)''',
                        [{'tid':row_id,'line_no':0,'description':'snapshot','price':0}] +
                        [{'tid':row_id,'line_no':i+1,'description':c.description,'price':c.price}
                         for i,c in enumerate(charges) if c.price is not None])
        conn.commit()
    return {'group_weight_storage': item.group_weight_storage}


RECEIPT_LAYOUT_SQL = """SELECT p."SEPARATE_ROWS" AS separate_rows
FROM "FA_TALI_HEADER" t
LEFT JOIN "FA_TALLY_RECEIPT_LAYOUT" p ON p."TALLY_ID" = t."ID_TALI"
WHERE t."ID_TALI" = :id AND t."IS_DELETED" = 'no'"""


@router.get('/{row_id}/receipt-layout', dependencies=[Depends(require_permission('tally.view'))])
def get_receipt_layout(row_id: int):
    row = fetch_one(RECEIPT_LAYOUT_SQL, {'id': row_id})
    if row is None:
        raise HTTPException(404, 'تالی یافت نشد')
    return {'separate_rows': row['separate_rows'] == 'yes'}


@router.put('/{row_id}/receipt-layout')
def set_receipt_layout(row_id: int, item: ReceiptLayoutInput,
                       current_user: dict = Depends(require_permission('tally.edit'))):
    with get_connection() as conn:
        with conn.cursor() as cur:
            receipt_db.lock_tally(cur, row_id)
            cur.execute("""MERGE INTO "FA_TALLY_RECEIPT_LAYOUT" p
                USING (SELECT :tid AS tid FROM DUAL) s ON (p."TALLY_ID" = s.tid)
                WHEN MATCHED THEN UPDATE SET p."SEPARATE_ROWS" = :value,
                    p."MODIFY_AT" = SYSTIMESTAMP, p."MODIFY_BY" = :actor
                WHEN NOT MATCHED THEN INSERT ("TALLY_ID", "SEPARATE_ROWS", "MODIFY_AT", "MODIFY_BY")
                    VALUES (:tid, :value, SYSTIMESTAMP, :actor)""",
                {'tid': row_id, 'value': 'yes' if item.separate_rows else 'no', 'actor': current_user['id']})
        conn.commit()
    return {'separate_rows': item.separate_rows}
