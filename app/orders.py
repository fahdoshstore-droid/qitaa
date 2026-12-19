"""Single order register. Local JSON file (data/ is git-ignored). No customer names or phones here."""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException

from . import sourcing
from .security import require_api_key

router = APIRouter(prefix="/api/orders", dependencies=[Depends(require_api_key)])
ORDERS_PATH = os.environ.get(
    "QITAA_ORDERS_PATH",
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "orders.json"),
)
# Order of the proven workflow: Fahad approves before a quote goes to the customer.
STATUSES = [
    "draft", "approved", "quoted", "invoiced", "paid",
    "purchased", "shipped", "delivered", "cancelled",
]
PENDING_KEYS = ["parts_or_fx", "shipping", "shipping_source", "fees_and_taxes", "fitment", "approval"]
OPEN_STATUSES = {"draft", "cancelled"}
TOTAL_KEYS = ["partsSar", "shippingSar", "feesSar", "landedSar", "sellingSar", "collectedSar"]
_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load() -> dict:
    if not os.path.exists(ORDERS_PATH):
        return {}
    with open(ORDERS_PATH, encoding="utf-8") as f:
        return json.load(f)


def _save(orders: dict) -> None:
    folder = os.path.dirname(ORDERS_PATH)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(orders, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ORDERS_PATH)


def _amount(value, label):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1e8:
        raise HTTPException(400, f"Invalid {label}")
    return round(float(value), 2)


def _status(value):
    if value not in STATUSES:
        raise HTTPException(400, "Invalid status")
    return value


def _text(value, limit=300):
    return str(value or "").strip()[:limit]


def _gate(order: dict, status: str, approved_by: str = "", current: str | None = None) -> None:
    """No status past draft while anything is pending. Leaving draft needs a named approver."""
    if status in OPEN_STATUSES:
        return
    pending = [p for p in order.get("pending") or [] if p != "approval"]
    if pending:
        raise HTTPException(409, "Cannot move to " + status + " while pending: " + ", ".join(pending))
    leaving_draft = current in (None, "draft", "cancelled")
    if leaving_draft and not (approved_by or order.get("approvedBy")):
        raise HTTPException(409, "Fahad's approval (approvedBy) is required before " + status)


def _record(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise HTTPException(400, "Order must be an object")
    order_id = _text(payload.get("id") or payload.get("request_id"), 64)
    if not order_id:
        order_id = "QITAA-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", order_id):
        raise HTTPException(400, "Invalid order id")
    status = _status(payload.get("status", "draft"))
    record = {
        "id": order_id, "car": _text(payload.get("car"), 120), "status": status,
        "note": _text(payload.get("note")), "parts": [], "selections": [], "pending": [],
        "totals": {k: None for k in TOTAL_KEYS}, "source": "manual",
    }
    if payload.get("parts"):
        # Same engine as /api/parts/add-to-cart: one source of truth for prices.
        draft = sourcing.run("cart", {k: v for k, v in payload.items() if k not in ("id", "status", "note")})
        s, cost = draft["summary"], draft.get("cost") or {}
        record["parts"] = [
            {"partNumber": p["partNumber"], "brand": p["brand"], "qty": p["qty"]} for p in draft["items"]
        ]
        record["selections"] = [
            {"partNumber": p["partNumber"], **{k: p["selected"][k] for k in ("seller", "price", "currency", "url")}}
            for p in draft["items"] if p.get("selected")
        ]
        record["pending"] = s["pending"]
        record["totals"].update({
            "partsSar": s["partsSar"], "shippingSar": s["shippingSar"], "feesSar": s["feesSar"],
            "landedSar": s["landedSar"], "sellingSar": (cost.get("sellingPrice") or {}).get("sar"),
        })
        record["source"] = "engine"
    else:
        record["pending"] = [p for p in payload.get("pending") or [] if p in PENDING_KEYS]
    for key in TOTAL_KEYS:
        given = (payload.get("totals") or {}).get(key)
        if given is not None:
            record["totals"][key] = _amount(given, key)
    if payload.get("collectedSar") is not None:
        record["totals"]["collectedSar"] = _amount(payload["collectedSar"], "collectedSar")
    approved_by = _text(payload.get("approvedBy"), 80)
    _gate(record, status, approved_by)
    if approved_by and status not in OPEN_STATUSES:
        record["approvedBy"] = approved_by
        record["pending"] = [p for p in record["pending"] if p != "approval"]
    stamp = _now()
    record.update(created_at=stamp, updated_at=stamp,
                  history=[{"status": status, "at": stamp, "note": record["note"]}])
    return record


@router.get("")
def list_orders():
    orders = sorted(_load().values(), key=lambda o: o["created_at"])
    collected = sum(o["totals"].get("collectedSar") or 0 for o in orders)
    by_status = {s: sum(o["status"] == s for o in orders) for s in STATUSES}
    return {"count": len(orders), "collectedSar": round(collected, 2), "byStatus": by_status,
            "statuses": STATUSES, "orders": orders}


@router.get("/{order_id}")
def get_order(order_id: str):
    order = _load().get(order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    return order


@router.post("")
def create_orders(payload: dict | list = Body(...)):
    items = payload if isinstance(payload, list) else [payload]
    if not 1 <= len(items) <= 100:
        raise HTTPException(400, "1-100 orders")
    records = [_record(p) for p in items]
    with _lock:
        orders = _load()
        ids = [r["id"] for r in records]
        if len(set(ids)) != len(ids) or any(i in orders for i in ids):
            raise HTTPException(409, "Order id already exists")
        for r in records:
            orders[r["id"]] = r
        _save(orders)
    return records if isinstance(payload, list) else records[0]


@router.patch("/{order_id}")
def update_order(order_id: str, payload: dict):
    with _lock:
        orders = _load()
        order = orders.get(order_id)
        if not order:
            raise HTTPException(404, "Order not found")
        note = _text(payload.get("note"))
        if "status" in payload:
            status = _status(payload["status"])
            if status != order["status"]:
                approved_by = _text(payload.get("approvedBy"), 80)
                _gate(order, status, approved_by, order["status"])
                if approved_by and status not in OPEN_STATUSES:
                    order["approvedBy"] = approved_by
                    order["pending"] = [p for p in order.get("pending") or [] if p != "approval"]
                order["status"] = status
                order["history"].append({"status": status, "at": _now(), "note": note,
                                         **({"approvedBy": approved_by} if approved_by else {})})
        if note:
            order["note"] = note
        for key in TOTAL_KEYS:
            if key in payload:
                order["totals"][key] = _amount(payload[key], key)
        order["updated_at"] = _now()
        _save(orders)
    return order
