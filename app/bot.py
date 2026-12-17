"""WhatsApp conversation state machine (ported from qitaa-bot-v2.js).

Change vs the JS bot: the quote comes from the real catalog search instead of a
random price. If nothing matches, the lead is flagged for manual sourcing.
"""
from __future__ import annotations

from typing import Dict
import re

from . import leads
from .search import search

INITIAL, CAR_ASKED, PART_ASKED, CONFIRMED = "INITIAL", "CAR_ASKED", "PART_ASKED", "CONFIRMED"

GREETING = "مرحباً! أخبرني: موديل السيارة + القطعة"
ASK_PART = "أي قطعة تحتاج؟"

_sessions: Dict[str, dict] = {}


def _reset(phone: str) -> str:
    _sessions[phone] = {"state": INITIAL, "data": {}}
    return GREETING


def _quote(part_text: str, car: str) -> dict:
    hits = search(query=part_text, car=car)["results"]
    hits = [p for p in hits if p["available"]] or hits
    if not hits:
        return {"match": None}
    p = hits[0]
    return {"match": p, "price": p["price"], "available": p["available"]}


def handle_message(phone: str, message: str) -> str:
    text = message.strip()
    low = text.lower()
    if "reset" in low or "جديد" in text:
        return _reset(phone)

    s = _sessions.setdefault(phone, {"state": INITIAL, "data": {}})
    state, data = s["state"], s["data"]

    if state == INITIAL:
        if len(text) > 3:
            data["car"] = text
            s["state"] = CAR_ASKED
            return f"تم تسجيل: {text}\n\n{ASK_PART}"
        return GREETING

    if state == CAR_ASKED:
        if len(text) <= 2:
            return ASK_PART
        data["part"] = text
        # Explicit OEM input can go directly from a confirmed lead to the regional CLI.
        tokens = [p.strip() for p in re.split(r"[,،\n]+", text)]
        if all(re.fullmatch(r"(?=[A-Za-z0-9.-]*\d)[A-Za-z0-9][A-Za-z0-9.-]{4,39}", p) for p in tokens):
            data.update(parts=[{"oem": p, "qty": 1} for p in dict.fromkeys(tokens)],
                        region="all", sourcing="regional_review", price=None)
            s["state"] = PART_ASKED
            return 'حفظت أرقام القطع للمراجعة. أرسل "نعم" لتسجيل طلب البحث في أمريكا وبريطانيا والصين.'
        q = _quote(text, data["car"])
        s["state"] = PART_ASKED
        if q["match"]:
            m = q["match"]
            data.update(price=q["price"], oem_number=m["oem_number"], matched=m["name_ar"], sourcing="catalog")
            stock = "متوفر" if q["available"] else "غير متوفر حالياً (نوفره بالطلب)"
            return (f"🔎 أقرب نتيجة: {m['name_ar']} — {m['brand']} {m['model']}\n"
                    f"رقم OEM: {m['oem_number']}\n💰 السعر: {q['price']} ريال ({stock})\n\n"
                    f'✅ أرسل "نعم" للتأكيد')
        data.update(price=None, sourcing="manual")
        return 'ما لقيت القطعة بالكتالوج — نسأل الموردين ونرجع لك بسعر.\n\n✅ أرسل "نعم" لتسجيل الطلب'

    if state == PART_ASKED:
        if "نعم" in text or low in ("ok", "yes"):
            s["state"] = CONFIRMED
            leads.save_lead(phone, data)
            price = f"{data['price']} ريال" if data.get("price") else "بانتظار عرض الموردين"
            return (f"✅ تم التأكيد!\n\nالسيارة: {data['car']}\nالقطعة: {data['part']}\n"
                    f"السعر: {price}\n\nسنتواصل معك قريباً")
        return 'أرسل "نعم" للتأكيد أو "reset" لبدء جديد'

    return 'تم التسجيل بالفعل! أرسل "reset" لطلب جديد'


def session_count() -> int:
    return len(_sessions)
