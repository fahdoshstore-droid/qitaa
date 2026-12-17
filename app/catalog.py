"""Parts catalog + Saudi-dialect dictionary.

Merged from qitaa-search/main.py (demo data). Replace PARTS with Supabase later.
"""
from __future__ import annotations

# ============ Dialect Dictionary (عامية -> مسمى فني) ============
DIALECT_MAP = {
    "صدام": ["bumper"], "دعامية": ["bumper"],
    "هواية": ["vent"], "هوّاية": ["vent"],
    "دبة": ["turbo", "turbocharger"], "تيربو": ["turbo"],
    "طرمبة": ["pump"], "مضخة": ["pump"],
    "بواجي": ["spark plug"], "شمعات": ["spark plug"],
    "مساعدات": ["suspension", "strut"], "مساعد": ["suspension"],
    "كمبروسر": ["compressor"], "كومبريسر": ["compressor"],
    "مرايا": ["mirror"], "مراية": ["mirror"],
    "فلتر": ["filter"],
    "مكينة": ["engine"], "قير": ["transmission", "gearbox"],
    "دينمو": ["alternator"], "سلف": ["starter"],
    "ردتر": ["radiator"], "رديتر": ["radiator"],
    "بريك": ["brake"], "فرامل": ["brake"], "هوبات": ["brake disc", "rotor"],
    "كفرات": ["tire"], "إطارات": ["tire"],
    "بطارية": ["battery"],
    "شنطة": ["trunk", "tailgate"], "كبوت": ["hood", "bonnet"],
    "رفرف": ["fender", "wing"], "سيخ": ["axle", "driveshaft"],
    "علبة دركسون": ["steering rack"], "دركسون": ["steering"],
    "طقم جوانات": ["gasket set"], "جوان": ["gasket"],
    "سير": ["belt"], "تباع": ["tensioner"],
    "بلف": ["valve"], "حساس": ["sensor"],
    "ليت": ["light", "lamp"], "سطبات": ["tail light"],
    # from the old WhatsApp bot's price table
    "نور": ["light", "lamp"], "مكيف": ["compressor", "a/c"],
    "زيت": ["oil"], "زيوت": ["oil"],
}

# English/Latin brand -> Arabic brand used in the catalog
BRAND_ALIASES = {
    "range rover": "رنج روفر", "land rover": "لاند روفر", "toyota": "تويوتا",
    "lexus": "لكزس", "mercedes": "مرسيدس", "porsche": "بورش", "bmw": "بي إم دبليو",
}

# ============ Parts Database (demo) ============
PARTS = [
    {"id": 1, "name_ar": "صدام أمامي", "name_en": "Front Bumper", "brand": "رنج روفر", "model": "Vogue L405 2020-2022", "oem_number": "LR098765", "condition": "new", "origin": "uk", "price": 4500, "available": True},
    {"id": 2, "name_ar": "فلتر زيت", "name_en": "Oil Filter", "brand": "لاند روفر", "model": "Defender 2021+", "oem_number": "LR011279", "condition": "oem", "origin": "uk", "price": 95, "available": True},
    {"id": 3, "name_ar": "كمبروسر مكيف", "name_en": "A/C Compressor", "brand": "رنج روفر", "model": "Sport 2018-2021", "oem_number": "LR112583", "condition": "new", "origin": "gcc", "price": 3200, "available": True},
    {"id": 4, "name_ar": "هوّاية طبلون", "name_en": "Dash Air Vent", "brand": "لاند روفر", "model": "Discovery 2019+", "oem_number": "LR087341", "condition": "used", "origin": "uk", "price": 450, "available": False},
    {"id": 5, "name_ar": "دبة تيربو", "name_en": "Turbocharger", "brand": "رنج روفر", "model": "Velar P400 3.0", "oem_number": "LR125990", "condition": "oem", "origin": "us", "price": 8900, "available": True},
    {"id": 6, "name_ar": "مساعد هوائي أمامي", "name_en": "Front Air Suspension Strut", "brand": "رنج روفر", "model": "Vogue L405", "oem_number": "LR034261", "condition": "new", "origin": "uk", "price": 5600, "available": True},
    {"id": 7, "name_ar": "شمعات بواجي (طقم)", "name_en": "Spark Plugs Set", "brand": "تويوتا", "model": "Land Cruiser 2020+", "oem_number": "90919-01298", "condition": "oem", "origin": "gcc", "price": 280, "available": True},
    {"id": 8, "name_ar": "مراية جانبية يمين", "name_en": "Right Side Mirror", "brand": "لكزس", "model": "LX600 2022+", "oem_number": "87910-60S10", "condition": "new", "origin": "gcc", "price": 2100, "available": True},
    {"id": 9, "name_ar": "طرمبة بنزين", "name_en": "Fuel Pump", "brand": "مرسيدس", "model": "G63 2019+", "oem_number": "A0004707994", "condition": "oem", "origin": "us", "price": 1850, "available": False},
    {"id": 10, "name_ar": "صدام خلفي", "name_en": "Rear Bumper", "brand": "بورش", "model": "Cayenne 2021+", "oem_number": "9Y0807521", "condition": "used", "origin": "us", "price": 3800, "available": True},
    {"id": 11, "name_ar": "دينمو", "name_en": "Alternator", "brand": "رنج روفر", "model": "Sport 2019+", "oem_number": "LR043778", "condition": "oem", "origin": "uk", "price": 2400, "available": True},
    {"id": 12, "name_ar": "ردتر ماء", "name_en": "Radiator", "brand": "بي إم دبليو", "model": "X7 2020+", "oem_number": "17118472267", "condition": "new", "origin": "us", "price": 1650, "available": True},
    {"id": 13, "name_ar": "هوبات أمامية (طقم)", "name_en": "Front Brake Discs", "brand": "بورش", "model": "Cayenne Turbo", "oem_number": "9Y0615301", "condition": "new", "origin": "uk", "price": 3100, "available": True},
    {"id": 14, "name_ar": "سطبات خلفية LED", "name_en": "LED Tail Lights", "brand": "رنج روفر", "model": "Vogue 2018-2021", "oem_number": "LR099887", "condition": "used", "origin": "gcc", "price": 1900, "available": True},
]
