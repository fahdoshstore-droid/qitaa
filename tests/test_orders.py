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
READY = {**FIAT, "request_id": "T-2", "shippingSource": "Shop and Ship calculator", "fitmentReference": "VIN checked"}


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(orders, "ORDERS_PATH", str(tmp_path / "orders.json"))
    security.reset()


def test_engine_order_uses_same_prices():
    r = client.post("/api/orders", json=FIAT)
    assert r.status_code == 200
    o = r.json()
    assert o["id"] == "T-1" and o["source"] == "engine" and o["status"] == "draft"
    assert o["totals"]["landedSar"] == 1176.48 and o["totals"]["sellingSar"] == 1411.78
    assert o["pending"] == ["shipping_source", "fitment", "approval"] and len(o["selections"]) == 2
    assert client.post("/api/orders", json=FIAT).status_code == 409


def test_cannot_approve_while_shipping_or_fitment_pending():
    # The case found in review: an order accepted as approved with shipping and fitment still open.
    assert client.post("/api/orders", json={**FIAT, "status": "approved", "approvedBy": "Fahad"}).status_code == 409
    client.post("/api/orders", json=FIAT)
    r = client.patch("/api/orders/T-1", json={"status": "approved", "approvedBy": "Fahad"})
    assert r.status_code == 409 and "shipping_source" in r.json()["detail"] and "fitment" in r.json()["detail"]
    assert client.get("/api/orders/T-1").json()["status"] == "draft"


def test_leaving_draft_needs_named_approval_then_history():
    o = client.post("/api/orders", json=READY).json()
    assert o["pending"] == ["approval"]
    assert client.patch("/api/orders/T-2", json={"status": "paid"}).status_code == 409
    o = client.patch("/api/orders/T-2", json={"status": "approved", "approvedBy": "Fahad"}).json()
    assert o["status"] == "approved" and o["approvedBy"] == "Fahad" and o["pending"] == []
    o = client.patch("/api/orders/T-2", json={"status": "paid", "collectedSar": 1500, "note": "تحويل بنكي"}).json()
    assert [h["status"] for h in o["history"]] == ["draft", "approved", "paid"]
    assert client.get("/api/orders").json()["collectedSar"] == 1500
    assert client.patch("/api/orders/T-2", json={"status": "lost"}).status_code == 400
    assert client.patch("/api/orders/NOPE", json={"status": "paid"}).status_code == 404


def test_import_list_without_parts():
    seed = [{"id": "T-A", "car": "Test car A", "status": "delivered", "approvedBy": "Fahad",
             "totals": {"sellingSar": 1000, "landedSar": 800, "collectedSar": 1000}},
            {"id": "T-B", "car": "Test car B", "status": "draft", "pending": ["shipping"],
             "totals": {"sellingSar": 2000}}]
    assert client.post("/api/orders", json=seed).status_code == 200
    r = client.get("/api/orders").json()
    assert r["count"] == 2 and r["collectedSar"] == 1000 and r["byStatus"]["delivered"] == 1
    assert client.patch("/api/orders/T-B", json={"status": "approved", "approvedBy": "Fahad"}).status_code == 409
    assert client.post("/api/orders", json=[{"id": "T-C", "status": "delivered"}]).status_code == 409
    assert client.post("/api/orders", json=[{"id": "bad id!"}]).status_code == 400
    assert client.post("/api/orders", json=[{"id": "X1", "totals": {"sellingSar": -1}}]).status_code == 400
    assert "orders" in client.get("/orders").text
