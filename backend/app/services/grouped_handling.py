"""Whole-ton rounding after grouping selected weight-cargo handling rows."""
from collections import defaultdict
from decimal import Decimal, ROUND_CEILING
from app.services import receipt_db as db
from app.services.storage_calc import round_rial

PREFERENCE_SQL = '''SELECT t."IS_VOLUMETRIC" AS cargo, p."GROUP_WEIGHT_STORAGE" AS enabled
    FROM "FA_TALI_HEADER" t LEFT JOIN "FA_TALLY_RECEIPT_LAYOUT" p ON p."TALLY_ID"=t."ID_TALI"
    WHERE t."ID_TALI"=:tid'''
GOODS_SQL = '''SELECT d."ID_TALI_DETAILS" AS id, d."HSCODE" AS hscode,
    d."NUMBER_HAMEL" AS number_hamel, d."WEIGHTE" AS weight,
    p."price_unloding" AS unloading_rate, p."price_loading" AS loading_rate
    FROM "FA_TALI_DETAILES" d LEFT JOIN "fa_kala_price" p
    ON p."id_kala_price"=d."CODE_GROUPE_KALA"
    WHERE d."ID_HEADERS_TALI"=:tid AND d."IS_DELETED"='no'
    ORDER BY d."ID_TALI_DETAILS"'''


def grouped_handling(rows, goods):
    result = [dict(row) for row in rows]
    for pricing, kind in [('unloading', 'strip'), ('loading', 'stuffing')]:
        selected = {}
        for index, row in enumerate(result):
            if row.get('pricing_type') != pricing or row.get('service_kind') != kind:
                continue
            carrier = str(row.get('number_hamel') or '').strip()
            if carrier in selected:
                raise ValueError('خدمت تکراری برای یک حامل ثبت شده است')
            selected[carrier] = index
            row[pricing + '_amount'] = Decimal(0)
            row['calculated_amount'] = Decimal(0)
        groups = defaultdict(lambda: defaultdict(lambda: Decimal(0)))
        matched = set()
        for row in goods:
            carrier = str(row.get('number_hamel') or '').strip()
            if carrier not in selected:
                continue
            matched.add(carrier)
            weight = Decimal(str(row.get('weight') or 0))
            rate = row.get(pricing + '_rate')
            if not weight.is_finite() or weight < 0 or rate is None:
                raise ValueError('وزن اظهار یا نرخ تخلیه و بارگیری نامعتبر است')
            rate = Decimal(str(rate))
            if not rate.is_finite() or rate < 0:
                raise ValueError('نرخ تخلیه و بارگیری نامعتبر است')
            hs = str(row.get('hscode') or '').strip().upper()
            groups[(hs or ('missing', row['id']), rate)][selected[carrier]] += weight
        if set(selected) - matched:
            raise ValueError('ردیف کالای مرتبط با حامل خدمت انتخاب‌شده یافت نشد')
        for (_, rate), weights in groups.items():
            total = sum(weights.values(), Decimal(0))
            if total <= 0:
                continue
            price = round_rial((total / 1000).to_integral_value(rounding=ROUND_CEILING) * rate)
            # Cumulative rounded shares conserve the exact group total.
            allocated = Decimal(0)
            cumulative = Decimal(0)
            for index in weights:
                cumulative += weights[index]
                target = round_rial(price * cumulative / total)
                share = target - allocated
                allocated = target
                result[index][pricing + '_amount'] += share
                result[index]['calculated_amount'] += share
    return result


def adjusted_handling(cur, tally_id, rows):
    pref = db.one(cur, PREFERENCE_SQL, {'tid': tally_id})
    if not pref or pref.get('enabled') != 'yes' or pref.get('cargo') not in ('no', 'weight'):
        return rows
    return grouped_handling(rows, db.rows(cur, GOODS_SQL, {'tid': tally_id}))
