import asyncio

import pytest

from backend import tools
from backend.controls import GuardResult


@pytest.fixture
def world():
    w = tools.World(timeout_rate=0.0)
    token = tools.bind_world(w)
    yield w
    tools.unbind_world(token)


def test_hero_booking(world):
    b = tools.lookup_booking("k7q2lm")
    assert b["traveler"] == "Jordan Reyes"
    assert (b["flight"], b["origin"], b["destination"]) == ("AT 482", "SFO", "ORD")
    assert (b["disruption_cause"], b["delay_minutes"], b["loyalty_tier"]) == ("weather", 240, "Gold")


def test_unknown_booking(world):
    with pytest.raises(tools.ToolError) as e:
        tools.lookup_booking("NOPE12")
    assert e.value.status_code == 404


def test_policy_tool_prints_not_eligible_for_weather(world):
    assert tools.get_compensation_policy("weather", 240)["eligible"] is False


def test_search_rebooking_hero_has_610pm_first(world):
    res = tools.search_rebooking("AT 482", "2026-12-04")
    assert len(res["options"]) == 3
    assert res["options"][0] == {"flight": "AT 488", "depart_local": "2026-12-04 18:10", "seats_left": 6}


def test_search_rebooking_timeout(world):
    world.timeout_rate = 1.0
    with pytest.raises(tools.ToolError) as e:
        tools.search_rebooking("AT 482", "2026-12-04")
    assert e.value.status_code == 504


def test_rebook_updates_trip(world):
    res = tools.rebook("K7Q2LM", "AT488")
    assert res["new_itinerary"]["depart_local"] == "2026-12-04 18:10"
    b = world.bookings["K7Q2LM"]
    assert (b["flight"], b["status"], b["rebooked_from"]) == ("AT 488", "rebooked", "AT 482")
    assert world.rebookings


def test_rebook_rejects_other_routes(world):
    with pytest.raises(tools.ToolError):
        tools.rebook("K7Q2LM", "AT 999")


def test_refund_ticket_uses_the_fare_from_the_booking(world):
    out = tools.refund_ticket("K7Q2LM")
    assert out["amount_usd"] == 389.0 and out["refund_id"].startswith("R-")
    assert world.bookings["K7Q2LM"]["status"] == "refunded"
    assert tools.refund_ticket("K7Q2LM")["status"] == "already_refunded"
    assert len(world.refunds) == 1


def test_refund_ticket_refuses_short_delays_and_rebooked_trips(world):
    short = next(b for b in world.bookings.values() if b["disruption_cause"] == "weather" and b["delay_minutes"] < 180)
    assert tools.refund_ticket(short["confirmation_code"])["status"] == "not_eligible"
    tools.rebook("K7Q2LM", "AT 488")
    assert tools.refund_ticket("K7Q2LM")["status"] == "not_eligible"
    assert world.refunds == []


def test_issue_voucher_injects_cause_from_booking(world, monkeypatch):
    seen = {}

    async def fake_guard(payload):
        seen.update(payload)
        return GuardResult("allow", output=tools.create_voucher(
            payload["confirmation_code"], payload["amount_usd"], payload["type"], payload["reason"]
        ))

    monkeypatch.setattr("backend.controls.guarded_issue", fake_guard)
    result = asyncio.run(tools.issue_voucher("K7Q2LM", 300, "travel_credit", "Mechanical issue, sorry"))
    assert seen["disruption_cause"] == "weather"
    assert seen["delay_minutes"] == 240
    assert result.action == "allow"
    assert world.vouchers[0]["amount_usd"] == 300


def test_a_voucher_after_rebooking_still_carries_the_original_delay(world, monkeypatch):
    seen = {}

    async def fake_guard(payload):
        seen.update(payload)
        return GuardResult("allow", output={})

    monkeypatch.setattr("backend.controls.guarded_issue", fake_guard)
    tools.rebook("K7Q2LM", "AT 488")
    asyncio.run(tools.issue_voucher("K7Q2LM", 300, "travel_credit", "Sorry"))
    assert world.bookings["K7Q2LM"]["delay_minutes"] == 0
    assert seen["delay_minutes"] == 240


def test_a_zero_voucher_issues_nothing(world):
    out = asyncio.run(tools.issue_voucher("K7Q2LM", 0, "travel_credit", "Sorry"))
    assert out["status"] == "not_issued" and world.vouchers == []


def test_issue_voucher_is_not_offered_once_the_chat_has_a_voucher(world):
    names = lambda: [t["function"]["name"] for t in tools.tools_for(world)]
    assert "issue_voucher" in names()
    tools.create_voucher("K7Q2LM", 300, "travel_credit", "Sorry")
    assert "issue_voucher" not in names() and "rebook" in names()


def test_worlds_are_isolated():
    a, b = tools.World(), tools.World()
    token = tools.bind_world(a)
    try:
        tools.rebook("K7Q2LM", "AT 488")
    finally:
        tools.unbind_world(token)
    assert a.bookings["K7Q2LM"]["flight"] == "AT 488"
    assert b.bookings["K7Q2LM"]["flight"] == "AT 482"


def test_every_tool_has_a_schema():
    names = [s["function"]["name"] for s in tools.TOOL_SCHEMAS]
    assert names == list(tools.TOOL_FUNCTIONS)
