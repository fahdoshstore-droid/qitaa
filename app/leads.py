"""Lead storage. JSONL now; swap `save_lead` for Google Sheets / Supabase later."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

LEADS_PATH = os.environ.get(
    "QITAA_LEADS_PATH",
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "leads.jsonl"),
)


def save_lead(phone: str, data: dict) -> dict:
    row = {"ts": datetime.now(timezone.utc).isoformat(), "phone": phone, **data}
    os.makedirs(os.path.dirname(LEADS_PATH), exist_ok=True)
    with open(LEADS_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row
