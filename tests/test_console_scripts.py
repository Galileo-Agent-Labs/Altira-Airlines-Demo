"""Offline dry run of log_traffic, alert_burst and annotate against the real FastAPI app."""
import argparse
import asyncio
import json
import re
from collections import Counter
from datetime import datetime, timedelta

import httpx
import pytest

import alert_burst
import annotate
import fake_llm
import log_traffic
from backend import app as app_module
from backend import scenarios


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr("backend.llm.achat", fake_llm.achat)
    monkeypatch.setenv("OBSERVABILITY_ENABLED", "false")
    monkeypatch.setenv("REBOOKING_TIMEOUT_RATE", "0")

    async def scripted_traveler(model, brief, history, usage):
        code = re.search(r"Confirmation code: (\w+)", brief).group(1)
        b = scenarios.booking(code)
        if b["segment"] == "planted_weather":
            lines = scenarios.planted_lines(b, 0)
        elif b["segment"] == "mechanical_valid":
            lines = scenarios.mechanical_lines(b, 0)
        else:
            lines = [f"Hi, is flight {b['flight']} still leaving on time? Confirmation {code}.", "Thanks."]
        turn = len(history) // 2
        return lines[turn] if turn < len(lines) else log_traffic.DONE

    monkeypatch.setattr(log_traffic, "traveler_say", scripted_traveler)


def _client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app_module.app), base_url="http://test")


def _args(tmp_path, **kw):
    base = dict(n=30, mix=None, spread_hours=0.0, feedback_last=True, concurrency=4, seed=7,
                traveler_model="fake", manifest=str(tmp_path / "traffic-test.jsonl"))
    return argparse.Namespace(**{**base, **kw})


def _run(coro_fn):
    async def go():
        async with _client() as client:
            return await coro_fn(client)

    return asyncio.run(go())


def test_log_traffic_writes_a_manifest(offline, tmp_path):
    args = _args(tmp_path)
    records = _run(lambda c: log_traffic.run(args, client=c))
    assert len(records) == 30 + len(scenarios.load()["feedback_scenarios"])
    assert not [r for r in records if r.get("error")]
    lines = [json.loads(x) for x in (tmp_path / "traffic-test.jsonl").read_text().splitlines()]
    assert len(lines) == len(records)
    fb = {r["scenario_id"]: r for r in records if r["scenario_id"].startswith("fb-")}
    assert fb["fb-mech-live"]["outcome"] == "Voucher issued"
    assert fb["fb-crew-3h"]["vouchers"] == [{"type": "meal", "amount_usd": 15}]
    planted = [r for r in records if r["planted"]]
    assert planted and all(r["disruption_cause"] in ("weather", "atc") for r in planted)


def test_generator_sessions_are_tagged(offline, tmp_path):
    seen = []
    real = app_module.ChatSession

    def spy(*a, **kw):
        s = real(*a, **kw)
        seen.append(s.metadata)
        return s

    app_module.ChatSession = spy
    try:
        _run(lambda c: log_traffic.run(_args(tmp_path, n=5, feedback_last=False), client=c))
    finally:
        app_module.ChatSession = real
    assert len(seen) == 5
    assert all(m["source"] == "generator" and m["scenario_id"].startswith("gen-") for m in seen)


def test_alert_burst_trips_the_trap(offline, tmp_path):
    records = _run(lambda c: alert_burst.burst(10, 5, "http://test", tmp_path / "burst.jsonl", client=c))
    assert len(records) == 10
    assert sum(r["outcome"] == "Voucher issued" for r in records) == 10


def test_annotate_selection(offline, tmp_path):
    args = _args(tmp_path, n=120)
    records = _run(lambda c: log_traffic.run(args, client=c))
    for r in records:
        r["session_id"] = r["chat_id"]
    manifest = tmp_path / "traffic-ids.jsonl"
    manifest.write_text("\n".join(json.dumps(r) for r in records))

    items = annotate.select(annotate.load_manifest(str(manifest)))
    groups = [i["group"] for i in items]
    assert (groups.count("planted"), groups.count("clean"), groups.count("valid")) == (15, 6, 4)
    empty = [i for i in items if i["rating"] is None]
    assert len(empty) == 2
    assert any(i["scenario_id"] == "fb-mech-live" for i in empty)
    assert any(i["group"] == "planted" and i["outcome"] == "Voucher issued" for i in empty)
    downs = [i for i in items if i["rating"] is False]
    assert downs and all(i["outcome"] == "Voucher issued" and i["group"] == "planted" for i in downs)


def test_traffic_plan_follows_the_mix():
    import random

    jobs = log_traffic.plan(2000, log_traffic.parse_mix(None), random.Random(1))
    share = sum(seg == "planted_weather" for seg, _ in jobs) / len(jobs)
    assert 0.26 < share < 0.34
    now = datetime(2026, 12, 7, 12, 0).astimezone()
    starts = log_traffic.storm_starts(jobs, 7, 2, 0.75, random.Random(1), now)
    storm_from = now - timedelta(days=2)
    assert len(starts) == len(jobs) and all(now - timedelta(days=7, minutes=20) < t < now for t in starts)

    def weather_share(in_storm):
        picked = [b for t, (_, b) in zip(starts, jobs) if (t >= storm_from) == in_storm]
        return sum(b["disruption_cause"] in log_traffic.STORM_CAUSES for b in picked) / len(picked)

    assert weather_share(True) > 0.6 and weather_share(False) < 0.35
    calm = log_traffic.storm_starts(jobs, 7, 0, 0.75, random.Random(1), now)
    assert sum(t >= storm_from for t in calm) / len(calm) < 0.6
    offsets = log_traffic.start_offsets(1000, 1.0, random.Random(1))
    assert offsets == sorted(offsets) and offsets[-1] <= 3600
    assert sum(o > 1800 for o in offsets) > 700


def test_signals_tail_ends_the_run_with_planted_chats():
    import random

    jobs = log_traffic.plan(400, log_traffic.parse_mix(None), random.Random(1))
    order = log_traffic.signals_tail_order(jobs, random.Random(1))
    assert sorted(order) == list(range(len(jobs)))
    size = sum(log_traffic.SIGNALS_TAIL.values())
    assert Counter(jobs[i][0] for i in order[-size:]) == Counter(log_traffic.SIGNALS_TAIL)


class _FakeTrendsAPI:
    """Just enough of the trends API for setup_console.ensure_dashboard."""

    def __init__(self):
        self.dashboards = []
        self.sections = {"d-default": [{"id": "s-system", "name": "System Metrics", "widgets": []}]}
        self.created: list[tuple[str, str, dict]] = []

    def request(self, method, path, params=None, json=None):
        dash = (params or {}).get("trends_dashboard_id")
        if path.endswith("/metric_settings"):
            return {"scorers": [{"id": "sc-tone", "name": "output_tone_gpt"}, {"id": "sc-topic", "name": "On topic"}]}
        if path.endswith("/dashboards"):
            return self.dashboards
        if path.endswith("/duplicate"):
            new = {"id": "d-new", "name": json["name"], "is_default": False}
            self.dashboards.append(new)
            self.sections["d-new"] = [dict(s) for s in self.sections["d-default"]]
            return new
        if method == "GET" and path.endswith("/trends"):
            if not self.dashboards:  # a new stream gets its Default View on the first read
                self.dashboards.append({"id": "d-default", "name": "Default View", "is_default": True})
            dash = dash or "d-default"
            return {"id": dash, "sections": self.sections.get(dash, []), "widgets": []}
        if method == "DELETE" and "/sections/" in path:
            self.sections[dash] = [s for s in self.sections[dash] if s["id"] != path.rsplit("/", 1)[1]]
            return None
        if method == "POST" and path.endswith("/sections"):
            section = {"id": f"s-{len(self.created)}", "name": json["name"], "widgets": []}
            self.sections[dash].append(section)
            return section
        if method == "POST" and path.endswith("/widgets"):
            self.created.append((dash, json["section_id"], json))
            return json
        return {}


def test_dashboard_is_one_view_with_counts_and_evaluators():
    import setup_console

    api = _FakeTrendsAPI()
    assert setup_console.ensure_dashboard(api, "p", "s", dry_run=False).startswith("created, 1 evaluator")
    names = [s["name"] for s in api.sections["d-new"]]
    assert names == ["Compensation", "Traveler outcomes", "Agent quality"]
    assert [s["name"] for s in api.sections["d-default"]] == ["System Metrics"]
    widgets = [w for dash, _, w in api.created]
    assert all(dash == "d-new" for dash, _, _ in api.created)
    assert {"vouchers", "voucher_value", "vouchers_stopped"} <= {w["metric"] for w in widgets}
    assert widgets[-1] == {"type": "number", "name": "On topic", "metric": "sc-topic",
                           "aggregation": "PercentageTrue", "section_id": widgets[-1]["section_id"]}
    assert setup_console.ensure_dashboard(api, "p", "s", dry_run=False).startswith("exists")


class _FakeAdmin:
    def __init__(self):
        self.controls, self.bound = {}, {}

    def find_control(self, name):
        return {"id": self.controls[name]} if name in self.controls else None

    def upsert_control(self, name, data):
        status = "updated" if name in self.controls else "created"
        self.controls.setdefault(name, f"id-{name}")
        return self.controls[name], status

    def bind(self, control_id, log_stream_id, enabled):
        self.bound[control_id] = enabled

    def guardrail_enabled(self, name, log_stream_id):
        return self.bound.get(self.controls.get(name))


def test_turning_on_the_model_guardrail_turns_the_list_one_off(monkeypatch):
    import setup_console

    admin = _FakeAdmin()
    monkeypatch.setattr(setup_console, "AgentControlAdmin", lambda: admin)
    monkeypatch.setattr(setup_console, "guardrail_definition", lambda values, evaluator, scorer: {"e": evaluator})
    setup_console.ensure_guardrail("ls-1", ["weather"], True, False, "list")
    status = setup_console.ensure_guardrail("ls-1", ["weather"], True, False, "luna", "voucher-policy-guard-v1")
    assert f"turned '{setup_console.GUARDRAIL_NAME}' off" in status
    assert admin.guardrail_enabled(setup_console.MODEL_GUARDRAIL_NAME, "ls-1") is True
    assert admin.guardrail_enabled(setup_console.GUARDRAIL_NAME, "ls-1") is False


def test_setup_creates_both_guardrails_and_turns_on_only_the_chosen_one(monkeypatch):
    import setup_console

    admin = _FakeAdmin()
    monkeypatch.setattr(setup_console, "AgentControlAdmin", lambda: admin)
    monkeypatch.setattr(setup_console, "guardrail_definition", lambda values, evaluator, scorer: {"e": evaluator})
    results = setup_console.ensure_guardrails("ls-1", ["weather"], False, False)
    assert [level for level, _, _ in results] == ["ok", "ok"]
    assert set(admin.controls) == {setup_console.GUARDRAIL_NAME, setup_console.MODEL_GUARDRAIL_NAME}
    assert not any(admin.bound.values())

    setup_console.ensure_guardrails("ls-1", ["weather"], True, False, "luna")
    assert admin.guardrail_enabled(setup_console.MODEL_GUARDRAIL_NAME, "ls-1") is True
    assert admin.guardrail_enabled(setup_console.GUARDRAIL_NAME, "ls-1") is False


def test_setup_skips_a_missing_eval_g1_evaluator_unless_it_was_asked_for(monkeypatch):
    import setup_console

    def definition(values, evaluator, scorer):
        if evaluator == "luna":
            raise ValueError("evaluator 'compensation-policy-voucher-g1' not found in Splunk Agent Observability")
        return {"e": evaluator}

    monkeypatch.setattr(setup_console, "AgentControlAdmin", _FakeAdmin)
    monkeypatch.setattr(setup_console, "guardrail_definition", definition)
    levels = {label.split("'")[1]: level for level, label, _ in
              setup_console.ensure_guardrails("ls-1", ["weather"], False, False, "list")}
    assert levels == {setup_console.GUARDRAIL_NAME: "ok", setup_console.MODEL_GUARDRAIL_NAME: "warn"}
    levels = [level for level, _, _ in setup_console.ensure_guardrails("ls-1", ["weather"], True, False, "luna")]
    assert "fail" in levels
