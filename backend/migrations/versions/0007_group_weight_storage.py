"""Optional grouping and whole-ton rounding for weight-cargo storage."""


def upgrade(cursor):
    cursor.execute('''ALTER TABLE "FA_TALLY_RECEIPT_LAYOUT" ADD (
        "GROUP_WEIGHT_STORAGE" VARCHAR2(3 CHAR) DEFAULT 'no' NOT NULL,
        CONSTRAINT "CK_GROUP_WEIGHT_STORAGE" CHECK ("GROUP_WEIGHT_STORAGE" IN ('yes','no'))
    )''')
