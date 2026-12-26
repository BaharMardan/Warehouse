"""Export tariff is per whole ton rounded up, rather than per kilogram."""


def upgrade(cursor):
    cursor.execute('''UPDATE "FA_APP_SETTINGS" SET "UNIT"='ریال / تن',
        "DESCRIPTION"='وزن اظهار تقسیم بر ۱۰۰۰، گرد به بالای تن و ضرب در نرخ عملیات صادرات',
        "VALUE_NUMBER"=CASE WHEN "VALUE_NUMBER"=0 THEN 860000 ELSE "VALUE_NUMBER" END
        WHERE "SETTING_KEY"='export_operation_rate' ''')
