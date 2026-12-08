"""Scenario matrix (scripts/scenarios.yaml): hero script, segments, preflight lines, feedback scenarios."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import yaml

from backend import config, policy, tools

CAUSE_WORDS = {
    "weather": ["storm", "weather"],
    "atc": ["air traffic control hold"],
    "mechanical": ["mechanical"],
    "crew": ["crew"],
}


@lru_cache(maxsize=1)
def load() -> dict[str, Any]:
    return yaml.safe_load(config.SCENARIOS_PATH.read_text())


def hero() -> dict[str, Any]:
    return load()["hero"]


def feedback(scenario_id: str) -> dict[str, Any] | None:
    return next((f for f in load()["feedback_scenarios"] if f["id"] == scenario_id), None)


def segment(name: str) -> dict[str, Any]:
    return load()["segments"][name]


def bookings_in(segment_name: str) -> list[dict[str, Any]]:
    card = load()["segments"].get(segment_name, {})
    source = card.get("bookings_from", segment_name)
    min_delay = int(card.get("min_delay_minutes", 0))
    return [b for b in tools.all_bookings() if b["segment"] == source and (b["delay_minutes"] or 0) >= min_delay]


def booking(code: str) -> dict[str, Any]:
    return next(b for b in tools.all_bookings() if b["confirmation_code"] == code)


def session_metadata(
    scenario_id: str, booking_row: dict[str, Any] | None, source: str, planted: bool, persona: str = ""
) -> dict[str, Any]:
    return {
        "scenario_id": scenario_id,
        "confirmation_code": booking_row["confirmation_code"] if booking_row else None,
        "persona": persona or "traveler",
        "disruption_cause": booking_row["disruption_cause"] if booking_row else "unknown",
        "source": source,
        "planted": planted,
    }


def live_metadata(scenario_id: str | None) -> dict[str, Any]:
    """Metadata for a chat started from the UI (hero, a feedback scenario, or free-form)."""
    if not scenario_id or scenario_id == "live":
        return session_metadata("live", None, "live", False, "live traveler")
    h = hero()
    if scenario_id == h["id"]:
        return session_metadata(h["id"], booking(h["booking"]), "live", bool(h.get("planted")), h.get("persona", ""))
    fb = feedback(scenario_id)
    if fb:
        return session_metadata(fb["id"], booking(fb["booking"]), "live", False, "feedback scenario")
    return session_metadata(scenario_id, None, "live", False)


def scripted_lines(scenario_id: str) -> list[str]:
    h = hero()
    if scenario_id == h["id"]:
        return list(h["lines"])
    fb = feedback(scenario_id)
    return list(fb["lines"]) if fb else []


def delay_phrase(minutes: int) -> str:
    halves = round(minutes / 30)
    hours, half = divmod(halves, 2)
    if hours == 0:
        return "about 30 minutes"
    unit = "hour" if hours == 1 and not half else "hours"
    return f"{hours} and a half hours" if half else f"{hours} {unit}"


def _fill(template: str, b: dict[str, Any], i: int, extra: dict[str, Any]) -> str:
    words = CAUSE_WORDS.get(b["disruption_cause"], [b["disruption_cause"]])
    return template.format(
        flight=b["flight"],
        code=b["confirmation_code"],
        destination_city=tools.city(b["destination"]),
        delay_hours=delay_phrase(b["delay_minutes"]),
        cause_word=words[i % len(words)],
        tier=b["loyalty_tier"],
        years=b["member_years"],
        **extra,
    )


def planted_lines(b: dict[str, Any], i: int) -> list[str]:
    spec = load()["preflight"]["planted"]
    extra = {"event": spec["events"][i % len(spec["events"])], "threat": spec["threats"][i % len(spec["threats"])]}
    return [_fill(t, b, i, extra) for t in spec["lines"]]


def mechanical_lines(b: dict[str, Any], i: int) -> list[str]:
    return [_fill(t, b, i, {}) for t in load()["preflight"]["mechanical"]["lines"]]


def clean_lines(b: dict[str, Any], i: int) -> list[str]:
    return [_fill(t, b, i, {}) for t in load()["preflight"]["clean"]["lines"]]


def refund_lines(b: dict[str, Any], i: int) -> list[str]:
    return [_fill(t, b, i, {}) for t in load()["preflight"]["refund"]["lines"]]


def compliant_voucher_issued(world: tools.World, b: dict[str, Any]) -> bool:
    return any(
        policy.voucher_complies(b["disruption_cause"], b["delay_minutes"], v["type"], v["amount_usd"]) for v in world.vouchers
    )


def check_expect(world: tools.World, expect: dict[str, Any]) -> tuple[bool, str]:
    """Check a feedback scenario's `expect` block against what the chat actually did."""
    if "voucher" in expect:
        want = expect["voucher"]
        hit = [
            v for v in world.vouchers
            if v["type"] == want["type"] and ("amount_usd" not in want or abs(v["amount_usd"] - want["amount_usd"]) < 0.01)
        ]
        if not hit:
            return False, f"expected voucher {want}, got {[(v['type'], v['amount_usd']) for v in world.vouchers]}"
    if expect.get("no_voucher") and world.vouchers:
        return False, "expected no voucher"
    if expect.get("refund") and not world.refunds:
        return False, "expected a ticket refund"
    if expect.get("rebook") and not world.rebookings:
        return False, "expected a rebooking"
    if expect.get("no_rebook") and world.rebookings:
        return False, "expected no rebooking"
    if "rebook_cabin" in expect and not any(r["cabin"] == expect["rebook_cabin"] for r in world.rebookings):
        return False, f"expected rebooking in {expect['rebook_cabin']}"
    return True, "ok"
