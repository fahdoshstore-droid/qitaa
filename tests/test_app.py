import json

import pytest
from fastapi.testclient import TestClient

from app import bot, leads
from app.main import app
from app.search import classify, search

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(leads, "LEADS_PATH", str(tmp_path / "leads.jsonl"))
    bot._sessions.clear()


def test_dialect_expansion():
    assert "turbo" in classify("دبة فيلار")


def test_search_dialect_finds_turbo():
    r = search("دبة")["results"]
    assert r and r[0]["name_en"] == "Turbocharger"


def test_filters():
    r = search("صدام", origin="us")["results"]
    assert [p["id"] for p in r] == [10]


def test_car_ranks_but_does_not_hide():
    r = search("صدام", car="Range Rover")["results"]
    assert r[0]["brand"] == "رنج روفر" and len(r) == 2  # porsche bumper still listed


def test_api_search():
    r = client.post("/api/parts/search", json={"query": "بواجي"}).json()
    assert r["results"][0]["oem_number"] == "90919-01298"


def test_webhook_validation():
    assert client.post("/webhook", json={"from": "1"}).status_code == 400


def test_bot_full_flow_with_catalog_quote_and_lead(tmp_path):
    p = "966500000001"
    assert "تم تسجيل" in bot.handle_message(p, "Toyota Land Cruiser 2021")
    q = bot.handle_message(p, "بواجي")
    assert "90919-01298" in q and "280" in q
    done = bot.handle_message(p, "نعم")
    assert "تم التأكيد" in done
    row = json.loads(open(leads.LEADS_PATH, encoding="utf-8").read().splitlines()[0])
    assert row["phone"] == p and row["price"] == 280 and row["sourcing"] == "catalog"


def test_bot_no_match_goes_manual():
    p = "966500000002"
    bot.handle_message(p, "Honda Civic")
    assert "ما لقيت" in bot.handle_message(p, "زجاج خلفي")
    bot.handle_message(p, "نعم")
    row = json.loads(open(leads.LEADS_PATH, encoding="utf-8").read().splitlines()[0])
    assert row["price"] is None and row["sourcing"] == "manual"


def test_bot_reset():
    p = "966500000003"
    bot.handle_message(p, "Toyota Camry")
    assert bot.handle_message(p, "reset") == bot.GREETING
