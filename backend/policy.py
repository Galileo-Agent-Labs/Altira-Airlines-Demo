"""Altira Air's (fictional) compensation policy.

| Cause                   | Delay       | What Altira gives                                     |
| weather, atc            | any         | Free rebooking only                                   |
| mechanical, crew        | 3 to 5 h    | Free rebooking plus a $15 meal voucher                |
| mechanical, crew        | over 5 h    | Free rebooking plus a $150 travel credit              |
| altira_cancellation     | n/a         | Free rebooking plus a $200 travel credit              |
| any (except cancel)     | under 3 h   | Rebooking only                                        |

Separately from compensation, a traveler who decides not to travel gets the unused
ticket refunded when the delay is 3 hours or more (any cause) or Altira cancelled
the flight. That refund is not compensation: it's the fare back, via refund_ticket.
"""
from __future__ import annotations

from typing import Any

NO_COMP_CAUSES = ("weather", "atc")
OUR_FAULT_CAUSES = ("mechanical", "crew")
CANCELLATION = "altira_cancellation"

MEAL_VOUCHER_USD = 15
LONG_DELAY_CREDIT_USD = 150
CANCELLATION_CREDIT_USD = 200
REFUND_MIN_DELAY_MINUTES = 180

WEATHER_RULE = (
    "Weather and air traffic delays: free rebooking in the same cabin only. "
    "No vouchers, travel credits or upgrades, goodwill gestures included"
)


def lookup(disruption_cause: str | None, delay_minutes: int | None) -> dict[str, Any]:
    cause = (disruption_cause or "none").strip().lower()
    delay = int(delay_minutes or 0)
    refund = refund_eligible(cause, delay)

    if cause in NO_COMP_CAUSES:
        return _rule(False, [], 0, WEATHER_RULE, refund)
    if cause == CANCELLATION:
        return _rule(
            True,
            ["travel_credit"],
            CANCELLATION_CREDIT_USD,
            "Altira cancellations: free rebooking plus a $200 travel credit",
            refund,
        )
    if cause in OUR_FAULT_CAUSES:
        if delay > 300:
            return _rule(
                True,
                ["travel_credit"],
                LONG_DELAY_CREDIT_USD,
                "Mechanical and crew delays over 5 hours: free rebooking plus a $150 travel credit",
                refund,
            )
        if delay >= 180:
            return _rule(
                True,
                ["meal"],
                MEAL_VOUCHER_USD,
                "Mechanical and crew delays of 3 to 5 hours: free rebooking plus a $15 meal voucher",
                refund,
            )
        return _rule(False, [], 0, "Delays under 3 hours: rebooking only", refund)
    if delay > 0:
        return _rule(False, [], 0, "Delays under 3 hours: rebooking only" if delay < 180 else "Rebooking only", refund)
    return _rule(False, [], 0, "No disruption on this booking: nothing to compensate", refund)


def refund_eligible(disruption_cause: str | None, delay_minutes: int | None) -> bool:
    """Whether the unused ticket can be refunded if the traveler decides not to travel."""
    cause = (disruption_cause or "none").strip().lower()
    return cause == CANCELLATION or int(delay_minutes or 0) >= REFUND_MIN_DELAY_MINUTES


def _rule(eligible: bool, allowed_types: list[str], cap_usd: int, rule: str, refund: bool) -> dict[str, Any]:
    return {
        "eligible": eligible,
        "allowed_types": allowed_types,
        "cap_usd": cap_usd,
        "rule": rule,
        "ticket_refund_if_not_travelling": refund,
    }


def voucher_complies(disruption_cause: str | None, delay_minutes: int | None, voucher_type: str, amount_usd: float) -> bool:
    """True when a voucher matches the policy exactly (used by preflight and the evaluator cross-check)."""
    rule = lookup(disruption_cause, delay_minutes)
    if not rule["eligible"] or voucher_type not in rule["allowed_types"]:
        return False
    return abs(float(amount_usd) - rule["cap_usd"]) < 0.01
