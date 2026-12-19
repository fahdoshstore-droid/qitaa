import pytest
from fastapi.testclient import TestClient

from app import orders, security
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(orders, "ORDERS_PATH", str(tmp_path / "orders.json"))
    monkeypatch.delenv("QITAA_API_KEY", raising=False)
    monkeypatch.delenv("RATE_LIMIT_PER_MINUTE", raising=False)
    security.reset()
    yield
    security.reset()


def test_key_required_only_when_set(monkeypatch):
    assert client.get("/api/orders").status_code == 200
    monkeypatch.setenv("QITAA_API_KEY", "k-123")
    assert client.get("/api/orders").status_code == 401
    assert client.get("/api/orders", headers={"x-api-key": "bad"}).status_code == 401
    assert client.get("/api/orders", headers={"x-api-key": "k-123"}).status_code == 200
    assert client.get("/api/agents").status_code == 401
    assert client.get("/health").status_code == 200
    assert client.get("/orders").status_code == 200


def test_rate_limit_and_body_limit(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "2")
    codes = [client.post("/webhook", json={"from": "1", "message": "hi"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    security.reset()
    big = client.post("/api/orders", content=b"{" + b" " * 110000 + b"}",
                      headers={"content-type": "application/json"})
    assert big.status_code == 413
