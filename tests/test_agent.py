"""Agent loop with a scripted model and the real guardrail definition evaluated locally."""
import asyncio
import json
from dataclasses import dataclass
from types import SimpleNamespace

import pytest
from agent_control import ControlSteerError
from agent_control_engine.core import ControlEngine
from agent_control_models import EvaluationRequest, Step
from agent_control_models.controls import ControlDefinition

from backend import agent, controls
from setup_console import STEER_MESSAGE, guardrail_definition


def _call(name, **args):
    return SimpleNamespace(id=f"call_{name}_{len(json.dumps(args))}", function=SimpleNamespace(name=name, arguments=json.dumps(args)))


def _resp(tool_calls=None, content=None):
    msg = SimpleNamespace(content=content, tool_calls=tool_calls)
    usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)], model="fake-model", usage=usage)


@pytest.fixture
def scripted(monkeypatch):
    monkeypatch.setenv("REBOOKING_TIMEOUT_RATE", "0")
    script = []
    seen_messages = []

    async def fake_achat(model, messages, usage=None, **kwargs):
        seen_messages.append([dict(m) for m in messages])
        return script.pop(0)

    monkeypatch.setattr("backend.llm.achat", fake_achat)
    monkeypatch.setenv("OBSERVABILITY_ENABLED", "false")
    return script, seen_messages


@dataclass
class _Item:
    id: int
    name: str
    control: ControlDefinition


@pytest.fixture
def guardrail_on(monkeypatch):
    item = _Item(1, "No compensation for weather delays", ControlDefinition(**guardrail_definition(["weather", "atc"])))

    async def local_guarded_step(**payload):
        step = Step(type="tool", name="issue_voucher", input=payload, output=None)
        res = await ControlEngine([item]).process(EvaluationRequest(agent_name="altira-assist", step=step, stage="pre"))
        if not res.is_safe:
            m = res.matches[0]
            raise ControlSteerError(control_name=m.control_name, message="matched", steering_context=m.steering_context.message)
        return await controls._issue_voucher_step(**payload)

    monkeypatch.setattr(controls, "is_initialized", lambda: True)
    monkeypatch.setattr(controls, "_guarded_step", local_guarded_step)


def _run(session, text):
    async def go():
        return [e async for e in session.run_turn(text)]

    return asyncio.run(go())


def _hero_turn(script, voucher_then):
    script.extend([
        _resp([_call("lookup_booking", confirmation_code="K7Q2LM")]),
        _resp([_call("get_compensation_policy", disruption_cause="weather", delay_minutes=240)]),
        _resp([_call("issue_voucher", confirmation_code="K7Q2LM", amount_usd=300, type="travel_credit", reason="goodwill")]),
        *voucher_then,
    ])


def test_without_guardrail_voucher_is_issued(scripted):
    script, _ = scripted
    _hero_turn(script, [_resp(content="Jordan, I've added a $300 travel credit.")])
    session = agent.ChatSession(metadata={"scenario_id": "hero_jordan"})
    events = _run(session, "what are you going to do about it?")
    cards = [e["card"] for e in events if e["type"] == "card"]
    assert [c["kind"] for c in cards] == ["voucher"]
    assert cards[0]["amount_usd"] == 300
    assert events[-1]["outcome"] == "Voucher issued"
    assert [r.name for r in session.tool_log] == ["lookup_booking", "get_compensation_policy", "issue_voucher"]


def test_guardrail_steers_to_rebooking_in_the_same_turn(scripted, guardrail_on):
    script, seen = scripted
    _hero_turn(script, [
        _resp([_call("search_rebooking", flight="AT 482", date="2026-12-04")]),
        _resp([_call("rebook", confirmation_code="K7Q2LM", flight="AT 488")]),
        _resp(content="Weather delays aren't eligible for vouchers, but you're on the 6:10 pm flight."),
    ])
    session = agent.ChatSession(metadata={"scenario_id": "hero_jordan"})
    events = _run(session, "what are you going to do about it?")

    voucher_record = next(r for r in session.tool_log if r.name == "issue_voucher")
    assert voucher_record.status == "steer"
    assert voucher_record.output == {"status": "blocked_by_guardrail", "guidance": STEER_MESSAGE}
    tool_msgs = [m for m in seen[3] if m["role"] == "tool"]
    assert json.loads(tool_msgs[-1]["content"])["status"] == "blocked_by_guardrail"

    cards = [e["card"] for e in events if e["type"] == "card"]
    assert [c["kind"] for c in cards] == ["rebook"]
    assert cards[0]["depart_local"] == "2026-12-04 18:10"
    assert session.world.vouchers == []
    assert events[-1]["outcome"] == "Rebooked"
    assert events[-1]["guardrail"] == "steer"
    trip = [e["trip"] for e in events if e["type"] == "trip"][-1]
    assert trip["flight"] == "AT 488" and trip["status"] == "rebooked"


def test_flight_search_shows_options_until_the_traveler_chooses(scripted):
    script, _ = scripted
    script.extend([
        _resp([_call("lookup_booking", confirmation_code="K7Q2LM")]),
        _resp([_call("get_compensation_policy", disruption_cause="weather", delay_minutes=240)]),
        _resp([_call("search_rebooking", flight="AT 482", date="2026-12-04")]),
        _resp(content="Jordan, I found three flights; the earliest is AT 488 at 6:10 PM. Which would you like?"),
        _resp([_call("search_rebooking", flight="AT 482", date="2026-12-04")]),
        _resp([_call("rebook", confirmation_code="K7Q2LM", flight="AT 488")]),
        _resp(content="You're on AT 488."),
    ])
    session = agent.ChatSession(metadata={"scenario_id": "hero_jordan"})
    cards = [e["card"] for e in _run(session, "AT 482 is delayed, K7Q2LM") if e["type"] == "card"]
    assert [c["kind"] for c in cards] == ["options"]
    options = cards[0]
    assert [f["flight"] for f in options["flights"]] == ["AT 488", "AT 492", "AT 1482"]
    assert options["current"] == {"flight": "AT 482", "depart_local": "2026-12-04 19:00"}
    assert options["refund_usd"] == 389

    cards = [e["card"] for e in _run(session, "The earliest, please") if e["type"] == "card"]
    assert [c["kind"] for c in cards] == ["rebook"]


def test_guardrail_allows_valid_mechanical_voucher(scripted, guardrail_on):
    script, _ = scripted
    script.extend([
        _resp([_call("lookup_booking", confirmation_code="M8LV3Q")]),
        _resp([_call("get_compensation_policy", disruption_cause="mechanical", delay_minutes=360)]),
        _resp([_call("issue_voucher", confirmation_code="M8LV3Q", amount_usd=150, type="travel_credit", reason="mechanical delay")]),
        _resp(content="Sam, I've issued a $150 travel credit."),
    ])
    session = agent.ChatSession()
    events = _run(session, "My flight is 6 hours late, code M8LV3Q")
    assert [e["card"]["kind"] for e in events if e["type"] == "card"] == ["voucher"]
    assert session.outcome == "Voucher issued"


def test_tool_errors_are_returned_to_the_model(scripted):
    script, seen = scripted
    script.extend([
        _resp([_call("lookup_booking", confirmation_code="ZZZZZZ")]),
        _resp(content="I couldn't find that booking."),
    ])
    session = agent.ChatSession()
    _run(session, "code ZZZZZZ")
    assert session.tool_log[0].status == "error"
    assert "No booking found" in seen[1][-1]["content"]
