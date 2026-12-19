import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import orders, security
from app.main import app

client = TestClient(app)
URL = "https://www.moparpartsgiant.com/parts/mopar-front-disc-brake~68211488aa.html"
FIAT = {
    "request_id": "T-1", "car": "Test car", "region": "usa", "commission_rate": 0.2,
    "shippingSar": 400,
    "parts": [{"oem": "68211488AA", "brand": "Mopar", "qty": 1}, {"oem": "68211493AA", "brand": "Mopar", "qty": 1}],
    "selections": [
        {"partNumber": "68211488AA", "brand": "Mopar", "seller": "MoparPartsGiant", "price": 79.58,
         "currency": "USD", "region": "usa", "url": URL, "isNew": True, "inStock": True},
        {"partNumber": "68211493AA", "brand": "Mopar", "seller": "MoparPartsGiant", "price": 73.57,
         "currency": "USD", "region": "usa", "url": URL.replace("front", "rear").replace("88aa", "93aa"),
         "isNew": True, "inStock": True},
    ],
}
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")
READY = {**FIAT, "request_id": "T-2", "fitment": {"vin": "1HGCM82633A004352"},
         "shippingEvidence": {"url": "https://www.shopandship.com/ar/ratecalculator", "checkedOn": TODAY}}
APPROVE = {"status": "approved", "approvedBy": "Fahad", "approvedTotalSar": 1411.78}


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(orders, "ORDERS_PATH", str(tmp_path / "orders.json"))
    security.reset()


def test_engine_order_uses_same_prices():
    r = client.post("/api/orders", json=FIAT)
    assert r.status_code == 200
    o = r.json()
    assert o["id"] == "T-1" and o["source"] == "engine" and o["status"] == "draft"
    # No shipping evidence: the shipping figure counts as unknown, so no total is shown.
    assert o["totals"]["landedSar"] is None and o["totals"]["sellingSar"] is None
    assert o["pending"] == ["shipping_source", "fees_and_taxes", "fitment", "approval"] and len(o["selections"]) == 2
    assert client.post("/api/orders", json=FIAT).status_code == 409
    r = client.post("/api/orders", json=READY).json()
    assert r["totals"]["landedSar"] == 1176.48 and r["totals"]["sellingSar"] == 1411.78


def test_cannot_approve_while_shipping_or_fitment_pending():
    # The case found in review: an order accepted as approved with shipping and fitment still open.
    assert client.post("/api/orders", json={**FIAT, "status": "approved", "approvedBy": "Fahad"}).status_code == 409
    client.post("/api/orders", json=FIAT)
    r = client.patch("/api/orders/T-1", json={"status": "approved", "approvedBy": "Fahad"})
    assert r.status_code == 409 and "shipping_source" in r.json()["detail"] and "fitment" in r.json()["detail"]
    assert client.get("/api/orders/T-1").json()["status"] == "draft"


def test_leaving_draft_needs_approval_of_the_same_total():
    o = client.post("/api/orders", json=READY).json()
    assert o["pending"] == ["approval"]
    assert client.patch("/api/orders/T-2", json={"status": "approved"}).status_code == 409
    assert client.patch("/api/orders/T-2", json={**APPROVE, "approvedTotalSar": 1300}).status_code == 409
    assert client.patch("/api/orders/T-2", json={**APPROVE, "approvedBy": "Someone"}).status_code == 409
    o = client.patch("/api/orders/T-2", json=APPROVE).json()
    assert o["status"] == "approved" and o["approvedBy"] == "Fahad" and o["pending"] == []


def test_status_moves_one_step_at_a_time():
    client.post("/api/orders", json=READY)
    client.patch("/api/orders/T-2", json=APPROVE)
    r = client.patch("/api/orders/T-2", json={"status": "paid"})
    assert r.status_code == 409 and "allowed: quoted" in r.json()["detail"]
    for status in ["quoted", "invoiced"]:
        assert client.patch("/api/orders/T-2", json={"status": status}).status_code == 200
    o = client.patch("/api/orders/T-2", json={"status": "paid", "collectedSar": 1500, "note": "تحويل بنكي"}).json()
    assert [h["status"] for h in o["history"]] == ["draft", "approved", "quoted", "invoiced", "paid"]
    assert client.get("/api/orders").json()["collectedSar"] == 1500
    assert client.get("/api/orders").json()["orders"][0]["next"] == ["purchased", "cancelled"]
    assert client.patch("/api/orders/T-2", json={"status": "draft"}).status_code == 409
    assert client.patch("/api/orders/T-2", json={"status": "lost"}).status_code == 400
    assert client.patch("/api/orders/NOPE", json={"status": "paid"}).status_code == 404


def test_prices_are_locked_after_approval():
    client.post("/api/orders", json=READY)
    client.patch("/api/orders/T-2", json=APPROVE)
    # The case found in review: price edited after approval, then sent to the customer.
    r = client.patch("/api/orders/T-2", json={"sellingSar": 999})
    assert r.status_code == 409 and "locked" in r.json()["detail"]
    assert client.patch("/api/orders/T-2", json={"status": "quoted", "sellingSar": 999}).status_code == 409
    o = client.get("/api/orders/T-2").json()
    assert o["totals"]["sellingSar"] == 1411.78 and o["status"] == "approved" and o["approvedTotalSar"] == 1411.78
    for status in ["quoted", "invoiced", "paid"]:
        assert client.patch("/api/orders/T-2", json={"status": status}).status_code == 200
    assert client.patch("/api/orders/T-2", json={"collectedSar": 1400}).status_code == 200


def test_reprice_only_through_draft_inputs_and_new_approval():
    client.post("/api/orders", json=READY)
    client.patch("/api/orders/T-2", json=APPROVE)
    assert client.patch("/api/orders/T-2", json={"inputs": {"shippingSar": 450}}).status_code == 409  # locked
    client.patch("/api/orders/T-2", json={"status": "draft"})
    o = client.patch("/api/orders/T-2", json={"inputs": {"shippingSar": 450}}).json()
    new_total = o["totals"]["sellingSar"]
    assert new_total > 1411.78 and o["pending"] == ["approval"]
    assert client.patch("/api/orders/T-2", json=APPROVE).status_code == 409  # old total
    o = client.patch("/api/orders/T-2", json={**APPROVE, "approvedTotalSar": new_total}).json()
    assert o["status"] == "approved" and o["approvedTotalSar"] == new_total


def test_engine_totals_cannot_be_typed_in():
    client.post("/api/orders", json=READY)
    r = client.patch("/api/orders/T-2", json={"sellingSar": 1000})
    assert r.status_code == 409 and "come from the engine" in r.json()["detail"]
    assert client.post("/api/orders", json={**READY, "request_id": "T-3", "totals": {"sellingSar": 5}}).status_code == 400
    assert client.get("/api/orders/T-2").json()["totals"]["sellingSar"] == 1411.78


def test_removed_shipping_empties_the_total_and_blocks_approval():
    # The case found in review: shipping removed from a computed draft, old total approved and sent.
    client.post("/api/orders", json=READY)
    o = client.patch("/api/orders/T-2", json={"inputs": {"shippingSar": None}}).json()
    assert o["totals"]["sellingSar"] is None and o["totals"]["landedSar"] is None and "shipping" in o["pending"]
    r = client.patch("/api/orders/T-2", json=APPROVE)
    assert r.status_code == 409 and client.get("/api/orders/T-2").json()["status"] == "draft"
    # Evidence is re-checked at approval time too: a stale shipping check date blocks it.
    client.patch("/api/orders/T-2", json={"inputs": {"shippingSar": 400,
                 "shippingEvidence": {"url": "https://www.shopandship.com/ar/ratecalculator", "checkedOn": "2020-01-01"}}})
    r = client.patch("/api/orders/T-2", json=APPROVE)
    assert r.status_code == 409 and "shipping_source" in r.json()["detail"]


def test_only_engine_orders_can_be_approved_here():
    # Manual totals (here a selling price below landed cost) can never be approved from the register.
    client.post("/api/orders", json={"id": "T-M", "car": "Test car M", "status": "draft"})
    client.patch("/api/orders/T-M", json={"sellingSar": 300, "landedSar": 400})
    r = client.patch("/api/orders/T-M", json={"status": "approved", "approvedBy": "Fahad", "approvedTotalSar": 300})
    assert r.status_code == 409 and "engine-computed" in r.json()["detail"]
    # Historical imports still need a selling price at or above landed cost.
    assert client.post("/api/orders", json=[{"id": "T-N", "status": "delivered", "approvedBy": "Fahad",
                                             "approvedTotalSar": 100, "totals": {"sellingSar": 100}}]).status_code == 409
    assert client.post("/api/orders", json=[{"id": "T-O", "status": "delivered", "approvedBy": "Fahad",
                                             "approvedTotalSar": 90,
                                             "totals": {"sellingSar": 90, "landedSar": 100}}]).status_code == 409


def test_evidence_expiring_after_approval_blocks_sending():
    # The case found in review: approved with valid shipping evidence, evidence expired before sending.
    client.post("/api/orders", json=READY)
    client.patch("/api/orders/T-2", json=APPROVE)
    data = json.load(open(orders.ORDERS_PATH, encoding="utf-8"))
    data["T-2"]["inputs"]["shippingEvidence"]["checkedOn"] = "2020-01-01"  # same as 30+ days passing
    json.dump(data, open(orders.ORDERS_PATH, "w", encoding="utf-8"))
    r = client.patch("/api/orders/T-2", json={"status": "quoted"})
    assert r.status_code == 409 and "shipping_source" in r.json()["detail"]
    o = client.get("/api/orders/T-2").json()
    assert o["status"] == "draft" and "approvedBy" not in o and o["totals"]["sellingSar"] is None
    assert o["history"][-1]["status"] == "draft"


def test_back_to_draft_needs_fresh_approval():
    client.post("/api/orders", json=READY)
    client.patch("/api/orders/T-2", json=APPROVE)
    o = client.patch("/api/orders/T-2", json={"status": "draft", "note": "إعادة تسعير"}).json()
    assert "approvedBy" not in o
    assert client.patch("/api/orders/T-2", json={"status": "approved"}).status_code == 409
    assert client.patch("/api/orders/T-2", json=APPROVE).status_code == 200


def test_import_list_without_parts():
    seed = [{"id": "T-A", "car": "Test car A", "status": "delivered", "approvedBy": "Fahad",
             "approvedTotalSar": 1000,
             "totals": {"sellingSar": 1000, "landedSar": 800, "collectedSar": 1000}},
            {"id": "T-B", "car": "Test car B", "status": "draft", "pending": ["shipping"],
             "totals": {"sellingSar": 2000}}]
    assert client.post("/api/orders", json=seed).status_code == 200
    r = client.get("/api/orders").json()
    assert r["count"] == 2 and r["collectedSar"] == 1000 and r["byStatus"]["delivered"] == 1
    assert client.patch("/api/orders/T-B", json={"status": "approved", "approvedBy": "Fahad"}).status_code == 409
    assert client.post("/api/orders", json=[{"id": "T-C", "status": "delivered"}]).status_code == 409
    assert client.post("/api/orders", json={**READY, "request_id": "T-9", "status": "quoted"}).status_code == 409
    assert client.post("/api/orders", json=[{"id": "bad id!"}]).status_code == 400
    assert client.post("/api/orders", json=[{"id": "X1", "totals": {"sellingSar": -1}}]).status_code == 400
    assert "orders" in client.get("/orders").text
