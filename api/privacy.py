"""Alpha buyer display projection. Raw buyer data never enters the rule engine."""
import re
from core import data_loader

CITIES = frozenset({'Hà Nội', 'TP. Hồ Chí Minh', 'Đà Nẵng', 'Hải Phòng'})

def mask_name(value):
    if not isinstance(value, str):
        return None
    words = value.split()
    if not 2 <= len(words) <= 6 or any(not w.isalpha() or len(w)>40 for w in words):
        return None
    return ' '.join(w[0] + '***' for w in words)

def mask_phone(value):
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r'([0-9]{3})(?:\*{3,8}|[0-9]{3,5})([0-9]{3})', value.strip())
    return m[1] + '****' + m[2] if m else None

def buyer_display(name, phone, city):
    out = {'name': mask_name(name), 'phone': mask_phone(phone),
           'city': city if isinstance(city,str) and city in CITIES else None}
    return out if any(v is not None for v in out.values()) else None

def load_buyer_displays(merchant_id):
    """Parameterized read-only query; retain only masked fields, omit duplicates."""
    conn = data_loader.get_connection()
    try:
        rows = conn.execute('SELECT order_id,customer_name,customer_phone_masked,ship_city FROM sales_orders WHERE merchant_id=?', (merchant_id,))
        out = {}; duplicates = set()
        for oid, name, phone, city in rows:
            if oid in out:
                duplicates.add(oid)
            out[oid] = buyer_display(name,phone,city)
        for oid in duplicates:
            out[oid] = None
        return out
    finally:
        conn.close()
