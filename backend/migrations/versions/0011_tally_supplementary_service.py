"""Manual supplementary service price attached to a tally, never a catalog."""


def upgrade(cursor):
    cursor.execute('''ALTER TABLE "fa_tali_kala_other_service" ADD (
        "CUSTOM_NAME" VARCHAR2(200 CHAR), "CUSTOM_AMOUNT" NUMBER(18,0),
        CONSTRAINT "CK_TALLY_CUSTOM_SERVICE" CHECK ("CUSTOM_AMOUNT" IS NULL OR
            ("CUSTOM_AMOUNT">=0 AND "kala_other_service_id" IS NULL))
    )''')
