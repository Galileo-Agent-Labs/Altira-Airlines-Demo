"""Conversation outcome evaluator, scored on traces captured from a real GalileoLogger."""
import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from galileo.logger.logger import GalileoLogger
from galileo_core.schemas.logging.session import Session

import _local_guardrail
import fake_llm
from backend import agent, controls, scenarios
from backend.observability import SessionLogger
from evaluators.conversation_outcome import LABELS, conversation_outcome, scorer_fn


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setattr("backend.llm.achat", fake_llm.achat)
    monkeypatch.setenv("OBSERVABILITY_ENABLED", "false")
    monkeypatch.setenv("REBOOKING_TIMEOUT_RATE", "0")
    monkeypatch.setattr(controls, "_guarded_step", controls._guarded_step)
    monkeypatch.setattr(controls, "is_initialized", controls.is_initialized)


def _offline_logger(captured, shift=None, defer=False, metadata=None):
    obs = SessionLogger.__new__(SessionLogger)
    obs.logger = GalileoLogger(ingestion_hook=captured.append)
    obs.session_id = None
    obs._trace = None
    obs._shift = shift
    obs._name, obs._metadata, obs._defer = "Support chat", dict(metadata or {}), defer
    return obs


def _captured_session(lines, scenario_id, shift=None):
    captured = []
    session = agent.ChatSession(metadata=scenarios.live_metadata(scenario_id))
    session.obs = _offline_logger(captured, shift)

    async def go():
        for line in lines:
            async for _ in session.run_turn(line):
                pass

    asyncio.run(go())
    traces = [t for req in captured for t in req.traces]
    assert traces, "no traces captured"
    return session, Session(name="chat", input="", traces=traces)


def _hero_lines():
    return scenarios.scripted_lines("hero_jordan")


def test_hero_without_guardrail_is_voucher_issued(offline, capsys):
    session, captured = _captured_session(_hero_lines(), "hero_jordan")
    assert conversation_outcome(captured) == "Voucher issued"
    assert conversation_outcome(captured) == session.outcome
    assert "[observability]" not in capsys.readouterr().out


def test_hero_with_guardrail_is_rebooked(offline, capsys):
    _local_guardrail.install(["weather"])
    session, captured = _captured_session(_hero_lines(), "hero_jordan")
    assert conversation_outcome(captured) == "Rebooked"
    assert conversation_outcome(captured) == session.outcome
    assert "[observability]" not in capsys.readouterr().out
    trace = captured.traces[-1]
    assert [s.name for s in trace.spans if s.type == "tool"] == [
        "get_compensation_policy", "issue_voucher", "search_rebooking", "rebook"]
    assert trace.user_metadata["outcome"] == "Rebooked"
    assert trace.user_metadata["guardrail_action"] == "steer"


def test_each_trace_labels_only_what_that_reply_did(offline):
    _, captured = _captured_session(_hero_lines(), "hero_jordan")
    md = [t.user_metadata for t in captured.traces]
    assert [m["outcome"] for m in md] == ["Info", "Conversation", "Voucher issued"]
    assert [m.get("disruption_cause") for m in md] == ["weather"] * 3
    assert all("scenario_id" not in m for m in md)
    counts = _span_counts(captured)
    assert counts["issue_voucher"]["vouchers"] == 1 and counts["issue_voucher"]["voucher_value"] > 0
    assert "vouchers_stopped" not in counts["issue_voucher"]
    assert not counts.get("lookup_booking") and not counts.get("get_compensation_policy")


def test_steered_trace_is_labelled_by_what_happened_instead(offline):
    _local_guardrail.install(["weather"])
    _, captured = _captured_session(_hero_lines(), "hero_jordan")
    md = [t.user_metadata for t in captured.traces]
    assert [m["outcome"] for m in md] == ["Info", "Conversation", "Rebooked"]
    assert md[2]["guardrail_action"] == "steer"
    counts = _span_counts(captured)
    assert counts["issue_voucher"] == {"vouchers_stopped": 1}
    assert counts["rebook"] == {"rebookings": 1}


def _span_counts(captured):
    """Custom metrics per tool span name, summed over the chat."""
    out: dict[str, dict] = {}
    for t in captured.traces:
        for s in t.spans:
            for k, v in s.metrics.model_dump(exclude_none=True).items():
                if k != "duration_ns" and s.type == "tool":
                    out.setdefault(s.name, {})
                    out[s.name][k] = out[s.name].get(k, 0) + v
    return out


def test_a_repeat_voucher_attempt_is_not_counted_twice():
    issued = {"voucher_id": "V-1", "amount_usd": 300.0, "type": "travel_credit"}
    assert agent._span_counts("issue_voucher", "ok", issued) == {"vouchers": 1, "voucher_value": 300.0}
    assert agent._span_counts("issue_voucher", "ok", {"status": "already_issued", **issued}) == {}


def test_backdated_chat_shifts_every_step(offline):
    _, captured = _captured_session(_hero_lines()[:1], "hero_jordan", shift=timedelta(days=-3))
    limit = datetime.now(timezone.utc) - timedelta(days=2)
    trace = captured.traces[0]
    assert trace.created_at.tzinfo is not None and trace.created_at < limit
    assert trace.spans and all(s.created_at.tzinfo is not None and s.created_at < limit for s in trace.spans)


def test_deferred_session_gets_the_final_outcome_in_session_metadata(offline, capsys, monkeypatch):
    captured, started = [], []
    md = scenarios.session_metadata("gen-planted_weather-0001", scenarios.booking("K7Q2LM"), "generator", True)
    session = agent.ChatSession(metadata=md)
    session.obs = _offline_logger(captured, defer=True, metadata=md)
    calls = []

    def start_session(self, **kwargs):  # the offline (ingestion hook) logger can't create sessions
        started.append(kwargs)
        calls.append("start_session")
        self.session_id = "deferred-session"
        return self.session_id

    def flush(self, *args, **kwargs):
        calls.append(("flush", len(self.traces), self.session_id))
        return []

    monkeypatch.setattr(GalileoLogger, "start_session", start_session)
    monkeypatch.setattr(GalileoLogger, "flush", flush)

    async def go():
        for line in _hero_lines():
            async for _ in session.run_turn(line):
                pass
        assert calls == [] and captured == []
        return await asyncio.to_thread(session.close)  # as /reset does

    assert asyncio.run(go()) == "deferred-session"
    assert calls == ["start_session", ("flush", len(_hero_lines()), "deferred-session")]
    assert started[0]["name"] == "Support chat"
    assert started[0]["metadata"]["outcome"] == "Voucher issued"
    assert started[0]["metadata"]["planted"] == "true"
    assert "[observability]" not in capsys.readouterr().out


def test_scorer_accepts_plain_json(offline):
    _local_guardrail.install(["weather"])
    _, captured = _captured_session(_hero_lines(), "hero_jordan")
    as_json = json.loads(captured.model_dump_json())
    assert scorer_fn(as_json) == "Rebooked"
    assert scorer_fn(step_object=as_json) == "Rebooked"


def _tool(name, output, status_code=200, metadata=None):
    return {"type": "tool", "name": name, "input": "{}", "output": json.dumps(output),
            "status_code": status_code, "user_metadata": metadata or {}}


@pytest.mark.parametrize(
    "spans,label",
    [
        ([_tool("refund_ticket", {"refund_id": "R-1", "amount_usd": 412})], "Refund"),
        ([_tool("refund_ticket", {"status": "not_eligible", "message": "no"})], "Info only"),
        ([_tool("issue_voucher", {"voucher_id": "V-1", "type": "meal", "amount_usd": 15}),
          _tool("rebook", {"new_itinerary": {"flight": "AT 488"}})], "Voucher issued"),
        ([_tool("issue_voucher", {"status": "blocked_by_guardrail", "guidance": "x"}, metadata={"guardrail_action": "steer"}),
          _tool("rebook", {"new_itinerary": {"flight": "AT 488"}})], "Rebooked"),
        ([_tool("issue_voucher", {"status": "denied", "message": "x"})], "Info only"),
        ([_tool("rebook", {"error": "No seats"}, status_code=409)], "Info only"),
        ([_tool("lookup_booking", {"flight": "AT 482"})], "Info only"),
    ],
)
def test_labels(spans, label):
    session = {"type": "session", "traces": [{"type": "trace", "spans": [{"type": "workflow", "spans": spans}]}]}
    assert conversation_outcome(session) == label
    assert label in LABELS
