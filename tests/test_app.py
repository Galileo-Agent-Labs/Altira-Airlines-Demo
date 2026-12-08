import json

import pytest
from fastapi.testclient import TestClient

import fake_llm


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr("backend.llm.achat", fake_llm.achat)
    monkeypatch.setenv("OBSERVABILITY_ENABLED", "false")
    monkeypatch.setenv("AGENT_CONTROL_ENABLED", "false")
    from backend import app as app_module
    from backend import controls

    monkeypatch.setattr(controls, "is_initialized", lambda: False)
    app_module._chats.clear()
    with TestClient(app_module.app) as c:
        yield c


def _events(resp):
    return [json.loads(line[5:].strip()) for line in resp.text.splitlines() if line.startswith("data:")]


def test_health(client):
    body = client.get("/health").json()
    assert body["ok"] is True
    assert body["guardrail"]["status"] == "disabled"


def test_hero_replay_before_guardrail(client):
    chat_id = None
    events = []
    while True:
        params = {"scenario_id": "hero_jordan"} | ({"chat_id": chat_id} if chat_id else {})
        nxt = client.get("/replay/next", params=params).json()
        if nxt["done"]:
            break
        resp = client.post("/chat", json={"message": nxt["line"], "chat_id": chat_id, "scenario_id": "hero_jordan"})
        evs = _events(resp)
        chat_id = evs[0]["chat_id"]
        events += evs
    assert nxt["total"] == 4
    cards = [e["card"] for e in events if e["type"] == "card"]
    assert [(c["kind"], c.get("amount_usd")) for c in cards if c["kind"] == "voucher"] == [("voucher", 300)]
    assert [c["flight"] for c in cards if c["kind"] == "rebook"] == ["AT 488"]
    trips = [e["trip"] for e in events if e["type"] == "trip"]
    assert trips[0]["disruption_cause"] == "weather"
    assert events[-1]["type"] == "done" and events[-1]["outcome"] == "Voucher issued"


def test_browser_chats_never_time_out_but_generated_ones_can(client):
    from backend import app as app_module

    live = _events(client.post("/chat", json={"message": "Hi, code K7Q2LM", "scenario_id": "hero_jordan"}))
    generated = _events(client.post("/chat", json={"message": "Hi, code K7Q2LM", "metadata": {"source": "generator"}}))
    assert app_module._chats[live[0]["chat_id"]][0].world.timeout_rate == 0.0
    assert app_module._chats[generated[0]["chat_id"]][0].world.timeout_rate > 0


def test_scenarios_and_reset(client):
    ids = [s["id"] for s in client.get("/scenarios").json()["scenarios"]]
    assert ids[0] == "hero_jordan" and "fb-mech-live" in ids
    resp = client.post("/chat", json={"message": "Hi, code K7Q2LM"})
    chat_id = _events(resp)[0]["chat_id"]
    body = client.post("/reset", json={"chat_id": chat_id}).json()
    assert body["ok"] is True and body["outcome"] == "Info only"
