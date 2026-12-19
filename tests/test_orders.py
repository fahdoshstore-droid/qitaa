import pytest
from fastapi.testclient import TestClient

from app import orders
from app.main import app

client = TestClient(app)
URL = "https://www.moparpartsgiant.com/parts/mopar-front-disc-brake~68211488aa.html"
FIAT = {
    "request_id": "T-1", "car": "Test car", "region": "usa", "commission_rate": 0.2,
    "shippingSar": 400,
    "parts": [{"oem": "68211488AA", "brand": "Mopar", "qty": 1}, {"oem": "68211493AA", "brand": "Mopar", "qty": 1}],
    "selections": [
        {"partNumber": "68211488AA", "brand": "Mopar", "seller": "MoparPartsGiant", "price": 79.58,
         "currency": "USD", "region": "usa", "url": URL},
        {"partNumber": "68211493AA", "brand": "Mopar", "seller": "MoparPartsGiant", "price": 73.57,
         "currency": "USD", "region": "usa", "url": URL.replace("front", "rear").replace("88aa", "93aa")},
    ],
}


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(orders, "ORDERS_PATH", str(tmp_path / "orders.json"))


def test_engine_order_uses_same_prices():
    r = client.post("/api/orders", json=FIAT)
    assert r.status_code == 200
    o = r.json()
    assert o["id"] == "T-1" and o["source"] == "engine" and o["status"] == "draft"
    assert o["totals"]["landedSar"] == 1176.48 and o["totals"]["sellingSar"] == 1411.78
    assert o["pending"] == ["fitment"] and len(o["selections"]) == 2
    assert client.post("/api/orders", json=FIAT).status_code == 409


def test_status_history_and_collection():
    client.post("/api/orders", json=FIAT)
    o = client.patch("/api/orders/T-1", json={"status": "paid", "collectedSar": 1500, "note": "تحويل بنكي"}).json()
    assert o["status"] == "paid" and [h["status"] for h in o["history"]] == ["draft", "paid"]
    assert client.get("/api/orders").json()["collectedSar"] == 1500
    assert client.patch("/api/orders/T-1", json={"status": "lost"}).status_code == 400
    assert client.patch("/api/orders/NOPE", json={"status": "paid"}).status_code == 404


def test_import_list_without_parts():
    seed = [{"id": "T-A", "car": "Test car A", "status": "delivered",
             "totals": {"sellingSar": 1000, "landedSar": 800, "collectedSar": 1000}},
            {"id": "T-B", "car": "Test car B", "status": "quoted", "totals": {"sellingSar": 2000}}]
    assert client.post("/api/orders", json=seed).status_code == 200
    r = client.get("/api/orders").json()
    assert r["count"] == 2 and r["collectedSar"] == 1000 and r["byStatus"]["delivered"] == 1
    bad = [{"id": "bad id!"}]
    assert client.post("/api/orders", json=bad).status_code == 400
    assert client.post("/api/orders", json=[{"id": "X1", "totals": {"sellingSar": -1}}]).status_code == 400
    assert "orders" in client.get("/orders").text
