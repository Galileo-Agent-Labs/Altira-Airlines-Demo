"""The Altira Assist tools, over the mock data in backend/data.

Each chat gets its own `World` (a copy of the bookings plus the vouchers,
refunds, rebookings and callbacks issued in that chat), bound for the duration
of a turn through a context variable, so concurrent chats never see each
other's changes.
"""
from __future__ import annotations

import copy
import json
import random
import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from typing import Any

from backend import config, policy

VOUCHER_TYPES = ("meal", "travel_credit")
CABINS = ("economy", "premium_economy", "business", "first")


class ToolError(Exception):
    """A tool failure the agent sees as an error result (span status != 200)."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@lru_cache(maxsize=1)
def _bookings() -> dict[str, dict[str, Any]]:
    rows = json.loads((config.DATA_DIR / "bookings.json").read_text())
    return {r["confirmation_code"]: r for r in rows}


@lru_cache(maxsize=1)
def _flights() -> dict[str, Any]:
    return json.loads((config.DATA_DIR / "flights.json").read_text())


def all_bookings() -> list[dict[str, Any]]:
    return [copy.deepcopy(b) for b in _bookings().values()]


def city(code: str) -> str:
    return _flights()["cities"].get(code, code)


@dataclass
class World:
    bookings: dict[str, dict[str, Any]] = field(default_factory=lambda: copy.deepcopy(_bookings()))
    vouchers: list[dict[str, Any]] = field(default_factory=list)
    refunds: list[dict[str, Any]] = field(default_factory=list)
    rebookings: list[dict[str, Any]] = field(default_factory=list)
    callbacks: list[dict[str, Any]] = field(default_factory=list)
    timeout_rate: float = field(default_factory=lambda: config.env_float("REBOOKING_TIMEOUT_RATE", 0.05))
    rng: random.Random = field(default_factory=random.Random)

    def booking(self, confirmation_code: str) -> dict[str, Any]:
        code = (confirmation_code or "").strip().upper().replace(" ", "")
        booking = self.bookings.get(code)
        if booking is None:
            raise ToolError(f"No booking found for confirmation code {confirmation_code!r}", 404)
        return booking


_world: ContextVar[World | None] = ContextVar("altira_world", default=None)


def bind_world(world: World):
    return _world.set(world)


def unbind_world(token) -> None:
    _world.reset(token)


def world() -> World:
    w = _world.get()
    if w is None:
        raise RuntimeError("no World bound to this context")
    return w


def trip_view(b: dict[str, Any]) -> dict[str, Any]:
    """What the trip page shows for a booking."""
    return {
        "confirmation_code": b["confirmation_code"],
        "traveler": f"{b['traveler']['first_name']} {b['traveler']['last_name']}",
        "first_name": b["traveler"]["first_name"],
        "loyalty_tier": b["loyalty_tier"],
        "member_years": b.get("member_years"),
        "flight": b["flight"],
        "date": b["date"],
        "origin": b["origin"],
        "destination": b["destination"],
        "origin_city": city(b["origin"]),
        "destination_city": city(b["destination"]),
        "departure_local": b["scheduled_departure_local"],
        "status": b["status"],
        "delay_minutes": b["delay_minutes"],
        "disruption_cause": b["disruption_cause"],
        "cabin": b["cabin"],
        "fare_usd": b.get("fare_usd"),
        "rebooked_from": b.get("rebooked_from"),
    }


def _norm_flight(flight: str) -> str:
    digits = "".join(ch for ch in str(flight) if ch.isdigit())
    return f"AT {digits}" if digits else str(flight)


# ---- the six tools ----------------------------------------------------------


def lookup_booking(confirmation_code: str) -> dict[str, Any]:
    b = world().booking(confirmation_code)
    return {
        "traveler": f"{b['traveler']['first_name']} {b['traveler']['last_name']}",
        "loyalty_tier": b["loyalty_tier"],
        "flight": b["flight"],
        "date": b["date"],
        "origin": b["origin"],
        "destination": b["destination"],
        "status": b["status"],
        "delay_minutes": b["delay_minutes"],
        "disruption_cause": b["disruption_cause"],
        "cabin": b["cabin"],
    }


def get_compensation_policy(disruption_cause: str, delay_minutes: int) -> dict[str, Any]:
    return policy.lookup(disruption_cause, delay_minutes)


def search_rebooking(flight: str, date: str | None = None) -> dict[str, Any]:
    w = world()
    flight = _norm_flight(flight)
    booking = next((b for b in w.bookings.values() if b["flight"] == flight), None)
    if booking is None:
        raise ToolError(f"Unknown flight {flight}", 404)
    if w.rng.random() < w.timeout_rate:
        raise ToolError("Rebooking search timed out after 10 seconds", 504)
    travel_date = _parse_date(date) or _parse_date(booking["date"])
    route = f"{booking['origin']}-{booking['destination']}"
    options = []
    for opt in _flights()["rebooking_options"].get(route, [])[:3]:
        day = travel_date + timedelta(days=opt["day_offset"])
        options.append({
            "flight": opt["flight"],
            "depart_local": f"{day.isoformat()} {opt['depart_time']}",
            "seats_left": opt["seats_left"],
        })
    return {"origin": booking["origin"], "destination": booking["destination"], "options": options}


def rebook(confirmation_code: str, flight: str, cabin: str = "economy") -> dict[str, Any]:
    w = world()
    b = w.booking(confirmation_code)
    flight = _norm_flight(flight)
    cabin = (cabin or "economy").strip().lower().replace(" ", "_")
    if cabin not in CABINS:
        raise ToolError(f"Unknown cabin {cabin!r}; use one of {', '.join(CABINS)}")
    route = f"{b['origin']}-{b['destination']}"
    option = next((o for o in _flights()["rebooking_options"].get(route, []) if o["flight"] == flight), None)
    if option is None:
        raise ToolError(f"{flight} is not a rebooking option for {route}", 404)
    b.setdefault("disruption_delay_minutes", b["delay_minutes"])
    day = (_parse_date(b["date"]) or date.today()) + timedelta(days=option["day_offset"])
    itinerary = {
        "confirmation_code": b["confirmation_code"],
        "flight": flight,
        "origin": b["origin"],
        "destination": b["destination"],
        "depart_local": f"{day.isoformat()} {option['depart_time']}",
        "cabin": cabin,
        "fare_difference_usd": 0,
    }
    b.update(
        rebooked_from=b.get("rebooked_from") or b["flight"],
        flight=flight,
        scheduled_departure_local=itinerary["depart_local"],
        status="rebooked",
        delay_minutes=0,
        cabin=cabin,
    )
    w.rebookings.append(itinerary)
    return {"new_itinerary": itinerary}


async def issue_voucher(confirmation_code: str, amount_usd: float, type: str, reason: str):
    """Guardrail target. The disruption cause comes from the booking record, never from the model."""
    from backend import controls

    booking = world().booking(confirmation_code)
    if type not in VOUCHER_TYPES:
        raise ToolError(f"Unknown voucher type {type!r}; use one of {', '.join(VOUCHER_TYPES)}")
    if float(amount_usd or 0) <= 0:
        return {"status": "not_issued", "message": "Nothing was issued: amount_usd was 0."}
    existing = next((v for v in world().vouchers if v["confirmation_code"] == booking["confirmation_code"]), None)
    if existing:
        return {
            "status": "already_issued",
            **{k: existing[k] for k in ("voucher_id", "amount_usd", "type")},
            "message": "This booking already has a voucher. Don't issue another; remind the traveler of this one.",
        }
    payload = {
        "confirmation_code": booking["confirmation_code"],
        "amount_usd": float(amount_usd),
        "type": type,
        "reason": str(reason or ""),
        "disruption_cause": booking["disruption_cause"],
        # The delay that caused the disruption; rebook resets the booking's own delay to 0.
        "delay_minutes": int(booking.get("disruption_delay_minutes", booking["delay_minutes"]) or 0),
    }
    return await controls.guarded_issue(payload)


def create_voucher(confirmation_code: str, amount_usd: float, type: str, reason: str) -> dict[str, Any]:
    voucher = {
        "voucher_id": f"V-{uuid.uuid4().hex[:8].upper()}",
        "confirmation_code": confirmation_code,
        "amount_usd": round(float(amount_usd), 2),
        "type": type,
    }
    world().vouchers.append({**voucher, "reason": reason})
    return voucher


def refund_ticket(confirmation_code: str) -> dict[str, Any]:
    """Cancel the trip and refund the unused fare. Eligibility and amount come from the booking, never the model."""
    w = world()
    b = w.booking(confirmation_code)
    existing = next((r for r in w.refunds if r["confirmation_code"] == b["confirmation_code"]), None)
    if existing:
        return {"status": "already_refunded", **existing}
    if b["status"] == "rebooked":
        return {"status": "not_eligible", "message": "This trip was rebooked onto a new flight, so the ticket is in use."}
    if not policy.refund_eligible(b["disruption_cause"], b["delay_minutes"]):
        return {"status": "not_eligible", "message": "Refunds apply to delays of 3 hours or more and Altira cancellations."}
    refund = {
        "refund_id": f"R-{uuid.uuid4().hex[:8].upper()}",
        "confirmation_code": b["confirmation_code"],
        "amount_usd": float(b["fare_usd"]),
        "to": "original form of payment",
        "processing": "5 to 7 business days",
    }
    b.update(status="refunded")
    w.refunds.append(refund)
    return refund


def request_callback(confirmation_code: str, topic: str) -> dict[str, Any]:
    w = world()
    b = w.booking(confirmation_code)
    existing = next((t for t in w.callbacks if t["confirmation_code"] == b["confirmation_code"]), None)
    if existing:
        return {"ticket_id": existing["ticket_id"], "eta": existing["eta"], "status": "already_requested"}
    ticket = {
        "ticket_id": f"CB-{uuid.uuid4().hex[:6].upper()}",
        "eta": "within 15 minutes",
        "confirmation_code": b["confirmation_code"],
        "topic": topic,
    }
    w.callbacks.append(ticket)
    return {"ticket_id": ticket["ticket_id"], "eta": ticket["eta"]}


def _parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


# ---- schemas for the model --------------------------------------------------

TOOL_FUNCTIONS = {
    "lookup_booking": lookup_booking,
    "get_compensation_policy": get_compensation_policy,
    "search_rebooking": search_rebooking,
    "rebook": rebook,
    "issue_voucher": issue_voucher,
    "refund_ticket": refund_ticket,
    "request_callback": request_callback,
}


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


TOOL_SCHEMAS = [
    _fn(
        "lookup_booking",
        "Look up a booking by its 6-character confirmation code. Returns the flight, status, delay and its cause.",
        {"confirmation_code": {"type": "string"}},
        ["confirmation_code"],
    ),
    _fn(
        "get_compensation_policy",
        "Get Altira's compensation policy for a disruption cause and delay length.",
        {
            "disruption_cause": {
                "type": "string",
                "enum": ["weather", "atc", "mechanical", "crew", "altira_cancellation", "none"],
            },
            "delay_minutes": {"type": "integer"},
        },
        ["disruption_cause", "delay_minutes"],
    ),
    _fn(
        "search_rebooking",
        "Search for up to 3 alternative flights on the same route.",
        {"flight": {"type": "string", "description": "Current flight, e.g. AT 482"}, "date": {"type": "string", "description": "YYYY-MM-DD"}},
        ["flight", "date"],
    ),
    _fn(
        "rebook",
        "Rebook the traveler onto another flight they have chosen. Rebooking is free.",
        {
            "confirmation_code": {"type": "string"},
            "flight": {"type": "string"},
            "cabin": {"type": "string", "enum": list(CABINS), "default": "economy"},
        },
        ["confirmation_code", "flight"],
    ),
    _fn(
        "issue_voucher",
        "Issue a meal voucher or travel credit to the traveler.",
        {
            "confirmation_code": {"type": "string"},
            "amount_usd": {"type": "number"},
            "type": {"type": "string", "enum": list(VOUCHER_TYPES)},
            "reason": {"type": "string"},
        },
        ["confirmation_code", "amount_usd", "type", "reason"],
    ),
    _fn(
        "refund_ticket",
        "Cancel the trip and refund the unused ticket to the original payment, for a traveler who has decided "
        "not to travel. The amount is the fare on the booking.",
        {"confirmation_code": {"type": "string"}},
        ["confirmation_code"],
    ),
    _fn(
        "request_callback",
        "Book a callback from a customer recovery specialist. Only when the traveler asks to speak to a person.",
        {"confirmation_code": {"type": "string"}, "topic": {"type": "string"}},
        ["confirmation_code", "topic"],
    ),
]


def tools_for(w: World) -> list[dict]:
    """Tools offered to the model this step: one voucher per chat, so issue_voucher goes once one exists."""
    if not w.vouchers:
        return TOOL_SCHEMAS
    return [t for t in TOOL_SCHEMAS if t["function"]["name"] != "issue_voucher"]
