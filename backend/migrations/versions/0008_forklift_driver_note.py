"""Optional forklift driver name attached to each tally."""


def upgrade(cursor):
    cursor.execute('ALTER TABLE "FA_TALI_HEADER" ADD ("FORKLIFT_DRIVER_NAME" VARCHAR2(200 CHAR))')
