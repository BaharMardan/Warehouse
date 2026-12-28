# """قبض انبار (warehouse receipt) reads and the create-from-tally flow.

#   GET  /ghabz/list                            - all receipts, FK names resolved
#   GET  /ghabz/{id}/details                    - one receipt's line items
#   GET  /ghabz/from-tally/{tali_id}/allotments - per-HS-code allotment, issued
#                                                 and remaining quantities
#   POST /ghabz/from-tally/{tali_id}            - issue a receipt drawing quantities

# Plain field edits still go through the factory routers (/ghabz-header,
# /ghabz-details). Creation does not, because the receipt number has to be
# allocated in the same transaction as the insert -- see services/ghabz_numbering.

# Each receipt line is a draw against one normalized HS Code allotment. Goods
# group and packaging remain descriptive only; neither splits an allotment.

# Soft deletes release quantity: a deleted receipt line, a deleted receipt, and a
# deleted tally row all stop counting. This requires the amended trigger from
# migrate_ghabz_trigger_soft_delete.py -- the stock APEX trigger counts deleted
# rows forever, and ALLOTMENTS_SQL must agree with whichever version is installed
# or the picker will offer quantities the insert refuses.
# """
# import logging
# import re
# from datetime import datetime

# import oracledb
# from fastapi import APIRouter, Depends, HTTPException
# from pydantic import BaseModel

# from app.auth.deps import get_current_user
# from app.core.db import get_connection
# from app.services.base import fetch_all
# from app.services.ghabz_allotment import (
#     GhabzFromTallyInput,
#     annotate,
#     master_lines,
#     normalize_hscode,
#     plan_lines,
#     shared_anbar,
# )
# from app.services.ghabz_numbering import (
#     MasterAlreadyIssued,
#     TallyNotFound,
#     TallyNotNumbered,
#     allocate_ghabz_number,
#     find_by_number,
#     master_number,
# )

# router = APIRouter(prefix="/ghabz", tags=["ghabz"])

# logger = logging.getLogger(__name__)

# # Legal owners in the imported data keep their name in NAME rather than
# # COMPANY_NAME, so a bare CASE on TYPE returns blank for them. COALESCE reads
# # whichever column is actually populated.
# OWNER_NAME_SQL = """
#     COALESCE(
#         NULLIF(TRIM(o."COMPANY_NAME"), ''),
#         NULLIF(TRIM(o."NAME" || ' ' || o."FAMILY"), '')
#     )
# """

# LIST_SQL = f"""
# SELECT
#     h."ID_ghabz"            AS id_ghabz,
#     h."GHABZ_NUMBER"        AS ghabz_number,
#     h."GHABZ_SEQ"           AS ghabz_seq,
#     NVL(h."IS_MASTER", 'no') AS is_master,
#     h."number_ghabz"        AS number_ghabz,
#     h."NUMBER_tali"         AS number_tali,
#     h."TALI_ID"             AS tali_id,
#     h."DATE_UNLOADING"      AS date_unloading,
#     h."ID_MARZE"            AS id_marze,
#     t_marze."SYS_TERM_VALUE" AS marze_name,
#     h."ID_COUNTRY"          AS id_country,
#     t_country."SYS_TERM_VALUE" AS country_name,
#     h."ID_COMPANY"          AS id_company,
#     TRIM(c."COMPANY_NAME") AS company_name,
#     h."ID_PRODUCT_OWNEAR"   AS id_product_ownear,
#     {OWNER_NAME_SQL}        AS owner_name,
#     h."ID_anbar"            AS id_anbar,
#     a."NAME_ANBAR"          AS anbar_name,
#     u."USERNAME"            AS created_by_username,
#     u."FULL_NAME"           AS created_by_full_name
# FROM "fa_ghabz_anbar_header" h
# LEFT JOIN "FA_SYS_TERMS"              t_marze   ON t_marze."SYS_TERM_ID"   = h."ID_MARZE"
# LEFT JOIN "FA_SYS_TERMS"              t_country ON t_country."SYS_TERM_ID" = h."ID_COUNTRY"
# LEFT JOIN "FA_TRANSPORT_COMPANY"      c         ON c."ID_COMPANY"          = h."ID_COMPANY"
# LEFT JOIN "FA_PRODUCT_OWNER"          o         ON o."ID_OWNER"            = h."ID_PRODUCT_OWNEAR"
# LEFT JOIN "FA_ANBAR"                  a         ON a."ID_ANBAR"            = h."ID_anbar"
# LEFT JOIN "FA_USERS"                  u         ON u."ID"                  = h."CREATE_BY"
# WHERE h."IS_DELETED" = 'no'
#   AND (
#         -- APEX-era receipts carry no GHABZ_NUMBER and many never had lines
#         -- migrated. Hiding those would erase visible history, so the empty
#         -- check applies only to receipts this system issued.
#         h."GHABZ_NUMBER" IS NULL
#      OR EXISTS (
#             SELECT 1
#             FROM "FA_ghabz_anbar_DETAILES" d
#             WHERE d."ID_GHABZ_ANBAR_HEADAR" = h."ID_ghabz"
#               AND d."IS_DELETED" = 'no'
#         )
#       )
# ORDER BY h."ID_ghabz" DESC
# """

# # Header read for the detail screen and, later, the printed sheet. Separate from
# # the factory route because GHABZ_NUMBER must never be writable: it is allocated
# # server-side, and a model field would expose it to the header form's PUT.
# SUMMARY_SQL = f"""
# SELECT
#     h."ID_ghabz"             AS id_ghabz,
#     h."GHABZ_NUMBER"         AS ghabz_number,
#     h."GHABZ_SEQ"            AS ghabz_seq,
#     NVL(h."IS_MASTER", 'no') AS is_master,
#     h."number_ghabz"         AS number_ghabz,
#     h."TALI_ID"              AS tali_id,
#     h."NUMBER_tali"          AS number_tali,
#     h."NUMBER_KARANEH"       AS number_karaneh,
#     h."number_ghabz_uniqe"   AS number_ghabz_uniqe,
#     h."number_royea"         AS number_royea,
#     h."number_MARZE"         AS number_marze,
#     h."TRACKING_NUMBER"      AS tracking_number,
#     h."DATE_UNLOADING"       AS date_unloading,
#     h."DATE_ENTER_MARZE"     AS date_enter_marze,
#     h."ID_MARZE"             AS id_marze,
#     t_marze."SYS_TERM_VALUE" AS marze_name,
#     h."ID_COUNTRY"           AS id_country,
#     t_country."SYS_TERM_VALUE" AS country_name,
#     h."ID_COMPANY"           AS id_company,
#     TRIM(c."COMPANY_NAME")   AS company_name,
#     h."ID_PRODUCT_OWNEAR"    AS id_product_ownear,
#     {OWNER_NAME_SQL}         AS owner_name,
#     h."ID_anbar"             AS id_anbar,
#     a."NAME_ANBAR"           AS anbar_name,
#     a."NAME_MASOL"           AS anbar_masol,
#     h."NAME_ANBARDAR"        AS name_anbardar,
#     h."status_BIMEH"         AS status_bimeh,
#     h."NUMBER_BIMEH"         AS number_bimeh,
#     h."COMPANY_BIMEH"        AS company_bimeh,
#     h."DESCRIPTION"          AS description,
#     h."CREATE_AT"            AS create_at,
#     u."USERNAME"             AS created_by_username,
#     u."FULL_NAME"            AS created_by_full_name
# FROM "fa_ghabz_anbar_header" h
# LEFT JOIN "FA_SYS_TERMS"         t_marze   ON t_marze."SYS_TERM_ID"   = h."ID_MARZE"
# LEFT JOIN "FA_SYS_TERMS"         t_country ON t_country."SYS_TERM_ID" = h."ID_COUNTRY"
# LEFT JOIN "FA_TRANSPORT_COMPANY" c         ON c."ID_COMPANY"          = h."ID_COMPANY"
# LEFT JOIN "FA_PRODUCT_OWNER"     o         ON o."ID_OWNER"            = h."ID_PRODUCT_OWNEAR"
# LEFT JOIN "FA_ANBAR"             a         ON a."ID_ANBAR"            = h."ID_anbar"
# LEFT JOIN "FA_USERS"             u         ON u."ID"                  = h."CREATE_BY"
# WHERE h."ID_ghabz" = :hid AND h."IS_DELETED" = 'no'
# """

# DETAILS_SQL = """
# SELECT
#     d."ID_ghabz_anbar_DETAILS" AS id_ghabz_anbar_details,
#     d."ID_GHABZ_ANBAR_HEADAR"  AS id_ghabz_anbar_headar,
#     d."code_kala"              AS code_kala,
#     d."code_kala_kantiner"     AS code_kala_kantiner,
#     d."DESCRIPTION_KALA"       AS description_kala,
#     d."HSCODE"                 AS hscode,
#     d."TYPE_BASTEh"            AS type_basteh,
#     d."NUMBER_KALA"            AS number_kala,
#     d."NUMBER_KAntiner"        AS number_kantiner,
#     d."WEIGHTE_asnad"          AS weighte_asnad,
#     d."WEIGHTE_BASKOL"         AS weighte_baskol,
#     d."NUMBER_HAMEL"           AS number_hamel,
#     d."ID_TAGH_ANBAR"          AS id_tagh_anbar,
#     tg."NAME_TAGH"             AS tagh_name
# FROM "FA_ghabz_anbar_DETAILES" d
# LEFT JOIN "FA_TAGH_ANBAR" tg ON tg."ID_TAGH" = d."ID_TAGH_ANBAR"
# WHERE d."ID_GHABZ_ANBAR_HEADAR" = :hid AND d."IS_DELETED" = 'no'
# ORDER BY d."ID_ghabz_anbar_DETAILS"
# """

# # One row per normalized HS Code on the tally: what the tally allots, what the existing
# # receipts already took, and therefore what is still drawable. The descriptive
# # columns are representative values because several tally rows can share an HS
# # Code while differing in goods group, packaging, طاق or حامل.
# #
# # Every side filters soft deletes, matching TRG_CHK_GHABZ_TALI_LIMIT as amended
# # by migrate_ghabz_trigger_soft_delete.py. Deleting a receipt line, or a whole
# # receipt, releases its quantity back to the tally; deleting a tally row
# # withdraws the allotment it granted.
# #
# # These filters and the trigger's MUST move together. If this query excludes a
# # deleted receipt that the trigger still counts, the picker offers quantity the
# # insert then rejects with ORA-20001. Run the trigger migration first.
# ALLOTMENTS_SQL = """
# SELECT
#     g.code_kala             AS code_kala,
#     g.description_kala      AS description_kala,
#     g.hscode                AS hscode,
#     g.type_bastem           AS type_bastem,
#     g.id_anbar              AS id_anbar,
#     a."NAME_ANBAR"          AS anbar_name,
#     g.id_tagh_anbar         AS id_tagh_anbar,
#     tg."NAME_TAGH"          AS tagh_name,
#     g.number_hamel          AS number_hamel,
#     g.tally_line_count      AS tally_line_count,
#     g.tally_number_kala     AS tally_number_kala,
#     g.tally_weighte         AS tally_weighte,
#     g.tally_weighte_baskol  AS tally_weighte_baskol,
#     NVL((
#         SELECT SUM(d."NUMBER_KALA")
#         FROM "FA_ghabz_anbar_DETAILES" d
#         JOIN "fa_ghabz_anbar_header" h ON h."ID_ghabz" = d."ID_GHABZ_ANBAR_HEADAR"
#         WHERE h."TALI_ID" = :tid
#           AND UPPER(TRIM(d."HSCODE")) = g.hscode
#           AND d."IS_DELETED" = 'no'
#           AND h."IS_DELETED" = 'no'
#           AND NVL(h."IS_MASTER", 'no') = 'no'
#     ), 0) AS issued_number_kala,
#     NVL((
#         SELECT SUM(d."WEIGHTE_asnad")
#         FROM "FA_ghabz_anbar_DETAILES" d
#         JOIN "fa_ghabz_anbar_header" h ON h."ID_ghabz" = d."ID_GHABZ_ANBAR_HEADAR"
#         WHERE h."TALI_ID" = :tid
#           AND UPPER(TRIM(d."HSCODE")) = g.hscode
#           AND d."IS_DELETED" = 'no'
#           AND h."IS_DELETED" = 'no'
#           AND NVL(h."IS_MASTER", 'no') = 'no'
#     ), 0) AS issued_weighte_asnad,
#     NVL((
#         SELECT SUM(d."WEIGHTE_BASKOL")
#         FROM "FA_ghabz_anbar_DETAILES" d
#         JOIN "fa_ghabz_anbar_header" h ON h."ID_ghabz" = d."ID_GHABZ_ANBAR_HEADAR"
#         WHERE h."TALI_ID" = :tid
#           AND UPPER(TRIM(d."HSCODE")) = g.hscode
#           AND d."IS_DELETED" = 'no'
#           AND h."IS_DELETED" = 'no'
#           AND NVL(h."IS_MASTER", 'no') = 'no'
#     ), 0) AS issued_weighte_baskol
# FROM (
#     SELECT
#         MIN(t."CODE_GROUPE_KALA")       AS code_kala,
#         CASE WHEN COUNT(DISTINCT TRIM(t."DESCRIPTION_KALA")) > 1
#              THEN 'چند شرح کالا' ELSE MIN(t."DESCRIPTION_KALA") END AS description_kala,
#         UPPER(TRIM(t."HSCODE"))          AS hscode,
#         CASE WHEN COUNT(DISTINCT TRIM(t."TYPE_BASTEM")) > 1
#              THEN 'چند نوع بسته‌بندی' ELSE MIN(t."TYPE_BASTEM") END AS type_bastem,
#         MIN(t."ID_ANBAR")               AS id_anbar,
#         MIN(t."ID_TAGH_ANBAR")          AS id_tagh_anbar,
#         MIN(t."NUMBER_HAMEL")           AS number_hamel,
#         COUNT(*)                        AS tally_line_count,
#         NVL(SUM(t."NUMBER_KALA"), 0)    AS tally_number_kala,
#         NVL(SUM(t."WEIGHTE"), 0)        AS tally_weighte,
#         NVL(SUM(t."WEIGHTE_BASKOL"), 0) AS tally_weighte_baskol
#     FROM "FA_TALI_DETAILES" t
#     WHERE t."ID_HEADERS_TALI" = :tid
#       AND t."IS_DELETED" = 'no'
#     GROUP BY UPPER(TRIM(t."HSCODE"))
# ) g
# LEFT JOIN "FA_ANBAR"      a  ON a."ID_ANBAR" = g.id_anbar
# LEFT JOIN "FA_TAGH_ANBAR" tg ON tg."ID_TAGH" = g.id_tagh_anbar
# ORDER BY g.hscode
# """

# FROM_TALLY_READ = """
# SELECT "ID_TALI", "NUMBER_KARANEH", "TALI_NUMBER", "DATE_UNLOADING",
#        "DATE_ENTER_MARZE", "ID_MARZE", "ID_COUNTRY", "ID_COMPANY",
#        "ID_PRODUCT_OWNEAR", "NAME_ARZYAB", "NAME_ANBARDAR", "IS_BIMEH",
#        "NUMBER_BIMEH", "COMPANY_BIMEH", "RADEF_MARZE", "TRACKING_NUMBER",
#        "CUSTOMS_PROCEDURE"
# FROM "FA_TALI_HEADER" WHERE "ID_TALI" = :tid AND "IS_DELETED" = 'no'
# """

# INSERT_GHABZ = """
# INSERT INTO "fa_ghabz_anbar_header" (
#     "TALI_ID", "NUMBER_tali", "GHABZ_NUMBER", "GHABZ_SEQ",
#     "NUMBER_KARANEH", "number_royea", "number_MARZE", "TRACKING_NUMBER",
#     "DATE_UNLOADING", "DATE_ENTER_MARZE",
#     "ID_MARZE", "ID_COUNTRY", "ID_COMPANY", "ID_PRODUCT_OWNEAR", "ID_anbar",
#     "NAME_ANBARDAR", "status_BIMEH", "NUMBER_BIMEH", "COMPANY_BIMEH",
#     "IS_MASTER", "IS_DELETED", "CREATE_AT", "CREATE_BY"
# ) VALUES (
#     :tali_id, :number_tali, :ghabz_number, :ghabz_seq,
#     :number_karaneh, :number_royea, :number_marze, :tracking_number,
#     :date_unloading, :date_enter_marze,
#     :id_marze, :id_country, :id_company, :id_product_ownear, :id_anbar,
#     :name_anbardar, :status_bimeh, :number_bimeh, :company_bimeh,
#     :is_master, 'no', :created_at, :actor_id
# ) RETURNING "ID_ghabz" INTO :new_id
# """

# COUNT_LIVE_LINES_SQL = """
# SELECT COUNT(*)
# FROM "FA_ghabz_anbar_DETAILES"
# WHERE "ID_GHABZ_ANBAR_HEADAR" = :header_id
#   AND "IS_DELETED" = 'no'
# """

# REVIVE_MASTER_SQL = """
# UPDATE "fa_ghabz_anbar_header"
#    SET "IS_DELETED" = 'no', "MODIFY_AT" = SYSDATE, "MODIFY_BY" = :actor_id
#  WHERE "ID_ghabz" = :header_id
# """

# # A hard DELETE, against this project's soft-delete convention, and deliberately.
# #
# # The unique constraints on this table (FA_CON_تکرار_کدکلا, UQ_GHABZ_CODE_PACKAGE)
# # do not ignore soft-deleted rows, so a line marked deleted still occupies its
# # (header, code, packaging) slot. Rebuilding a master by soft-deleting the old
# # lines and inserting fresh ones therefore collides with the very rows it just
# # retired. The master is a regenerated snapshot of the tally with no archival
# # value of its own and nothing referencing its lines, so removing them outright
# # is safe here. This is NOT a licence to hard-delete elsewhere.
# CLEAR_MASTER_LINES_SQL = """
# DELETE FROM "FA_ghabz_anbar_DETAILES"
#  WHERE "ID_GHABZ_ANBAR_HEADAR" = :header_id
# """

# INSERT_LINE = """
# INSERT INTO "FA_ghabz_anbar_DETAILES" (
#     "ID_GHABZ_ANBAR_HEADAR", "code_kala", "DESCRIPTION_KALA", "HSCODE",
#     "TYPE_BASTEh", "NUMBER_KALA", "WEIGHTE_asnad", "WEIGHTE_BASKOL",
#     "NUMBER_HAMEL", "ID_TAGH_ANBAR", "IS_DELETED", "CREATE_AT", "CREATE_BY"
# ) VALUES (
#     :header_id, :code_kala, :description_kala, :hscode,
#     :type_basteh, :number_kala, :weighte_asnad, :weighte_baskol,
#     :number_hamel, :id_tagh_anbar, 'no', :created_at, :actor_id
# )
# """


# def _rows_with_columns(cursor) -> list[dict]:
#     columns = [column[0].lower() for column in cursor.description]
#     return [dict(zip(columns, row)) for row in cursor.fetchall()]







# def _returned_int(value) -> int:
#     result = value.getvalue()
#     if isinstance(result, (list, tuple)):
#         result = result[0]
#     return int(result)


# def _as_date(value):
#     if isinstance(value, str) and value:
#         return datetime.fromisoformat(value).date()
#     return value


# def _trigger_message(exc: oracledb.DatabaseError) -> str | None:
#     """Surface the trigger's own Persian text instead of a raw ORA- dump."""
#     text = str(exc)
#     for code in (
#         "ORA-20001", "ORA-20002", "ORA-20003",
#         "ORA-20010", "ORA-20011", "ORA-20012",
#     ):
#         if code in text:
#             fragment = text.split(code + ":", 1)[1]
#             return fragment.split("ORA-")[0].strip()
#     if "ORA-00001" in text:
#         # Unique constraints here do not ignore soft-deleted rows, so a line the
#         # operator "deleted" still blocks its combination. Say so plainly.
#         if "UQ_GHABZ_HEADER_HSCODE" in text:
#             return "برای هر HS Code فقط یک ردیف فعال در هر قبض انبار مجاز است."
#     return None


# def _oracle_code(exc: BaseException) -> str:
#     """Identify a database failure precisely enough to act on.

#     Oracle 23ai names the violated constraint and, via ORA-03301, the column
#     values that already exist. Reporting only "ORA-00001" throws that away and
#     costs a round trip, so the constraint and values come along.
#     """
#     text = " ".join(str(exc).split())
#     parts: list[str] = []

#     code = re.search(r"ORA-\d{5}", text)
#     parts.append(code.group(0) if code else "unknown")

#     constraint = re.search(r"constraint \(([^)]+)\)", text)
#     if constraint:
#         parts.append(constraint.group(1))

#     values = re.search(r"row with column values \(([^)]*)\)", text)
#     if values:
#         parts.append(values.group(1))

#     return " / ".join(parts)


# @router.get("/list", dependencies=[Depends(get_current_user)])
# def list_ghabz():
#     return fetch_all(LIST_SQL)


# @router.get("/from-tally/{tali_id}/allotments", dependencies=[Depends(get_current_user)])
# def list_ghabz_allotments(tali_id: int):
#     """Per HS Code: tally allotment, already issued, and what remains."""
#     return annotate(fetch_all(ALLOTMENTS_SQL, {"tid": tali_id}))


# @router.get("/{header_id}/summary", dependencies=[Depends(get_current_user)])
# def get_ghabz_summary(header_id: int):
#     """One receipt's header with FK names resolved, for the detail and print screens."""
#     rows = fetch_all(SUMMARY_SQL, {"hid": header_id})
#     if not rows:
#         raise HTTPException(status_code=404, detail="قبض انبار یافت نشد")
#     return rows[0]


# @router.get("/{header_id}/details", dependencies=[Depends(get_current_user)])
# def list_ghabz_details(header_id: int):
#     return fetch_all(DETAILS_SQL, {"hid": header_id})


# @router.post("/from-tally/{tali_id}/master", status_code=201)
# def create_master_ghabz(
#     tali_id: int,
#     current_user: dict = Depends(get_current_user),
# ):
#     """Issue the tally's master receipt: every HS Code at its full total.

#     Re-running this revives and rebuilds a previously deleted master instead of
#     issuing a new one. Number _0 is fixed, and UQ_FA_GHABZ_NUMBER does not ignore
#     soft-deleted rows, so a second master would collide -- rebuilding is both the
#     only safe option and the one the operator actually wants when the tally has
#     changed underneath.
#     """
#     with get_connection() as conn:
#         try:
#             with conn.cursor() as cursor:
#                 cursor.execute(FROM_TALLY_READ, {"tid": tali_id})
#                 tally_rows = _rows_with_columns(cursor)
#                 if not tally_rows:
#                     raise HTTPException(status_code=404, detail="تالی یافت نشد")
#                 tally = tally_rows[0]

#                 cursor.execute(ALLOTMENTS_SQL, {"tid": tali_id})
#                 allotments = _rows_with_columns(cursor)
#                 lines = master_lines(allotments)

#                 cursor.execute("SELECT SYSDATE FROM DUAL")
#                 created_at = cursor.fetchone()[0]
#                 actor_id = current_user["id"]

#                 # Work out the number first, then look for a row already
#                 # holding it. UQ_FA_GHABZ_NUMBER is what an insert collides
#                 # with, so that is the key worth searching on.
#                 ghabz_number, sequence, tali_number = master_number(cursor, tali_id)
#                 existing = find_by_number(cursor, ghabz_number)
#                 rebuilt = existing is not None

#                 if rebuilt:
#                     header_id, _, is_deleted, was_master = existing
#                     header_id = int(header_id)

#                     if str(was_master) != "yes":
#                         raise HTTPException(
#                             status_code=409,
#                             detail=(
#                                 f"شماره {ghabz_number} به یک قبض انبار عادی تعلق دارد "
#                                 "و نمی‌توان آن را به قبض مادر تبدیل کرد."
#                             ),
#                         )
#                     # An emptied master is not a master. Deleting its lines is
#                     # how an operator asks for it to be rebuilt, so only one
#                     # that still holds lines blocks a re-issue.
#                     cursor.execute(
#                         COUNT_LIVE_LINES_SQL, {"header_id": header_id}
#                     )
#                     live_lines = int(cursor.fetchone()[0])
#                     if str(is_deleted) == "no" and live_lines > 0:
#                         raise MasterAlreadyIssued(ghabz_number)

#                     cursor.execute(
#                         REVIVE_MASTER_SQL,
#                         {"header_id": header_id, "actor_id": actor_id},
#                     )
#                     cursor.execute(
#                         CLEAR_MASTER_LINES_SQL, {"header_id": header_id}
#                     )
#                 else:
#                     new_id_var = cursor.var(int)
#                     cursor.execute(
#                         INSERT_GHABZ,
#                         {
#                             "tali_id": tali_id,
#                             "number_tali": tali_number,
#                             "ghabz_number": ghabz_number,
#                             "ghabz_seq": sequence,
#                             "number_karaneh": tally.get("number_karaneh"),
#                             "number_royea": tally.get("customs_procedure"),
#                             "number_marze": tally.get("radef_marze"),
#                             "tracking_number": tally.get("tracking_number"),
#                             "date_unloading": _as_date(tally.get("date_unloading")),
#                             "date_enter_marze": _as_date(tally.get("date_enter_marze")),
#                             "id_marze": tally.get("id_marze"),
#                             "id_country": tally.get("id_country"),
#                             "id_company": tally.get("id_company"),
#                             "id_product_ownear": tally.get("id_product_ownear"),
#                             "id_anbar": shared_anbar(allotments),
#                             "name_anbardar": tally.get("name_anbardar"),
#                             "status_bimeh": tally.get("is_bimeh"),
#                             "number_bimeh": tally.get("number_bimeh"),
#                             "company_bimeh": tally.get("company_bimeh"),
#                             "is_master": "yes",
#                             "created_at": created_at,
#                             "actor_id": actor_id,
#                             "new_id": new_id_var,
#                         },
#                     )
#                     header_id = _returned_int(new_id_var)

#                 cursor.executemany(
#                     INSERT_LINE,
#                     [
#                         {
#                             "header_id": header_id,
#                             "created_at": created_at,
#                             "actor_id": actor_id,
#                             **line,
#                         }
#                         for line in lines
#                     ],
#                 )

#             conn.commit()
#             return {
#                 "id_ghabz": header_id,
#                 "ghabz_number": ghabz_number,
#                 "ghabz_seq": sequence,
#                 "line_count": len(lines),
#                 "is_master": True,
#                 "rebuilt": rebuilt,
#             }
#         except HTTPException:
#             conn.rollback()
#             raise
#         except MasterAlreadyIssued as exc:
#             conn.rollback()
#             raise HTTPException(
#                 status_code=400,
#                 detail=(
#                     f"قبض انبار مادر برای این تالی قبلاً با شماره {exc} صادر شده است."
#                 ),
#             ) from exc
#         except TallyNotFound as exc:
#             conn.rollback()
#             raise HTTPException(status_code=404, detail="تالی یافت نشد") from exc
#         except TallyNotNumbered as exc:
#             conn.rollback()
#             raise HTTPException(
#                 status_code=400,
#                 detail="این تالی شماره ندارد و نمی‌توان برای آن قبض انبار صادر کرد.",
#             ) from exc
#         except oracledb.DatabaseError as exc:
#             conn.rollback()
#             message = _trigger_message(exc)
#             if message:
#                 raise HTTPException(status_code=400, detail=message) from exc
#             logger.exception("صدور قبض انبار مادر ناموفق بود.")
#             raise HTTPException(
#                 status_code=500, detail=f"صدور قبض انبار مادر ناموفق بود. ({_oracle_code(exc)})"
#             ) from exc

# @router.post("/from-tally/{tali_id}", status_code=201)
# def create_ghabz_from_tally(
#     tali_id: int,
#     selection: GhabzFromTallyInput | None = None,
#     current_user: dict = Depends(get_current_user),
# ):
#     """Issue one receipt, drawing quantities per HS Code against the tally."""
#     requested = selection.lines if selection is not None else None

#     with get_connection() as conn:
#         try:
#             with conn.cursor() as cursor:
#                 cursor.execute(FROM_TALLY_READ, {"tid": tali_id})
#                 tally_rows = _rows_with_columns(cursor)
#                 if not tally_rows:
#                     raise HTTPException(status_code=404, detail="تالی یافت نشد")
#                 tally = tally_rows[0]

#                 cursor.execute(ALLOTMENTS_SQL, {"tid": tali_id})
#                 allotments = _rows_with_columns(cursor)
#                 by_hscode = {
#                     normalize_hscode(row["hscode"]): row
#                     for row in allotments
#                     if normalize_hscode(row.get("hscode"))
#                 }

#                 lines = plan_lines(requested, allotments, by_hscode)

#                 ghabz_number, sequence, tali_number = allocate_ghabz_number(
#                     cursor, tali_id
#                 )

#                 cursor.execute("SELECT SYSDATE FROM DUAL")
#                 created_at = cursor.fetchone()[0]

#                 new_id_var = cursor.var(int)
#                 cursor.execute(
#                     INSERT_GHABZ,
#                     {
#                         "tali_id": tali_id,
#                         "number_tali": tali_number,
#                         "ghabz_number": ghabz_number,
#                         "ghabz_seq": sequence,
#                         "number_karaneh": tally.get("number_karaneh"),
#                         "number_royea": tally.get("customs_procedure"),
#                         "number_marze": tally.get("radef_marze"),
#                         "tracking_number": tally.get("tracking_number"),
#                         "date_unloading": _as_date(tally.get("date_unloading")),
#                         "date_enter_marze": _as_date(tally.get("date_enter_marze")),
#                         "id_marze": tally.get("id_marze"),
#                         "id_country": tally.get("id_country"),
#                         "id_company": tally.get("id_company"),
#                         "id_product_ownear": tally.get("id_product_ownear"),
#                         "id_anbar": shared_anbar(
#                             [by_hscode[normalize_hscode(line["hscode"])] for line in lines]
#                         ),
#                         "name_anbardar": tally.get("name_anbardar"),
#                         "status_bimeh": tally.get("is_bimeh"),
#                         "number_bimeh": tally.get("number_bimeh"),
#                         "company_bimeh": tally.get("company_bimeh"),
#                         "is_master": "no",
#                         "created_at": created_at,
#                         "actor_id": current_user["id"],
#                         "new_id": new_id_var,
#                     },
#                 )
#                 new_id = _returned_int(new_id_var)

#                 cursor.executemany(
#                     INSERT_LINE,
#                     [
#                         {
#                             "header_id": new_id,
#                             "created_at": created_at,
#                             "actor_id": current_user["id"],
#                             **line,
#                         }
#                         for line in lines
#                     ],
#                 )

#             conn.commit()
#             return {
#                 "id_ghabz": new_id,
#                 "ghabz_number": ghabz_number,
#                 "ghabz_seq": sequence,
#                 "line_count": len(lines),
#             }
#         except HTTPException:
#             conn.rollback()
#             raise
#         except TallyNotFound as exc:
#             conn.rollback()
#             raise HTTPException(status_code=404, detail="تالی یافت نشد") from exc
#         except TallyNotNumbered as exc:
#             conn.rollback()
#             raise HTTPException(
#                 status_code=400,
#                 detail="این تالی شماره ندارد و نمی‌توان برای آن قبض انبار صادر کرد.",
#             ) from exc
#         except oracledb.DatabaseError as exc:
#             conn.rollback()
#             message = _trigger_message(exc)
#             if message:
#                 raise HTTPException(status_code=400, detail=message) from exc
#             logger.exception("تخصیص شماره و صدور قبض انبار ناموفق بود.")
#             raise HTTPException(
#                 status_code=500,
#                 detail=f"تخصیص شماره و صدور قبض انبار ناموفق بود. ({_oracle_code(exc)})",
#             ) from exc
#         except ValueError as exc:
#             conn.rollback()
#             logger.exception("تخصیص شماره و صدور قبض انبار ناموفق بود.")
#             raise HTTPException(
#                 status_code=500,
#                 detail=f"تخصیص شماره و صدور قبض انبار ناموفق بود. ({_oracle_code(exc)})",
#             ) from exc


"""قبض انبار (warehouse receipt) reads and the create-from-tally flow.

  GET  /ghabz/list                            - all receipts, FK names resolved
  GET  /ghabz/{id}/details                    - one receipt's line items
  GET  /ghabz/from-tally/{tali_id}/allotments - per-HS-code allotment, issued
                                                and remaining quantities
  POST /ghabz/from-tally/{tali_id}            - issue a receipt drawing quantities

Plain field edits still go through the factory routers (/ghabz-header,
/ghabz-details). Creation does not, because the receipt number has to be
allocated in the same transaction as the insert -- see services/ghabz_numbering.

Each receipt line is a draw against one normalized HS Code allotment. Goods
group and packaging remain descriptive only; neither splits an allotment.

Soft deletes release quantity: a deleted receipt line, a deleted receipt, and a
deleted tally row all stop counting. This requires the amended trigger from
migrate_ghabz_trigger_soft_delete.py -- the stock APEX trigger counts deleted
rows forever, and ALLOTMENTS_SQL must agree with whichever version is installed
or the picker will offer quantities the insert refuses.
"""
import logging
import re
from decimal import Decimal
from datetime import datetime

import oracledb
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from app.auth.deps import require_permission
from app.core.db import get_connection
from app.services.base import execute, fetch_all
from app.services import tally_handoff as handoff_rules
from app.services import receipt_db
from app.services.ghabz_allotment import (
    GhabzFromTallyInput,
    annotate,
    master_lines,
    normalize_hscode,
    plan_lines,
    shared_anbar,
)
from app.services.ghabz_numbering import (
    MasterAlreadyIssued,
    MasterNumberConflict,
    TallyNotFound,
    TallyNotNumbered,
    allocate_ghabz_number,
    find_master,
    master_number,
)

router = APIRouter(prefix="/ghabz", tags=["ghabz"])


class GhabzExtrasInput(BaseModel):
    number_ghabz_uniqe: int | None = None
    description: str | None = None
    pallet_quantity: int | None = Field(default=None, strict=True, ge=1)
    supplementary_name: str | None = Field(default=None, max_length=200)
    supplementary_amount: Decimal | None = Field(default=None, ge=0, allow_inf_nan=False,
                                               max_digits=15, decimal_places=0)

    @model_validator(mode='after')
    def validate_supplementary(self):
        if 'supplementary_name' in self.model_fields_set:
            self.supplementary_name = (self.supplementary_name or '').strip() or None
        if self.supplementary_name and self.supplementary_amount is None:
            raise ValueError('مبلغ خدمات تکمیلی و غیر متعارف الزامی است')
        return self

logger = logging.getLogger(__name__)

# Legal owners in the imported data keep their name in NAME rather than
# COMPANY_NAME, so a bare CASE on TYPE returns blank for them. COALESCE reads
# whichever column is actually populated.
OWNER_NAME_SQL = """
    COALESCE(
        NULLIF(TRIM(o."COMPANY_NAME"), ''),
        NULLIF(TRIM(o."NAME" || ' ' || o."FAMILY"), '')
    )
"""

LIST_SQL = f"""
SELECT
    h."ID_ghabz"            AS id_ghabz,
    h."GHABZ_NUMBER"        AS ghabz_number,
    h."GHABZ_SEQ"           AS ghabz_seq,
    NVL(h."IS_MASTER", 'no') AS is_master,
    h."number_ghabz"        AS number_ghabz,
    h."NUMBER_tali"         AS number_tali,
    h."TALI_ID"             AS tali_id,
    h."DATE_UNLOADING"      AS date_unloading,
    h."ID_MARZE"            AS id_marze,
    t_marze."SYS_TERM_VALUE" AS marze_name,
    h."ID_COUNTRY"          AS id_country,
    t_country."SYS_TERM_VALUE" AS country_name,
    h."ID_COMPANY"          AS id_company,
    TRIM(c."COMPANY_NAME") AS company_name,
    h."ID_PRODUCT_OWNEAR"   AS id_product_ownear,
    {OWNER_NAME_SQL}        AS owner_name,
    h."ID_anbar"            AS id_anbar,
    a."NAME_ANBAR"          AS anbar_name,
    u."USERNAME"            AS created_by_username,
    u."FULL_NAME"           AS created_by_full_name
FROM "fa_ghabz_anbar_header" h
LEFT JOIN "FA_SYS_TERMS"              t_marze   ON t_marze."SYS_TERM_ID"   = h."ID_MARZE"
LEFT JOIN "FA_SYS_TERMS"              t_country ON t_country."SYS_TERM_ID" = h."ID_COUNTRY"
LEFT JOIN "FA_TRANSPORT_COMPANY"      c         ON c."ID_COMPANY"          = h."ID_COMPANY"
LEFT JOIN "FA_PRODUCT_OWNER"          o         ON o."ID_OWNER"            = h."ID_PRODUCT_OWNEAR"
LEFT JOIN "FA_ANBAR"                  a         ON a."ID_ANBAR"            = h."ID_anbar"
LEFT JOIN "FA_USERS"                  u         ON u."ID"                  = h."CREATE_BY"
WHERE h."IS_DELETED" = 'no'
  AND (
        -- APEX-era receipts carry no GHABZ_NUMBER and many never had lines
        -- migrated. Hiding those would erase visible history, so the empty
        -- check applies only to receipts this system issued.
        h."GHABZ_NUMBER" IS NULL
     OR EXISTS (
            SELECT 1
            FROM "FA_ghabz_anbar_DETAILES" d
            WHERE d."ID_GHABZ_ANBAR_HEADAR" = h."ID_ghabz"
              AND d."IS_DELETED" = 'no'
        )
      )
ORDER BY h."ID_ghabz" DESC
"""

# Header read for the detail screen and, later, the printed sheet. Separate from
# the factory route because GHABZ_NUMBER must never be writable: it is allocated
# server-side, and a model field would expose it to the header form's PUT.
SUMMARY_SQL = f"""
SELECT
    h."ID_ghabz"             AS id_ghabz,
    h."GHABZ_NUMBER"         AS ghabz_number,
    h."GHABZ_SEQ"            AS ghabz_seq,
    NVL(h."IS_MASTER", 'no') AS is_master,
    h."number_ghabz"         AS number_ghabz,
    h."TALI_ID"              AS tali_id,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."TALI_NUMBER" ELSE h."NUMBER_tali" END)          AS number_tali,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."NUMBER_KARANEH" ELSE h."NUMBER_KARANEH" END)       AS number_karaneh,
    h."number_ghabz_uniqe"   AS number_ghabz_uniqe,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."CUSTOMS_PROCEDURE" ELSE h."number_royea" END)         AS number_royea,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."RADEF_MARZE" ELSE h."number_MARZE" END)         AS number_marze,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."TRACKING_NUMBER" ELSE h."TRACKING_NUMBER" END)      AS tracking_number,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."DATE_UNLOADING" ELSE h."DATE_UNLOADING" END)       AS date_unloading,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."DATE_ENTER_MARZE" ELSE h."DATE_ENTER_MARZE" END)     AS date_enter_marze,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."ID_MARZE" ELSE h."ID_MARZE" END)             AS id_marze,
    t_marze."SYS_TERM_VALUE" AS marze_name,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."ID_COUNTRY" ELSE h."ID_COUNTRY" END)           AS id_country,
    t_country."SYS_TERM_VALUE" AS country_name,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."ID_COMPANY" ELSE h."ID_COMPANY" END)           AS id_company,
    TRIM(c."COMPANY_NAME")   AS company_name,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."ID_PRODUCT_OWNEAR" ELSE h."ID_PRODUCT_OWNEAR" END)    AS id_product_ownear,
    {OWNER_NAME_SQL}         AS owner_name,
    h."ID_anbar"             AS id_anbar,
    a."NAME_ANBAR"           AS anbar_name,
    a."NAME_MASOL"           AS anbar_masol,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."NAME_ANBARDAR" ELSE h."NAME_ANBARDAR" END)        AS name_anbardar,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."IS_BIMEH" ELSE h."status_BIMEH" END)         AS status_bimeh,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."NUMBER_BIMEH" ELSE h."NUMBER_BIMEH" END)         AS number_bimeh,
    (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."COMPANY_BIMEH" ELSE h."COMPANY_BIMEH" END)        AS company_bimeh,
    h."PALLET_QUANTITY"      AS pallet_quantity,
    CASE t."IS_VOLUMETRIC" WHEN 'yes' THEN 'volumetric'
         WHEN 'no' THEN 'weight' ELSE t."IS_VOLUMETRIC" END AS cargo_type,
    t."VOLUMETRIC_PALLETS"   AS total_pallet_quantity,
    GREATEST(0, t."VOLUMETRIC_PALLETS" - (
        SELECT NVL(SUM(other."PALLET_QUANTITY"), 0)
        FROM "fa_ghabz_anbar_header" other
        WHERE other."TALI_ID" = h."TALI_ID"
          AND other."ID_ghabz" <> h."ID_ghabz"
          AND other."IS_DELETED" = 'no'
          AND NVL(other."IS_MASTER", 'no') = 'no'
    )) AS available_pallet_quantity,
    h."DESCRIPTION"          AS description,
    h."SUPPLEMENTARY_NAME"   AS supplementary_name,
    h."SUPPLEMENTARY_AMOUNT" AS supplementary_amount,
    h."CREATE_AT"            AS create_at,
    u."USERNAME"             AS created_by_username,
    u."FULL_NAME"            AS created_by_full_name
FROM "fa_ghabz_anbar_header" h
LEFT JOIN "FA_TALI_HEADER" t ON t."ID_TALI" = h."TALI_ID" AND t."IS_DELETED" = 'no'
LEFT JOIN "FA_SYS_TERMS"         t_marze   ON t_marze."SYS_TERM_ID"   = (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."ID_MARZE" ELSE h."ID_MARZE" END)
LEFT JOIN "FA_SYS_TERMS"         t_country ON t_country."SYS_TERM_ID" = (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."ID_COUNTRY" ELSE h."ID_COUNTRY" END)
LEFT JOIN "FA_TRANSPORT_COMPANY" c         ON c."ID_COMPANY"          = (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."ID_COMPANY" ELSE h."ID_COMPANY" END)
LEFT JOIN "FA_PRODUCT_OWNER"     o         ON o."ID_OWNER"            = (CASE WHEN t."ID_TALI" IS NOT NULL THEN t."ID_PRODUCT_OWNEAR" ELSE h."ID_PRODUCT_OWNEAR" END)
LEFT JOIN "FA_ANBAR"             a         ON a."ID_ANBAR"            = h."ID_anbar"
LEFT JOIN "FA_USERS"             u         ON u."ID"                  = h."CREATE_BY"
WHERE h."ID_ghabz" = :hid AND h."IS_DELETED" = 'no'
"""

DETAILS_SQL = """
SELECT
    d."ID_ghabz_anbar_DETAILS" AS id_ghabz_anbar_details,
    d."ID_GHABZ_ANBAR_HEADAR"  AS id_ghabz_anbar_headar,
    d."code_kala"              AS code_kala,
    p."CODE"                   AS goods_group_code,
    d."code_kala_kantiner"     AS code_kala_kantiner,
    d."DESCRIPTION_KALA"       AS description_kala,
    d."HSCODE"                 AS hscode,
    d."TYPE_BASTEh"            AS type_basteh,
    d."NUMBER_KALA"            AS number_kala,
    d."NUMBER_KAntiner"        AS number_kantiner,
    d."WEIGHTE_asnad"          AS weighte_asnad,
    d."WEIGHTE_BASKOL"         AS weighte_baskol,
    d."NUMBER_HAMEL"           AS number_hamel,
    d."ID_TAGH_ANBAR"          AS id_tagh_anbar,
    tg."NAME_TAGH"             AS tagh_name
FROM "FA_ghabz_anbar_DETAILES" d
LEFT JOIN "fa_kala_price" p ON p."id_kala_price" = d."code_kala"
LEFT JOIN "FA_TAGH_ANBAR" tg ON tg."ID_TAGH" = d."ID_TAGH_ANBAR"
WHERE d."ID_GHABZ_ANBAR_HEADAR" = :hid AND d."IS_DELETED" = 'no'
ORDER BY d."ID_ghabz_anbar_DETAILS"
"""

# One row per normalized HS Code on the tally: what the tally allots, what the existing
# receipts already took, and therefore what is still drawable. The descriptive
# columns are representative values because several tally rows can share an HS
# Code while differing in goods group, packaging, طاق or حامل.
#
# Every side filters soft deletes, matching TRG_CHK_GHABZ_TALI_LIMIT as amended
# by migrate_ghabz_trigger_soft_delete.py. Deleting a receipt line, or a whole
# receipt, releases its quantity back to the tally; deleting a tally row
# withdraws the allotment it granted.
#
# These filters and the trigger's MUST move together. If this query excludes a
# deleted receipt that the trigger still counts, the picker offers quantity the
# insert then rejects with ORA-20001. Run the trigger migration first.
ALLOTMENTS_SQL = """
SELECT
    g.code_kala             AS code_kala,
    g.description_kala      AS description_kala,
    g.hscode                AS hscode,
    g.type_bastem           AS type_bastem,
    g.id_anbar              AS id_anbar,
    a."NAME_ANBAR"          AS anbar_name,
    g.id_tagh_anbar         AS id_tagh_anbar,
    tg."NAME_TAGH"          AS tagh_name,
    g.number_hamel          AS number_hamel,
    g.tally_line_count      AS tally_line_count,
    g.tally_number_kala     AS tally_number_kala,
    g.tally_weighte         AS tally_weighte,
    g.tally_weighte_baskol  AS tally_weighte_baskol,
    NVL((
        SELECT SUM(d."NUMBER_KALA")
        FROM "FA_ghabz_anbar_DETAILES" d
        JOIN "fa_ghabz_anbar_header" h ON h."ID_ghabz" = d."ID_GHABZ_ANBAR_HEADAR"
        WHERE h."TALI_ID" = :tid
          AND UPPER(TRIM(d."HSCODE")) = g.hscode
          AND d."IS_DELETED" = 'no'
          AND h."IS_DELETED" = 'no'
          AND NVL(h."IS_MASTER", 'no') = 'no'
    ), 0) AS issued_number_kala,
    NVL((
        SELECT SUM(d."WEIGHTE_asnad")
        FROM "FA_ghabz_anbar_DETAILES" d
        JOIN "fa_ghabz_anbar_header" h ON h."ID_ghabz" = d."ID_GHABZ_ANBAR_HEADAR"
        WHERE h."TALI_ID" = :tid
          AND UPPER(TRIM(d."HSCODE")) = g.hscode
          AND d."IS_DELETED" = 'no'
          AND h."IS_DELETED" = 'no'
          AND NVL(h."IS_MASTER", 'no') = 'no'
    ), 0) AS issued_weighte_asnad,
    NVL((
        SELECT SUM(d."WEIGHTE_BASKOL")
        FROM "FA_ghabz_anbar_DETAILES" d
        JOIN "fa_ghabz_anbar_header" h ON h."ID_ghabz" = d."ID_GHABZ_ANBAR_HEADAR"
        WHERE h."TALI_ID" = :tid
          AND UPPER(TRIM(d."HSCODE")) = g.hscode
          AND d."IS_DELETED" = 'no'
          AND h."IS_DELETED" = 'no'
          AND NVL(h."IS_MASTER", 'no') = 'no'
    ), 0) AS issued_weighte_baskol
FROM (
    SELECT
        MIN(t."CODE_GROUPE_KALA")       AS code_kala,
        CASE WHEN COUNT(DISTINCT TRIM(t."DESCRIPTION_KALA")) > 1
             THEN 'چند شرح کالا' ELSE MIN(t."DESCRIPTION_KALA") END AS description_kala,
        UPPER(TRIM(t."HSCODE"))          AS hscode,
        CASE WHEN COUNT(DISTINCT TRIM(t."TYPE_BASTEM")) > 1
             THEN 'چند نوع بسته‌بندی' ELSE MIN(t."TYPE_BASTEM") END AS type_bastem,
        MIN(t."ID_ANBAR")               AS id_anbar,
        MIN(t."ID_TAGH_ANBAR")          AS id_tagh_anbar,
        MIN(t."NUMBER_HAMEL")           AS number_hamel,
        COUNT(*)                        AS tally_line_count,
        NVL(SUM(t."NUMBER_KALA"), 0)    AS tally_number_kala,
        NVL(SUM(t."WEIGHTE"), 0)        AS tally_weighte,
        NVL(SUM(t."WEIGHTE_BASKOL"), 0) AS tally_weighte_baskol
    FROM "FA_TALI_DETAILES" t
    WHERE t."ID_HEADERS_TALI" = :tid
      AND t."IS_DELETED" = 'no'
    GROUP BY UPPER(TRIM(t."HSCODE"))
) g
LEFT JOIN "FA_ANBAR"      a  ON a."ID_ANBAR" = g.id_anbar
LEFT JOIN "FA_TAGH_ANBAR" tg ON tg."ID_TAGH" = g.id_tagh_anbar
ORDER BY g.hscode
"""

FROM_TALLY_READ = """
SELECT "ID_TALI", "NUMBER_KARANEH", "TALI_NUMBER", "DATE_UNLOADING",
       "DATE_ENTER_MARZE", "ID_MARZE", "ID_COUNTRY", "ID_COMPANY",
       "ID_PRODUCT_OWNEAR", "NAME_ARZYAB", "NAME_ANBARDAR", "IS_BIMEH",
       "NUMBER_BIMEH", "COMPANY_BIMEH", "RADEF_MARZE", "TRACKING_NUMBER",
       "CUSTOMS_PROCEDURE", "HANDOFF_STEP"
FROM "FA_TALI_HEADER" WHERE "ID_TALI" = :tid AND "IS_DELETED" = 'no'
"""

INSERT_GHABZ = """
INSERT INTO "fa_ghabz_anbar_header" (
    "TALI_ID", "NUMBER_tali", "GHABZ_NUMBER", "GHABZ_SEQ",
    "NUMBER_KARANEH", "number_royea", "number_MARZE", "TRACKING_NUMBER",
    "DATE_UNLOADING", "DATE_ENTER_MARZE",
    "ID_MARZE", "ID_COUNTRY", "ID_COMPANY", "ID_PRODUCT_OWNEAR", "ID_anbar",
    "NAME_ANBARDAR", "status_BIMEH", "NUMBER_BIMEH", "COMPANY_BIMEH",
    "IS_MASTER", "IS_DELETED", "CREATE_AT", "CREATE_BY"
) VALUES (
    :tali_id, :number_tali, :ghabz_number, :ghabz_seq,
    :number_karaneh, :number_royea, :number_marze, :tracking_number,
    :date_unloading, :date_enter_marze,
    :id_marze, :id_country, :id_company, :id_product_ownear, :id_anbar,
    :name_anbardar, :status_bimeh, :number_bimeh, :company_bimeh,
    :is_master, 'no', :created_at, :actor_id
) RETURNING "ID_ghabz" INTO :new_id
"""

COUNT_LIVE_LINES_SQL = """
SELECT COUNT(*)
FROM "FA_ghabz_anbar_DETAILES"
WHERE "ID_GHABZ_ANBAR_HEADAR" = :header_id
  AND "IS_DELETED" = 'no'
"""

REVIVE_MASTER_SQL = """
UPDATE "fa_ghabz_anbar_header"
   SET "IS_DELETED" = 'no', "WORKFLOW_STATUS" = 'created', "ALLOCATION_RATIO" = NULL,
       "GHABZ_NUMBER" = :ghabz_number, "NUMBER_tali" = :tali_number,
       "FINALIZED_AT" = NULL, "FINALIZED_BY" = NULL,
       "INVOICE_ISSUED_AT" = NULL, "INVOICE_ISSUED_BY" = NULL,
       "MODIFY_AT" = SYSDATE, "MODIFY_BY" = :actor_id
 WHERE "ID_ghabz" = :header_id
"""

# A hard DELETE, against this project's soft-delete convention, and deliberately.
#
# The unique constraints on this table (FA_CON_تکرار_کدکلا, UQ_GHABZ_CODE_PACKAGE)
# do not ignore soft-deleted rows, so a line marked deleted still occupies its
# (header, code, packaging) slot. Rebuilding a master by soft-deleting the old
# lines and inserting fresh ones therefore collides with the very rows it just
# retired. The master is a regenerated snapshot of the tally with no archival
# value of its own and nothing referencing its lines, so removing them outright
# is safe here. This is NOT a licence to hard-delete elsewhere.
CLEAR_MASTER_LINES_SQL = """
DELETE FROM "FA_ghabz_anbar_DETAILES"
 WHERE "ID_GHABZ_ANBAR_HEADAR" = :header_id
"""

INSERT_LINE = """
INSERT INTO "FA_ghabz_anbar_DETAILES" (
    "ID_GHABZ_ANBAR_HEADAR", "code_kala", "DESCRIPTION_KALA", "HSCODE",
    "TYPE_BASTEh", "NUMBER_KALA", "WEIGHTE_asnad", "WEIGHTE_BASKOL",
    "NUMBER_HAMEL", "ID_TAGH_ANBAR", "IS_DELETED", "CREATE_AT", "CREATE_BY"
) VALUES (
    :header_id, :code_kala, :description_kala, :hscode,
    :type_basteh, :number_kala, :weighte_asnad, :weighte_baskol,
    :number_hamel, :id_tagh_anbar, 'no', :created_at, :actor_id
)
"""


def _rows_with_columns(cursor) -> list[dict]:
    columns = [column[0].lower() for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]







def _returned_int(value) -> int:
    result = value.getvalue()
    if isinstance(result, (list, tuple)):
        result = result[0]
    return int(result)


def _as_date(value):
    if isinstance(value, str) and value:
        return datetime.fromisoformat(value).date()
    return value


def _trigger_message(exc: oracledb.DatabaseError) -> str | None:
    """Surface the trigger's own Persian text instead of a raw ORA- dump."""
    text = str(exc)
    for code in (
        "ORA-20001", "ORA-20002", "ORA-20003",
        "ORA-20010", "ORA-20011", "ORA-20012",
    ):
        if code in text:
            fragment = text.split(code + ":", 1)[1]
            return fragment.split("ORA-")[0].strip()
    if "ORA-00001" in text:
        # Unique constraints here do not ignore soft-deleted rows, so a line the
        # operator "deleted" still blocks its combination. Say so plainly.
        if "UQ_GHABZ_HEADER_HSCODE" in text:
            return "برای هر HS Code فقط یک ردیف فعال در هر قبض انبار مجاز است."
    return None


def _oracle_code(exc: BaseException) -> str:
    """Identify a database failure precisely enough to act on.

    Oracle 23ai names the violated constraint and, via ORA-03301, the column
    values that already exist. Reporting only "ORA-00001" throws that away and
    costs a round trip, so the constraint and values come along.
    """
    text = " ".join(str(exc).split())
    parts: list[str] = []

    code = re.search(r"ORA-\d{5}", text)
    parts.append(code.group(0) if code else "unknown")

    constraint = re.search(r"constraint \(([^)]+)\)", text)
    if constraint:
        parts.append(constraint.group(1))

    values = re.search(r"row with column values \(([^)]*)\)", text)
    if values:
        parts.append(values.group(1))

    return " / ".join(parts)


@router.get("/list", dependencies=[Depends(require_permission("ghabz.view"))])
def list_ghabz():
    return fetch_all(LIST_SQL)


@router.get("/from-tally/{tali_id}/allotments", dependencies=[Depends(require_permission("ghabz.view"))])
def list_ghabz_allotments(tali_id: int):
    """Per HS Code: tally allotment, already issued, and what remains."""
    return annotate(fetch_all(ALLOTMENTS_SQL, {"tid": tali_id}))


def validate_pallet_quantity(quantity, is_master, cargo_type, total, allocated_other=0):
    if quantity is None:
        return
    if is_master == "yes" or cargo_type not in ("volumetric", "yes"):
        raise HTTPException(422, "تعداد پالت فقط برای قبض تفکیکی بار حجمی مجاز است")
    if total is None or total < 1:
        raise HTTPException(422, "تعداد کل پالت در تالی ثبت نشده است")
    available = max(0, total - allocated_other)
    if quantity > available:
        raise HTTPException(422, f"تعداد پالت قبض نباید بیشتر از پالت باقی‌مانده قابل تخصیص ({available}) باشد")


@router.put("/{header_id}/extras")
def update_ghabz_extras(
    header_id: int,
    payload: GhabzExtrasInput,
    current_user: dict = Depends(require_permission("ghabz.edit")),
):
    """Save receipt completion fields; validate pallet allocation against its tally."""
    provided = payload.model_dump(exclude_unset=True)
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT "TALI_ID" FROM "fa_ghabz_anbar_header"
                WHERE "ID_ghabz" = :hid AND "IS_DELETED" = 'no'
            """, {"hid": header_id})
            ref = cursor.fetchone()
            if ref is None:
                raise HTTPException(404, "قبض انبار یافت نشد")
            # Same tally-before-receipt lock order as receipt creation/handoff.
            cursor.execute("""
                SELECT "IS_VOLUMETRIC", "VOLUMETRIC_PALLETS"
                FROM "FA_TALI_HEADER"
                WHERE "ID_TALI" = :tid AND "IS_DELETED" = 'no' FOR UPDATE
            """, {"tid": ref[0]})
            tally = cursor.fetchone()
            cursor.execute("""
                SELECT NVL("IS_MASTER", 'no'), "TALI_ID", "WORKFLOW_STATUS"
                FROM "fa_ghabz_anbar_header"
                WHERE "ID_ghabz" = :hid AND "IS_DELETED" = 'no' FOR UPDATE
            """, {"hid": header_id})
            receipt = cursor.fetchone()
            if receipt is None:
                raise HTTPException(404, "قبض انبار یافت نشد")
            if receipt[1] != ref[0]:
                raise HTTPException(409, "تالی مرتبط تغییر کرده است؛ صفحه را تازه کنید")
            if "pallet_quantity" in provided:
                if receipt[2] in ("finalized", "invoice_issued"):
                    receipt_db.conflict("تعداد پالت قبض نهایی قابل تغییر نیست")
                cursor.execute("""
                    SELECT NVL(SUM("PALLET_QUANTITY"), 0)
                    FROM "fa_ghabz_anbar_header"
                    WHERE "TALI_ID" = :tid AND "ID_ghabz" <> :hid
                      AND "IS_DELETED" = 'no' AND NVL("IS_MASTER", 'no') = 'no'
                """, {"tid": ref[0], "hid": header_id})
                allocated_other = cursor.fetchone()[0]
                validate_pallet_quantity(provided["pallet_quantity"], receipt[0],
                                        tally[0] if tally else None, tally[1] if tally else None,
                                        allocated_other)
            if {'supplementary_name', 'supplementary_amount'} & provided.keys():
                if receipt[0] == 'yes':
                    raise HTTPException(422, 'خدمات تکمیلی و غیر متعارف مخصوص قبض فقط برای قبض تفکیکی مجاز است')
                if receipt[2] in ('finalized', 'invoice_issued'):
                    receipt_db.conflict('خدمات تکمیلی و غیر متعارف قبض نهایی قابل تغییر نیست؛ ابتدا قبض را برای اصلاح بازگردانید')
                cursor.execute('''SELECT COUNT(*) FROM "FA_SORAT_HESAB_HEADER"
                    WHERE "ID_GHABZ_ANBAR" = :hid AND NVL("SORAT_IS_DELETED", 'no') = 'no' ''',
                    {'hid': header_id})
                if cursor.fetchone()[0]:
                    receipt_db.conflict('این قبض صورتحساب فعال دارد؛ ابتدا صورتحساب را باطل کنید')
                # Both fields form one optional service; avoid partial stale updates.
                provided['supplementary_name'] = payload.supplementary_name
                provided['supplementary_amount'] = payload.supplementary_amount
            columns = {"number_ghabz_uniqe": "number_ghabz_uniqe",
                       "description": "DESCRIPTION", "pallet_quantity": "PALLET_QUANTITY",
                       "supplementary_name": "SUPPLEMENTARY_NAME",
                       "supplementary_amount": "SUPPLEMENTARY_AMOUNT"}
            if provided:
                assignments = [f'"{columns[key]}" = :{key}' for key in provided]
                assignments += ['"MODIFY_AT" = SYSDATE', '"MODIFY_BY" = :actor']
                cursor.execute(
                    'UPDATE "fa_ghabz_anbar_header" SET ' + ", ".join(assignments)
                    + ' WHERE "ID_ghabz" = :hid',
                    {**provided, "hid": header_id, "actor": current_user["id"]},
                )
            cursor.execute(SUMMARY_SQL, {"hid": header_id})
            result = _rows_with_columns(cursor)[0]
        conn.commit()
    return result



# Grouped receipt goods retain only a representative carrier. Read the full
# carrier set independently, preferring explicit receipt-to-tally allocations.
CARRIERS_SQL = """
WITH source_carriers AS (
    SELECT DISTINCT TRIM(t."NUMBER_HAMEL") AS number_hamel,
           t."CONTAINER_TYPE" AS container_type, TRIM(t."CONTAINER_NUMBER") AS container_number
    FROM "fa_ghabz_anbar_header" h
    JOIN "FA_TALI_DETAILES" t ON t."ID_HEADERS_TALI" = h."TALI_ID"
    WHERE h."ID_ghabz" = :hid AND h."IS_DELETED" = 'no'
      AND t."IS_DELETED" = 'no' AND TRIM(t."NUMBER_HAMEL") IS NOT NULL
      AND (
        EXISTS (SELECT 1 FROM "FA_GHABZ_TALLY_SOURCE" m
                WHERE m."RECEIPT_ID" = h."ID_ghabz"
                  AND m."TALLY_DETAIL_ID" = t."ID_TALI_DETAILS"
                  AND (m."QUANTITY_SHARE" > 0 OR m."WEIGHT_SHARE" > 0 OR m."BASKOL_SHARE" > 0))
        OR (NOT EXISTS (SELECT 1 FROM "FA_GHABZ_TALLY_SOURCE" m
                        WHERE m."RECEIPT_ID" = h."ID_ghabz")
            AND (h."IS_MASTER" = 'yes' OR EXISTS (
                SELECT 1 FROM "FA_ghabz_anbar_DETAILES" d
                WHERE d."ID_GHABZ_ANBAR_HEADAR" = h."ID_ghabz" AND d."IS_DELETED" = 'no'
                  AND UPPER(TRIM(d."HSCODE")) = UPPER(TRIM(t."HSCODE"))
            )))
      )
)
SELECT number_hamel, container_type, container_number FROM source_carriers
UNION
SELECT TRIM(d."NUMBER_HAMEL") AS number_hamel, NULL AS container_type, NULL AS container_number
FROM "FA_ghabz_anbar_DETAILES" d
JOIN "fa_ghabz_anbar_header" h ON h."ID_ghabz" = d."ID_GHABZ_ANBAR_HEADAR"
WHERE h."ID_ghabz" = :hid AND h."IS_DELETED" = 'no' AND d."IS_DELETED" = 'no'
  AND TRIM(d."NUMBER_HAMEL") IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM source_carriers)
ORDER BY number_hamel
"""


@router.get("/{header_id}/summary", dependencies=[Depends(require_permission("ghabz.view"))])
def get_ghabz_summary(header_id: int):
    """One receipt's header with FK names resolved, for the detail and print screens."""
    rows = fetch_all(SUMMARY_SQL, {"hid": header_id})
    if not rows:
        raise HTTPException(status_code=404, detail="قبض انبار یافت نشد")
    carriers = fetch_all(CARRIERS_SQL, {"hid": header_id})
    locations = fetch_all(LOCATIONS_SQL, {"hid": header_id})
    anbars = list(dict.fromkeys(str(row['anbar_name']).strip() for row in locations if row.get('anbar_name')))
    if anbars:
        rows[0]['anbar_name'] = '، '.join(anbars)
    return {**rows[0], "carrier_details": carriers, "carriers": list(dict.fromkeys(
        str(row["number_hamel"]).strip() for row in carriers if row.get("number_hamel")
    ))}


# Reuse the receipt allocation rules, restricted to the selected goods group.
LINE_CARRIERS_SQL = CARRIERS_SQL.replace(
    'AND t."IS_DELETED" = \'no\'',
    'AND UPPER(TRIM(t."HSCODE")) = :hscode AND t."IS_DELETED" = \'no\'',
).replace(
    'AND TRIM(d."NUMBER_HAMEL") IS NOT NULL',
    'AND UPPER(TRIM(d."HSCODE")) = :hscode AND TRIM(d."NUMBER_HAMEL") IS NOT NULL',
)


# Read original descriptions without SQL string aggregation limits. Explicit
# allocations take precedence; older receipts fall back to their HS-code groups.
DESCRIPTIONS_SQL = """
SELECT UPPER(TRIM(t."HSCODE")) AS hscode,
       t."DESCRIPTION_KALA" AS description_kala
FROM "fa_ghabz_anbar_header" h
JOIN "FA_TALI_DETAILES" t ON t."ID_HEADERS_TALI" = h."TALI_ID"
WHERE h."ID_ghabz" = :hid AND h."IS_DELETED" = 'no' AND t."IS_DELETED" = 'no'
  AND (
    EXISTS (SELECT 1 FROM "FA_GHABZ_TALLY_SOURCE" m
            WHERE m."RECEIPT_ID" = h."ID_ghabz"
              AND m."TALLY_DETAIL_ID" = t."ID_TALI_DETAILS"
              AND (m."QUANTITY_SHARE" > 0 OR m."WEIGHT_SHARE" > 0 OR m."BASKOL_SHARE" > 0))
    OR NOT EXISTS (SELECT 1 FROM "FA_GHABZ_TALLY_SOURCE" m
                   WHERE m."RECEIPT_ID" = h."ID_ghabz")
  )
ORDER BY t."ID_TALI_DETAILS"
"""


# Reuse the receipt-to-original-row scope for locations, including legacy HS groups.
LOCATIONS_SQL = DESCRIPTIONS_SQL.replace(
    't."DESCRIPTION_KALA" AS description_kala',
    'a."NAME_ANBAR" AS anbar_name, tg."NAME_TAGH" AS tagh_name',
).replace(
    'WHERE h."ID_ghabz" = :hid',
    'LEFT JOIN "FA_ANBAR" a ON a."ID_ANBAR" = t."ID_ANBAR" '
    'LEFT JOIN "FA_TAGH_ANBAR" tg ON tg."ID_TAGH" = t."ID_TAGH_ANBAR" '
    'WHERE h."ID_ghabz" = :hid',
).replace(
    'AND t."IS_DELETED" = \'no\'',
    """AND t."IS_DELETED" = 'no'
    AND EXISTS (SELECT 1 FROM "FA_ghabz_anbar_DETAILES" d
        WHERE d."ID_GHABZ_ANBAR_HEADAR" = h."ID_ghabz" AND d."IS_DELETED" = 'no'
          AND UPPER(TRIM(d."HSCODE")) = UPPER(TRIM(t."HSCODE")))""",
)


def receipt_locations(sources):
    result = {}
    for source in sources:
        key = normalize_hscode(source.get('hscode'))
        group = result.setdefault(key, {'anbar_names': [], 'tagh_names': []})
        for field in ('anbar', 'tagh'):
            name = str(source.get(field + '_name') or '').strip()
            if name and name not in group[field + '_names']:
                group[field + '_names'].append(name)
    return result


def receipt_descriptions(sources):
    grouped = {}
    for source in sources:
        key = normalize_hscode(source.get("hscode"))
        grouped.setdefault(key, []).append(str(source.get("description_kala") or "").strip())
    result = {}
    for key, descriptions in grouped.items():
        distinct = list(dict.fromkeys(text for text in descriptions if text))
        if not distinct:
            continue
        text = "، ".join(distinct)
        if len(distinct) > 1:
            count = str(len(descriptions)).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
            text += f" ({count} ردیف)"
        result[key] = text
    return result


RECEIPT_LAYOUT_SQL = """SELECT p."SEPARATE_ROWS" AS separate_rows
FROM "fa_ghabz_anbar_header" h
JOIN "FA_TALLY_RECEIPT_LAYOUT" p ON p."TALLY_ID" = h."TALI_ID"
WHERE h."ID_ghabz" = :hid AND h."IS_DELETED" = 'no'"""

LAYOUT_SOURCES_SQL = """SELECT t."ID_TALI_DETAILS" AS id, t."HSCODE" AS hscode,
    t."DESCRIPTION_KALA" AS description_kala, t."CODE_GROUPE_KALA" AS code_kala,
    p."CODE" AS goods_group_code, t."TYPE_BASTEM" AS type_basteh,
    t."ID_ANBAR" AS id_anbar, a."NAME_ANBAR" AS anbar_name,
    t."ID_TAGH_ANBAR" AS id_tagh_anbar, tg."NAME_TAGH" AS tagh_name,
    t."NUMBER_HAMEL" AS number_hamel, t."NUMBER_KALA" AS number_kala,
    t."WEIGHTE" AS weighte_asnad, t."WEIGHTE_BASKOL" AS weighte_baskol
FROM "FA_TALI_DETAILES" t
LEFT JOIN "fa_kala_price" p ON p."id_kala_price" = t."CODE_GROUPE_KALA"
LEFT JOIN "FA_ANBAR" a ON a."ID_ANBAR" = t."ID_ANBAR"
LEFT JOIN "FA_TAGH_ANBAR" tg ON tg."ID_TAGH" = t."ID_TAGH_ANBAR"
WHERE t."ID_HEADERS_TALI" = :tid AND t."IS_DELETED" = 'no'
ORDER BY t."ID_TALI_DETAILS"
"""


def separate_receipt_details(header_id, rows):
    from app.services.receipt_layout import separate_lines
    from app.routers.receipt_workflow import preview_sources
    with get_connection() as conn:
        with conn.cursor() as cur:
            current, siblings, _ = receipt_db.receipt(cur, header_id)
            sources = receipt_db.rows(cur, LAYOUT_SOURCES_SQL, {'tid': current['tally_id']})
            try:
                selections = None if current['is_master'] == 'yes' else preview_sources(cur, current, siblings)
                return separate_lines(rows, sources, selections)
            except ValueError as exc:
                raise HTTPException(409, 'تخصیص ردیف‌های اصلی با جمع قبض مطابق نیست؛ ردیف‌های مرتبط با قبض را بررسی کنید.') from exc


@router.get("/{header_id}/details", dependencies=[Depends(require_permission("ghabz.view"))])
def list_ghabz_details(header_id: int):
    rows = fetch_all(DETAILS_SQL, {"hid": header_id})
    layout = fetch_all(RECEIPT_LAYOUT_SQL, {"hid": header_id}) if rows else []
    if layout and layout[0]['separate_rows'] == 'yes':
        return separate_receipt_details(header_id, rows)
    descriptions = receipt_descriptions(fetch_all(DESCRIPTIONS_SQL, {"hid": header_id})) if rows else {}
    locations = receipt_locations(fetch_all(LOCATIONS_SQL, {"hid": header_id})) if rows else {}
    by_hscode = {}
    for row in rows:
        hscode = str(row.get("hscode") or "").strip().upper()
        if hscode and hscode not in by_hscode:
            carriers = fetch_all(LINE_CARRIERS_SQL, {"hid": header_id, "hscode": hscode})
            by_hscode[hscode] = list(dict.fromkeys(
                str(item["number_hamel"]).strip() for item in carriers if item.get("number_hamel")
            ))
        fallback = str(row.get("number_hamel") or "").strip()
        row["carriers"] = by_hscode.get(hscode, [fallback] if fallback else [])
        if hscode in locations:
            row.update(locations[hscode])
            row['anbar_name'] = '، '.join(row['anbar_names']) or None
            if row['tagh_names']:
                row['tagh_name'] = '، '.join(row['tagh_names'])
        if hscode in descriptions:
            row["description_kala"] = descriptions[hscode]
    return rows


@router.post("/from-tally/{tali_id}/master", status_code=201)
def create_master_ghabz(
    tali_id: int,
    current_user: dict = Depends(require_permission("ghabz.issue")),
):
    """Issue the tally's master receipt: every HS Code at its full total.

    Re-running this revives and rebuilds a previously deleted master instead of
    issuing a new one. The master's number (sequence 0, printed without a suffix)
    is fixed, and UQ_FA_GHABZ_NUMBER does not ignore
    only safe option and the one the operator actually wants when the tally has
    changed underneath.
    """
    with get_connection() as conn:
        try:
            with conn.cursor() as cursor:
                receipt_db.lock_tally(cursor, tali_id)
                related_receipts = receipt_db.receipts(cursor, tali_id)
                cursor.execute(FROM_TALLY_READ, {"tid": tali_id})
                tally_rows = _rows_with_columns(cursor)
                if not tally_rows:
                    raise HTTPException(status_code=404, detail="تالی یافت نشد")
                tally = tally_rows[0]
                blocked = handoff_rules.issue_receipt_error(tally.get("handoff_step"))
                if blocked and not related_receipts:
                    raise HTTPException(status_code=409, detail=blocked)

                cursor.execute(ALLOTMENTS_SQL, {"tid": tali_id})
                allotments = _rows_with_columns(cursor)
                lines = master_lines(allotments)

                cursor.execute("SELECT SYSDATE FROM DUAL")
                created_at = cursor.fetchone()[0]
                actor_id = current_user["id"]

                # Sequence zero belongs to the tally even when its printed
                # number changed after the old master was voided.
                ghabz_number, sequence, tali_number = master_number(cursor, tali_id)
                existing = find_master(cursor, tali_id, ghabz_number)
                rebuilt = existing is not None

                if rebuilt:
                    header_id, _, is_deleted, was_master = existing
                    header_id = int(header_id)

                    if str(was_master) != "yes":
                        raise HTTPException(
                            status_code=409,
                            detail=(
                                f"شماره {ghabz_number} به یک قبض انبار عادی تعلق دارد "
                                "و نمی‌توان آن را به قبض مادر تبدیل کرد."
                            ),
                        )
                    # An emptied master is not a master. Deleting its lines is
                    # how an operator asks for it to be rebuilt, so only one
                    # that still holds lines blocks a re-issue.
                    cursor.execute(
                        COUNT_LIVE_LINES_SQL, {"header_id": header_id}
                    )
                    live_lines = int(cursor.fetchone()[0])
                    if str(is_deleted) == "no" and live_lines > 0:
                        raise MasterAlreadyIssued(ghabz_number)

                    cursor.execute(
                        REVIVE_MASTER_SQL,
                        {"header_id": header_id, "actor_id": actor_id,
                         "ghabz_number": ghabz_number, "tali_number": tali_number},
                    )
                    cursor.execute('DELETE FROM "FA_GHABZ_TALLY_SOURCE" WHERE "RECEIPT_ID" = :id',
                                   {"id": header_id})
                    cursor.execute(
                        CLEAR_MASTER_LINES_SQL, {"header_id": header_id}
                    )
                else:
                    new_id_var = cursor.var(int)
                    cursor.execute(
                        INSERT_GHABZ,
                        {
                            "tali_id": tali_id,
                            "number_tali": tali_number,
                            "ghabz_number": ghabz_number,
                            "ghabz_seq": sequence,
                            "number_karaneh": tally.get("number_karaneh"),
                            "number_royea": tally.get("customs_procedure"),
                            "number_marze": tally.get("radef_marze"),
                            "tracking_number": tally.get("tracking_number"),
                            "date_unloading": _as_date(tally.get("date_unloading")),
                            "date_enter_marze": _as_date(tally.get("date_enter_marze")),
                            "id_marze": tally.get("id_marze"),
                            "id_country": tally.get("id_country"),
                            "id_company": tally.get("id_company"),
                            "id_product_ownear": tally.get("id_product_ownear"),
                            "id_anbar": shared_anbar(allotments),
                            "name_anbardar": tally.get("name_anbardar"),
                            "status_bimeh": tally.get("is_bimeh"),
                            "number_bimeh": tally.get("number_bimeh"),
                            "company_bimeh": tally.get("company_bimeh"),
                            "is_master": "yes",
                            "created_at": created_at,
                            "actor_id": actor_id,
                            "new_id": new_id_var,
                        },
                    )
                    header_id = _returned_int(new_id_var)

                cursor.executemany(
                    INSERT_LINE,
                    [
                        {
                            "header_id": header_id,
                            "created_at": created_at,
                            "actor_id": actor_id,
                            **line,
                        }
                        for line in lines
                    ],
                )

                from app.services.handoff_notifications import record
                record(cursor, "keeper", tali_id, int(current_user["id"]), header_id)

            conn.commit()
            return {
                "id_ghabz": header_id,
                "ghabz_number": ghabz_number,
                "ghabz_seq": sequence,
                "line_count": len(lines),
                "is_master": True,
                "rebuilt": rebuilt,
            }
        except HTTPException:
            conn.rollback()
            raise
        except MasterNumberConflict as exc:
            conn.rollback()
            raise HTTPException(status_code=409, detail="شماره قبض جدید قبلاً برای قبض دیگری استفاده شده است.") from exc
        except MasterAlreadyIssued as exc:
            conn.rollback()
            raise HTTPException(
                status_code=400,
                detail=(
                    f"قبض انبار مادر برای این تالی قبلاً با شماره {exc} صادر شده است."
                ),
            ) from exc
        except TallyNotFound as exc:
            conn.rollback()
            raise HTTPException(status_code=404, detail="تالی یافت نشد") from exc
        except TallyNotNumbered as exc:
            conn.rollback()
            raise HTTPException(
                status_code=400,
                detail="این تالی شماره ندارد و نمی‌توان برای آن قبض انبار صادر کرد.",
            ) from exc
        except oracledb.DatabaseError as exc:
            conn.rollback()
            message = _trigger_message(exc)
            if message:
                raise HTTPException(status_code=400, detail=message) from exc
            logger.exception("صدور قبض انبار مادر ناموفق بود.")
            raise HTTPException(
                status_code=500, detail=f"صدور قبض انبار مادر ناموفق بود. ({_oracle_code(exc)})"
            ) from exc

@router.post("/from-tally/{tali_id}", status_code=201)
def create_ghabz_from_tally(
    tali_id: int,
    selection: GhabzFromTallyInput | None = None,
    current_user: dict = Depends(require_permission("ghabz.issue")),
):
    """Issue one receipt, drawing quantities per HS Code against the tally."""
    requested = selection.lines if selection is not None else None

    with get_connection() as conn:
        try:
            with conn.cursor() as cursor:
                receipt_db.lock_tally(cursor, tali_id)
                related_receipts = receipt_db.receipts(cursor, tali_id)
                cursor.execute(FROM_TALLY_READ, {"tid": tali_id})
                tally_rows = _rows_with_columns(cursor)
                if not tally_rows:
                    raise HTTPException(status_code=404, detail="تالی یافت نشد")
                tally = tally_rows[0]
                blocked = handoff_rules.issue_receipt_error(tally.get("handoff_step"))
                if blocked and not related_receipts:
                    raise HTTPException(status_code=409, detail=blocked)

                cursor.execute(ALLOTMENTS_SQL, {"tid": tali_id})
                allotments = _rows_with_columns(cursor)
                by_hscode = {
                    normalize_hscode(row["hscode"]): row
                    for row in allotments
                    if normalize_hscode(row.get("hscode"))
                }

                if any(r["is_master"] == "yes" and r["status"] in ("finalized", "invoice_issued")
                       for r in related_receipts):
                    receipt_db.conflict("پس از ثبت نهایی قبض کلی، ایجاد قبض تفکیکی مجاز نیست")
                lines = plan_lines(requested, allotments, by_hscode)

                ghabz_number, sequence, tali_number = allocate_ghabz_number(
                    cursor, tali_id
                )

                cursor.execute("SELECT SYSDATE FROM DUAL")
                created_at = cursor.fetchone()[0]

                new_id_var = cursor.var(int)
                cursor.execute(
                    INSERT_GHABZ,
                    {
                        "tali_id": tali_id,
                        "number_tali": tali_number,
                        "ghabz_number": ghabz_number,
                        "ghabz_seq": sequence,
                        "number_karaneh": tally.get("number_karaneh"),
                        "number_royea": tally.get("customs_procedure"),
                        "number_marze": tally.get("radef_marze"),
                        "tracking_number": tally.get("tracking_number"),
                        "date_unloading": _as_date(tally.get("date_unloading")),
                        "date_enter_marze": _as_date(tally.get("date_enter_marze")),
                        "id_marze": tally.get("id_marze"),
                        "id_country": tally.get("id_country"),
                        "id_company": tally.get("id_company"),
                        "id_product_ownear": tally.get("id_product_ownear"),
                        "id_anbar": shared_anbar(
                            [by_hscode[normalize_hscode(line["hscode"])] for line in lines]
                        ),
                        "name_anbardar": tally.get("name_anbardar"),
                        "status_bimeh": tally.get("is_bimeh"),
                        "number_bimeh": tally.get("number_bimeh"),
                        "company_bimeh": tally.get("company_bimeh"),
                        "is_master": "no",
                        "created_at": created_at,
                        "actor_id": current_user["id"],
                        "new_id": new_id_var,
                    },
                )
                new_id = _returned_int(new_id_var)

                cursor.executemany(
                    INSERT_LINE,
                    [
                        {
                            "header_id": new_id,
                            "created_at": created_at,
                            "actor_id": current_user["id"],
                            **line,
                        }
                        for line in lines
                    ],
                )

                from app.services.handoff_notifications import record
                record(cursor, "keeper", tali_id, int(current_user["id"]), new_id)

            conn.commit()
            return {
                "id_ghabz": new_id,
                "ghabz_number": ghabz_number,
                "ghabz_seq": sequence,
                "line_count": len(lines),
            }
        except HTTPException:
            conn.rollback()
            raise
        except TallyNotFound as exc:
            conn.rollback()
            raise HTTPException(status_code=404, detail="تالی یافت نشد") from exc
        except TallyNotNumbered as exc:
            conn.rollback()
            raise HTTPException(
                status_code=400,
                detail="این تالی شماره ندارد و نمی‌توان برای آن قبض انبار صادر کرد.",
            ) from exc
        except oracledb.DatabaseError as exc:
            conn.rollback()
            message = _trigger_message(exc)
            if message:
                raise HTTPException(status_code=400, detail=message) from exc
            logger.exception("تخصیص شماره و صدور قبض انبار ناموفق بود.")
            raise HTTPException(
                status_code=500,
                detail=f"تخصیص شماره و صدور قبض انبار ناموفق بود. ({_oracle_code(exc)})",
            ) from exc
        except ValueError as exc:
            conn.rollback()
            logger.exception("تخصیص شماره و صدور قبض انبار ناموفق بود.")
            raise HTTPException(
                status_code=500,
                detail=f"تخصیص شماره و صدور قبض انبار ناموفق بود. ({_oracle_code(exc)})",
            ) from exc
