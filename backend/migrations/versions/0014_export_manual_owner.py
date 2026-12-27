"""Manual optional export headers, soft deletion and exit permit vehicle type."""


def upgrade(cursor):
    cursor.execute('''ALTER TABLE "FA_EXPORTS" ADD (
        "OWNER_NAME" VARCHAR2(250 CHAR), "OWNER_NATIONAL_ID" VARCHAR2(100 CHAR),
        "OWNER_ECONOMIC_CODE" VARCHAR2(100 CHAR), "OWNER_PHONE" VARCHAR2(100 CHAR),
        "OWNER_ADDRESS" VARCHAR2(550 CHAR), "VEHICLE_TYPE" VARCHAR2(100 CHAR),
        "IS_DELETED" VARCHAR2(3 CHAR) DEFAULT 'no' NOT NULL
    )''')
    cursor.execute('''UPDATE "FA_EXPORTS" e SET
        ("OWNER_NAME","OWNER_NATIONAL_ID","OWNER_ECONOMIC_CODE","OWNER_PHONE","OWNER_ADDRESS") =
        (SELECT COALESCE(NULLIF(TRIM(o."COMPANY_NAME"),''),TRIM(o."NAME" || ' ' || o."FAMILY")),
            COALESCE(o."NATIONAL_ID",o."NATIONAL_CODE"),o."ECONOMIC_CODE",o."PHONE",o."ADDRESS"
         FROM "FA_PRODUCT_OWNER" o WHERE o."ID_OWNER"=e."OWNER_ID")''')
    cursor.execute('''ALTER TABLE "FA_EXPORTS" MODIFY (
        "OWNER_ID" NULL, "PLATE" NULL, "DRIVER_NAME" NULL, "DRIVER_MOBILE" NULL,
        "KOTAZH" NULL, "DECLARED_WEIGHT" NULL, "SCALE_WEIGHT" NULL, "RECORD_DATE" NULL
    )''')
    cursor.execute('''SELECT constraint_name FROM user_constraints WHERE table_name='FA_EXPORTS'
        AND constraint_type='C' AND INSTR(REPLACE(search_condition_vc,' ',''), '"DECLARED_WEIGHT">0')>0''')
    for (name,) in cursor.fetchall():
        cursor.execute('ALTER TABLE "FA_EXPORTS" DROP CONSTRAINT "' + name.replace('"','""') + '"')
    cursor.execute('''ALTER TABLE "FA_EXPORTS" ADD CONSTRAINT "CK_EXPORT_DECLARED_NONNEG"
        CHECK ("DECLARED_WEIGHT">=0)''')
    cursor.execute('UPDATE "FA_EXPORTS" SET "OWNER_ID"=NULL')
