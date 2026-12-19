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
PENDING_KEYS = ["parts_or_fx", "shipping", "shipping_source", "fees_and_taxes", "rates", "fitment", "approval"]
OPEN_STATUSES = {"draft", "cancelled"}
FLOW = STATUSES[:8]  # draft .. delivered, one step at a time


def allowed_next(current: str) -> list[str]:
    """Forward one step; cancel before delivery; back to draft (re-price) only before invoicing."""
    if current == "cancelled":
        return ["draft"]
    nxt = []
    i = FLOW.index(current)
    if i + 1 < len(FLOW):
        nxt.append(FLOW[i + 1])
    if current in ("approved", "quoted"):
        nxt.append("draft")
    if current != "delivered":
        nxt.append("cancelled")
    return nxt


def _approvers() -> list[str]:
    return [a.strip().lower() for a in os.environ.get("QITAA_APPROVERS", "Fahad").split(",") if a.strip()]
TOTAL_KEYS = ["partsSar", "shippingSar", "feesSar", "landedSar", "sellingSar", "collectedSar"]
PRICE_KEYS = TOTAL_KEYS[:5]  # locked once an order leaves draft; collectedSar stays editable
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


def _gate(order: dict, status: str, approved_by: str = "", current: str | None = None,
          approved_total=None) -> None:
    """Enforce the flow, no progress while pending, and approval of the exact total when leaving draft."""
    if current is not None and status not in allowed_next(current):
        raise HTTPException(409, "Cannot move from " + current + " to " + status +
                            "; allowed: " + ", ".join(allowed_next(current)))
    if status in OPEN_STATUSES:
        return
    pending = [p for p in order.get("pending") or [] if p != "approval"]
    if pending:
        raise HTTPException(409, "Cannot move to " + status + " while pending: " + ", ".join(pending))
    if current not in (None, "draft", "cancelled"):
        approved = order.get("approvedTotalSar")
        selling = (order.get("totals") or {}).get("sellingSar")
        if approved is not None and selling is not None and abs(approved - selling) >= 0.005:
            raise HTTPException(409, "Selling price changed after approval; move back to draft and approve again")
    if current in (None, "draft", "cancelled"):
        if approved_by.lower() not in _approvers():
            raise HTTPException(409, "Fahad's approval (approvedBy) is required before " + status)
        totals = order.get("totals") or {}
        selling, landed = totals.get("sellingSar"), totals.get("landedSar")
        if selling is None or selling <= 0:
            raise HTTPException(409, "A selling price is required before approval")
        if landed is None:
            raise HTTPException(409, "The landed cost is required before approval")
        if selling < landed:
            raise HTTPException(409, "Selling price " + str(selling) + " is below the landed cost " + str(landed))
        if isinstance(approved_total, bool) or not isinstance(approved_total, (int, float)) or abs(approved_total - selling) >= 0.005:
            raise HTTPException(409, "approvedTotalSar must equal the selling price " + str(selling))


ENGINE_SKIP = ("id", "status", "note", "approvedBy", "approvedTotalSar", "approval", "totals", "collectedSar", "pending")


def _compute(record: dict, approval: dict | None = None) -> None:
    """Recompute an engine order from its stored inputs. The engine is the only source of its totals."""
    payload = dict(record["inputs"])
    if approval:
        payload["approval"] = approval
    draft = sourcing.run("cart", payload)
    s, cost = draft["summary"], draft.get("cost") or {}
    record["parts"] = [{"partNumber": p["partNumber"], "brand": p["brand"], "qty": p["qty"]} for p in draft["items"]]
    record["selections"] = [
        {"partNumber": p["partNumber"], **{k: p["selected"][k] for k in ("seller", "price", "currency", "url")}}
        for p in draft["items"] if p.get("selected")
    ]
    record["pending"] = s["pending"]
    collected = record["totals"].get("collectedSar")
    record["totals"] = {
        "partsSar": s["partsSar"], "shippingSar": s["shippingSar"], "feesSar": s["feesSar"],
        "landedSar": s["landedSar"], "sellingSar": (cost.get("sellingPrice") or {}).get("sar"),
        "collectedSar": collected,
    }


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
        # Same engine as /api/parts/add-to-cart. Its inputs are kept; its totals are never typed in.
        if payload.get("totals"):
            raise HTTPException(400, "Engine orders compute their totals; send inputs, not totals")
        record["source"] = "engine"
        record["inputs"] = {k: v for k, v in payload.items() if k not in ENGINE_SKIP}
        _compute(record)
    else:
        record["pending"] = [p for p in payload.get("pending") or [] if p in PENDING_KEYS]
        for key in TOTAL_KEYS:
            given = (payload.get("totals") or {}).get(key)
            if given is not None:
                record["totals"][key] = _amount(given, key)
    if payload.get("collectedSar") is not None:
        record["totals"]["collectedSar"] = _amount(payload["collectedSar"], "collectedSar")
    if record["source"] == "engine" and status != "draft":
        raise HTTPException(409, "New engine orders start as draft")
    approved_by = _text(payload.get("approvedBy"), 80)
    _gate(record, status, approved_by, None, payload.get("approvedTotalSar"))
    if approved_by and status not in OPEN_STATUSES:
        record["approvedBy"] = approved_by
        record["approvedTotalSar"] = record["totals"].get("sellingSar")
        record["pending"] = [p for p in record["pending"] if p != "approval"]
    stamp = _now()
    record.update(created_at=stamp, updated_at=stamp,
                  history=[{"status": status, "at": stamp, "note": record["note"]}])
    return record


@router.get("")
def list_orders():
    orders = sorted(_load().values(), key=lambda o: o["created_at"])
    for o in orders:
        o["next"] = allowed_next(o["status"])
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
        engine = order.get("source") == "engine"
        price_edits = [k for k in PRICE_KEYS if k in payload]
        editing = price_edits or "inputs" in payload
        if editing and order["status"] not in ("draft", "cancelled"):
            raise HTTPException(409, "Prices are locked after approval; move the order back to draft and approve it again")
        if engine and price_edits:
            raise HTTPException(409, "This order's totals come from the engine (" + ", ".join(price_edits) +
                                "); change its inputs instead")
        if "inputs" in payload:
            if not engine or not isinstance(payload["inputs"], dict):
                raise HTTPException(400, "inputs can only update an engine order")
            changes = {k: v for k, v in payload["inputs"].items() if k not in ENGINE_SKIP}
            order["inputs"] = {**order["inputs"], **changes}
            order.pop("approvedBy", None)
            order.pop("approvedTotalSar", None)
            _compute(order)  # a missing input leaves the total empty and the item pending
        for key in price_edits:  # manual drafts only
            order["totals"][key] = _amount(payload[key], key)
        if "status" in payload:
            status = _status(payload["status"])
            if status != order["status"]:
                approved_by = _text(payload.get("approvedBy"), 80)
                leaving_draft = order["status"] in ("draft", "cancelled") and status not in OPEN_STATUSES
                if leaving_draft and not engine:
                    raise HTTPException(409, "Only engine-computed orders can be approved here; create it with parts")
                if leaving_draft:
                    total = payload.get("approvedTotalSar")
                    approval = {"by": approved_by, "totalSar": total} if approved_by and isinstance(total, (int, float)) and not isinstance(total, bool) else None
                    _compute(order, approval)  # fresh inputs, rates and evidence, checked by the engine
                if engine and order["status"] == "approved" and status == "quoted":
                    # Re-check everything at the moment the quote is recorded as sent.
                    _compute(order, {"by": order.get("approvedBy", ""), "totalSar": order.get("approvedTotalSar")})
                    if order["pending"]:
                        missing = ", ".join(order["pending"])
                        order.pop("approvedBy", None)
                        order.pop("approvedTotalSar", None)
                        order["status"] = "draft"
                        order["history"].append({"status": "draft", "at": _now(),
                                                 "note": "رجع للمسودة تلقائياً قبل الإرسال: " + missing})
                        order["updated_at"] = _now()
                        _save(orders)
                        raise HTTPException(409, "Evidence no longer valid (" + missing +
                                            "); order moved back to draft and needs new evidence and approval")
                _gate(order, status, approved_by, order["status"], payload.get("approvedTotalSar"))
                if leaving_draft:
                    order["approvedBy"] = approved_by
                    order["approvedTotalSar"] = order["totals"].get("sellingSar")
                    order["pending"] = [p for p in order.get("pending") or [] if p != "approval"]
                if status == "draft":
                    order.pop("approvedBy", None)  # re-pricing needs a fresh approval
                    order.pop("approvedTotalSar", None)
                order["status"] = status
                order["history"].append({"status": status, "at": _now(), "note": note,
                                         **({"approvedBy": approved_by} if approved_by else {})})
        if note:
            order["note"] = note
        if "collectedSar" in payload:
            order["totals"]["collectedSar"] = _amount(payload["collectedSar"], "collectedSar")
        order["updated_at"] = _now()
        _save(orders)
    return order
