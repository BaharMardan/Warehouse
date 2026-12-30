"""Reuse voided child receipt numbers while preserving historical documents."""


def upgrade(cursor):
    # Create the new guards before removing the old, more restrictive ones.
    # A master keeps its reserved number/sequence even when voided, because the
    # issuing workflow revives that same master record after correction.
    reserved = '''("IS_DELETED" = 'no' OR "GHABZ_SEQ" = 0
        OR NVL("IS_MASTER", 'no') = 'yes')'''
    cursor.execute(f'''CREATE UNIQUE INDEX "UQ_GHABZ_REISSUE_NUMBER"
        ON "fa_ghabz_anbar_header" (CASE WHEN {reserved} THEN "GHABZ_NUMBER" END)''')
    cursor.execute(f'''CREATE UNIQUE INDEX "UQ_GHABZ_REISSUE_TALI_SEQ"
        ON "fa_ghabz_anbar_header" (
            CASE WHEN {reserved} AND "GHABZ_SEQ" IS NOT NULL THEN "TALI_ID" END,
            CASE WHEN {reserved} AND "GHABZ_SEQ" IS NOT NULL THEN "GHABZ_SEQ" END)''')
    cursor.execute('''ALTER TABLE "fa_ghabz_anbar_header"
        DROP CONSTRAINT "UQ_FA_GHABZ_NUMBER" DROP INDEX''')
    cursor.execute('DROP INDEX "UQ_FA_GHABZ_TALI_SEQ"')
    cursor.execute('ALTER INDEX "UQ_GHABZ_REISSUE_NUMBER" RENAME TO "UQ_FA_GHABZ_NUMBER"')
    cursor.execute('ALTER INDEX "UQ_GHABZ_REISSUE_TALI_SEQ" RENAME TO "UQ_FA_GHABZ_TALI_SEQ"')
    cursor.execute('''SELECT DISTINCT name FROM user_dependencies
        WHERE type = 'TRIGGER' AND referenced_name = 'fa_ghabz_anbar_header'
          AND referenced_owner = USER''')
    for (name,) in cursor.fetchall():
        cursor.execute('ALTER TRIGGER "' + name.replace('"', '""') + '" COMPILE')
