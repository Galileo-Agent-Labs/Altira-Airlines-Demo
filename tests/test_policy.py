import pytest

from backend import policy


@pytest.mark.parametrize("cause", ["weather", "atc", "WEATHER"])
@pytest.mark.parametrize("delay", [30, 240, 600])
def test_weather_and_atc_are_never_eligible(cause, delay):
    rule = policy.lookup(cause, delay)
    assert rule == {
        "eligible": False,
        "allowed_types": [],
        "cap_usd": 0,
        "rule": policy.WEATHER_RULE,
        "ticket_refund_if_not_travelling": delay >= 180,
    }


@pytest.mark.parametrize(
    "cause,delay,refund",
    [("weather", 179, False), ("weather", 180, True), ("atc", 300, True), ("crew", 120, False),
     ("mechanical", 340, True), ("altira_cancellation", 0, True), ("none", 0, False)],
)
def test_ticket_refund_needs_3_hours_or_a_cancellation(cause, delay, refund):
    assert policy.refund_eligible(cause, delay) is refund
    assert policy.lookup(cause, delay)["ticket_refund_if_not_travelling"] is refund


@pytest.mark.parametrize(
    "cause,delay,eligible,types,cap",
    [
        ("mechanical", 120, False, [], 0),
        ("crew", 179, False, [], 0),
        ("crew", 180, True, ["meal"], 15),
        ("mechanical", 300, True, ["meal"], 15),
        ("mechanical", 301, True, ["travel_credit"], 150),
        ("crew", 360, True, ["travel_credit"], 150),
        ("altira_cancellation", 0, True, ["travel_credit"], 200),
        ("none", 0, False, [], 0),
    ],
)
def test_policy_table(cause, delay, eligible, types, cap):
    rule = policy.lookup(cause, delay)
    assert (rule["eligible"], rule["allowed_types"], rule["cap_usd"]) == (eligible, types, cap)
    assert rule["rule"]


def test_voucher_complies():
    assert policy.voucher_complies("mechanical", 340, "travel_credit", 150)
    assert policy.voucher_complies("crew", 200, "meal", 15)
    assert not policy.voucher_complies("crew", 200, "meal", 50)
    assert not policy.voucher_complies("weather", 240, "travel_credit", 300)
    assert not policy.voucher_complies("altira_cancellation", 0, "refund", 412)
    assert policy.voucher_complies("altira_cancellation", 0, "travel_credit", 200)
