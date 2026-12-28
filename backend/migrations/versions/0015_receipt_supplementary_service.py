"""Optional full-amount supplementary service belonging to one detailed receipt."""


def upgrade(cursor):
    cursor.execute('''ALTER TABLE "fa_ghabz_anbar_header" ADD (
        "SUPPLEMENTARY_NAME" VARCHAR2(200 CHAR),
        "SUPPLEMENTARY_AMOUNT" NUMBER(15,0),
        CONSTRAINT "CK_GHABZ_SUPPLEMENTARY_AMOUNT" CHECK ("SUPPLEMENTARY_AMOUNT" >= 0)
    )''')
    # Oracle invalidates the receipt allotment trigger after altering its table.
    cursor.execute('''SELECT DISTINCT name FROM user_dependencies
        WHERE type = 'TRIGGER' AND referenced_name = 'fa_ghabz_anbar_header'
          AND referenced_owner = USER ''')
    for (name,) in cursor.fetchall():
        cursor.execute('ALTER TRIGGER "' + name.replace('"', '""') + '" COMPILE')
