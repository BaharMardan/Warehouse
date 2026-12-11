"""A finance rejection takes precedence over the automatic approval deadline."""


def upgrade(cursor):
    cursor.execute('''ALTER TABLE "FA_INVOICE_PRINT_REQUEST" ADD (
        "REJECTED_BY" NUMBER, "REJECTED_AT" DATE, "REJECT_REASON" VARCHAR2(1000 CHAR),
        CONSTRAINT "CK_PRINT_REJECTION" CHECK (
            ("REJECTED_BY" IS NULL AND "REJECTED_AT" IS NULL AND "REJECT_REASON" IS NULL) OR
            ("REJECTED_BY" IS NOT NULL AND "REJECTED_AT" IS NOT NULL
                AND "REJECT_REASON" IS NOT NULL AND "APPROVED_AT" IS NULL))
    )''')
