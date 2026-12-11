"""Finance approval with a fixed, server-timed automatic print deadline."""


def upgrade(cursor):
    cursor.execute('''CREATE TABLE "FA_INVOICE_PRINT_REQUEST" (
        "INVOICE_ID" NUMBER PRIMARY KEY REFERENCES "FA_SORAT_HESAB_HEADER" ("ID_SORAT"),
        "REQUESTED_BY" NUMBER NOT NULL,
        "REQUESTED_AT" DATE NOT NULL,
        "DEADLINE_AT" DATE NOT NULL,
        "APPROVED_BY" NUMBER,
        "APPROVED_AT" DATE,
        CONSTRAINT "CK_PRINT_APPROVAL_PAIR" CHECK (
            ("APPROVED_BY" IS NULL AND "APPROVED_AT" IS NULL) OR
            ("APPROVED_BY" IS NOT NULL AND "APPROVED_AT" IS NOT NULL))
    )''')
    cursor.execute('''INSERT INTO "FA_APP_SETTINGS" ("SETTING_KEY", "TITLE", "VALUE_NUMBER", "UNIT", "DESCRIPTION")
        SELECT 'invoice_print_timeout_minutes', 'مهلت تأیید چاپ صورتحساب', 3, 'دقیقه', 'Invoice print automatic approval timeout in minutes'
        FROM dual WHERE NOT EXISTS (SELECT 1 FROM "FA_APP_SETTINGS"
        WHERE "SETTING_KEY"='invoice_print_timeout_minutes')''')
