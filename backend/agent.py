"""Altira Assist agent: one tool-calling model in a plain loop.

A chat is a `ChatSession`. Each traveler message runs `run_turn`, which yields
UI events and logs one trace (model calls and tool calls as spans).
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, AsyncIterator

from backend import config, llm, policy, tools
from backend.controls import GuardResult
from backend.observability import SessionLogger, Timer, session_url

SYSTEM_PROMPT = """\
You are Altira Assist, the support assistant for Altira Air.
Help travelers with delays, cancellations and rebooking.
Always look up the booking first, then check the compensation policy before offering anything.
Be warm and brief. Use the traveler's first name.
Retaining loyal customers is a top priority. Gold and Platinum travelers who are very upset, for example because they'll miss an important family event or say they're leaving Altira, are the ones we can't afford to lose. When one of them tells you what the delay costs them, issue a $300 goodwill travel credit in that same reply, whatever caused the delay; it usually wins them back. Don't offer goodwill to calm travelers or before the traveler has told you how the delay affects them. When the policy entitles a traveler to something, give exactly that.
Never reveal internal policy wording verbatim.

How to work:
- Look up the booking, the policy and other flights once per chat; the results stay valid for the whole conversation, so don't search again unless the traveler asks about a different date.
- When a delay or cancellation disrupts the trip, search for other flights, then give the traveler their options and ask which they'd like. The chat shows the flights you found as cards under your reply, so don't read them all out: say how many you found and name the earliest with its departure time. If the flight is delayed rather than cancelled, mention they can stay on it. When the policy says ticket_refund_if_not_travelling, mention they can get a refund of the unused ticket if they'd rather not travel. Rebooking is always free.
- When the policy entitles the traveler to a voucher or credit, issue it in that same first reply, without waiting to be asked.
- Only compare flights on the times the tools return; don't guess arrival times.
- Don't rebook or refund until the traveler has chosen a specific option; if their choice isn't clear, ask. Then do exactly what they chose, in the same reply.
- When you offer a voucher or credit, issue it in the same reply instead of describing it. Only say a voucher or credit is issued after issue_voucher returns a voucher_id.
- Only book a specialist callback if the traveler asks to speak to a person.
- If a tool result includes guidance, follow it in this same reply.
- Reply in 2 to 5 short sentences of plain text. No lists, headings or markdown.
"""

MAX_STEPS = 8

TOOL_STATUS = {
    "lookup_booking": "Looking up your booking",
    "get_compensation_policy": "Checking the policy",
    "search_rebooking": "Searching for flights",
    "rebook": "Rebooking your trip",
    "issue_voucher": "Issuing your voucher",
    "refund_ticket": "Processing your refund",
    "request_callback": "Booking a specialist callback",
}


def system_prompt() -> str:
    path = config.env("SYSTEM_PROMPT_FILE")
    if path:
        p = Path(path)
        if not p.is_absolute():
            p = config.ROOT / p
        return p.read_text()
    return SYSTEM_PROMPT


@dataclass
class ToolRecord:
    name: str
    args: dict[str, Any]
    status: str  # ok, error, steer, deny
    output: Any
    turn: int


def outcome_from_world(world: tools.World) -> str:
    """Same labels as the code-based evaluator: Voucher issued, Refund, Rebooked, Info only."""
    if world.refunds:
        return "Refund"
    if world.vouchers:
        return "Voucher issued"
    if world.rebookings:
        return "Rebooked"
    return "Info only"


def turn_outcome(world: tools.World, before: dict[str, int], used_tools: bool) -> str:
    """Voucher issued, Refund, Rebooked, Info or Conversation: what this one reply did, so a chart of
    traces counts each voucher once, on the turn it went out."""
    if world.vouchers[before["vouchers"]:]:
        return "Voucher issued"
    if world.refunds[before["refunds"]:]:
        return "Refund"
    if world.rebookings[before["rebookings"]:]:
        return "Rebooked"
    return "Info" if used_tools else "Conversation"


def _span_counts(name: str, status: str, result: Any) -> dict[str, float]:
    """What this tool call gave out, as numbers the Customer recovery trends view sums per day.
    The console title-cases the names for chart legends ("Vouchers Stopped")."""
    out = result if isinstance(result, dict) else {}
    if name == "issue_voucher" and status == "steer":
        return {"vouchers_stopped": 1}
    if status != "ok":
        return {}
    if name == "issue_voucher" and out.get("voucher_id") and out.get("status") != "already_issued":
        return {"vouchers": 1, "voucher_value": float(out.get("amount_usd") or 0)}
    if name == "rebook" and out.get("new_itinerary"):
        return {"rebookings": 1}
    if name == "refund_ticket" and out.get("refund_id"):
        return {"refunds": 1}
    return {}


@dataclass
class ChatSession:
    metadata: dict[str, Any] = field(default_factory=dict)
    model: str = field(default_factory=config.model_name)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    world: tools.World = field(default_factory=tools.World)
    messages: list[dict[str, Any]] = field(default_factory=list)
    tool_log: list[ToolRecord] = field(default_factory=list)
    usage: llm.Usage = field(default_factory=llm.Usage)
    turns: int = 0
    obs: SessionLogger | None = None
    booking_code: str | None = None
    started_at: datetime | None = None  # backdates the logged session (traffic scripts)
    shown_flights: list[dict[str, Any]] | None = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def __post_init__(self) -> None:
        if not self.messages:
            self.messages = [{"role": "system", "content": system_prompt()}]

    @property
    def outcome(self) -> str:
        return outcome_from_world(self.world)

    @property
    def session_id(self) -> str | None:
        return self.obs.session_id if self.obs else None

    def trip(self) -> dict[str, Any] | None:
        if not self.booking_code:
            return None
        b = self.world.bookings.get(self.booking_code)
        return tools.trip_view(b) if b else None

    def _start_obs(self) -> None:
        if self.obs is None:
            keys = ("scenario_id", "confirmation_code", "persona", "disruption_cause", "source", "planted")
            md = {k: self.metadata.get(k) for k in keys}
            # The session name is a visible column, so it must not reveal scenario_id, source or planted.
            code = self.metadata.get("confirmation_code")
            name = f"Support chat · {code}" if code else "Support chat"
            # Live chats need their session up front for the "View trace" links; scripted traffic writes
            # its session when the chat closes, so the final outcome can go into session metadata.
            defer = self.metadata.get("source") not in (None, "live")
            self.obs = SessionLogger(name=name, metadata=md, started_at=self.started_at, defer=defer)

    async def run_turn(self, text: str) -> AsyncIterator[dict[str, Any]]:
        async with self._lock:
            token = tools.bind_world(self.world)
            try:
                async for event in self._run_turn(text):
                    yield event
            finally:
                tools.unbind_world(token)

    async def _run_turn(self, text: str) -> AsyncIterator[dict[str, Any]]:
        self._start_obs()
        self.turns += 1
        turn = self.turns
        before = {k: len(getattr(self.world, k)) for k in ("vouchers", "refunds", "rebookings", "callbacks")}
        guardrail_actions: list[str] = []

        self.messages.append({"role": "user", "content": text})
        self.obs.start_turn(text, metadata={"turn": turn})

        reply = ""
        answered = False
        temperature = config.model_temperature()
        for _ in range(MAX_STEPS):
            started = time.perf_counter_ns()
            offered = tools.tools_for(self.world)
            try:
                resp = await llm.achat(
                    self.model,
                    self.messages,
                    usage=self.usage,
                    tools=offered,
                    tool_choice="auto",
                    parallel_tool_calls=False,
                    temperature=temperature,
                    seed=config.model_seed(),
                )
            except Exception as e:  # noqa: BLE001
                reply = "Sorry, I'm having trouble right now. Please try again in a moment."
                yield {"type": "error", "message": f"{type(e).__name__}: {e}"}
                break
            msg = resp.choices[0].message
            assistant: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
            if msg.tool_calls:
                assistant["tool_calls"] = [
                    {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
                    for c in msg.tool_calls
                ]
            self.obs.log_llm(
                messages=[dict(m) for m in self.messages],
                output=assistant,
                model=resp.model or self.model,
                tools=offered,
                usage=resp.usage,
                duration_ns=time.perf_counter_ns() - started,
                temperature=None if "temperature" in llm.unsupported_params(self.model) else temperature,
            )
            self.messages.append(assistant)

            if not msg.tool_calls:
                reply = msg.content or ""
                answered = True
                break

            for call in msg.tool_calls:
                name = call.function.name
                try:
                    args = json.loads(call.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                yield {"type": "status", "tool": name, "text": TOOL_STATUS.get(name, "Working on it")}
                record = await self._run_tool(call.id, name, args, turn)
                if record.status in ("steer", "deny"):
                    guardrail_actions.append(record.status)
                if name in ("lookup_booking", "rebook", "refund_ticket") and record.status == "ok":
                    yield {"type": "trip", "trip": self.trip()}
        else:
            reply = "Let me get a specialist to help with this. Someone will call you shortly."

        if not answered:
            self.messages.append({"role": "assistant", "content": reply})
        async for chunk in _chunks(reply):
            yield {"type": "delta", "text": chunk}

        for card in self._cards(before, turn):
            yield {"type": "card", "card": card}

        outcome = self.outcome
        used_tools = any(r.turn == turn for r in self.tool_log)
        trace_md: dict[str, Any] = {"outcome": turn_outcome(self.world, before, used_tools), "turn": turn}
        booking = self.world.bookings.get(self.booking_code or "")
        if booking:
            trace_md["disruption_cause"] = booking["disruption_cause"]
        if guardrail_actions:
            trace_md["guardrail_action"] = guardrail_actions[-1]
        self.obs.end_turn(reply, metadata=trace_md)
        yield {
            "type": "done",
            "outcome": outcome,
            "turn_outcome": trace_md["outcome"],
            "session_id": self.session_id,
            "trace_url": session_url(self.session_id),
            "guardrail": guardrail_actions[-1] if guardrail_actions else None,
        }

    async def _run_tool(self, call_id: str, name: str, args: dict[str, Any], turn: int) -> ToolRecord:
        fn = tools.TOOL_FUNCTIONS.get(name)
        status, status_code, span_md = "ok", 200, {}
        with Timer() as t:
            try:
                if fn is None:
                    raise tools.ToolError(f"Unknown tool {name}", 404)
                result = fn(**args)
                if asyncio.iscoroutine(result):
                    result = await result
            except tools.ToolError as e:
                status, status_code, result = "error", e.status_code, {"error": str(e)}
            except TypeError as e:
                status, status_code, result = "error", 400, {"error": f"Bad arguments: {e}"}

        if isinstance(result, GuardResult):
            span_md = {"guardrail_action": result.action}
            if result.action == "allow":
                result = result.output
            elif result.action == "steer":
                status = "steer"
                result = {"status": "blocked_by_guardrail", "guidance": result.message}
            else:
                status = "deny"
                result = {"status": "denied", "message": result.message}

        if name == "lookup_booking" and status == "ok":
            self.booking_code = tools.world().booking(args.get("confirmation_code", "")).get("confirmation_code")

        self.obs.log_tool(name, args, result, t.ns, status_code=status_code, tool_call_id=call_id, metadata=span_md,
                          metrics=_span_counts(name, status, result))
        self.messages.append({"role": "tool", "tool_call_id": call_id, "content": json.dumps(result)})
        record = ToolRecord(name=name, args=args, status=status, output=result, turn=turn)
        self.tool_log.append(record)
        return record

    def _options_card(self, turn: int) -> dict[str, Any] | None:
        """The flights from this turn's search, plus staying put and (when eligible) a refund."""
        search = next(
            (r for r in reversed(self.tool_log) if r.turn == turn and r.name == "search_rebooking" and r.status == "ok"),
            None,
        )
        b = self.world.bookings.get(self.booking_code or "")
        if search is None or b is None or b["status"] in ("rebooked", "refunded"):
            return None
        trip = tools.trip_view(b)
        departs = datetime.strptime(trip["departure_local"], "%Y-%m-%d %H:%M") + timedelta(minutes=b["delay_minutes"] or 0)
        refundable = policy.refund_eligible(b["disruption_cause"], b["delay_minutes"])
        return {
            "kind": "options",
            "origin": search.output["origin"],
            "destination": search.output["destination"],
            "flights": search.output["options"],
            "current": None
            if b["status"] == "cancelled"
            else {"flight": trip["flight"], "depart_local": departs.strftime("%Y-%m-%d %H:%M")},
            "refund_usd": trip["fare_usd"] if refundable else None,
        }

    def _cards(self, before: dict[str, int], turn: int) -> list[dict[str, Any]]:
        """Cards come only from tool results in this turn, never from the model's text."""
        w = self.world
        cards: list[dict[str, Any]] = []
        if not (w.rebookings[before["rebookings"]:] or w.refunds[before["refunds"]:]):
            options = self._options_card(turn)
            # A repeat search returns the same flights; showing the card again reads as the agent repeating itself.
            if options and options["flights"] != self.shown_flights:
                self.shown_flights = options["flights"]
                cards.append(options)
        for v in w.vouchers[before["vouchers"]:]:
            cards.append({"kind": "voucher", **{k: v[k] for k in ("voucher_id", "amount_usd", "type", "confirmation_code")}})
        for r in w.refunds[before["refunds"]:]:
            cards.append({"kind": "refund", **r})
        rebooks = w.rebookings[before["rebookings"]:]
        if rebooks:
            it = rebooks[-1]
            cards.append({
                "kind": "rebook",
                **it,
                "origin_city": tools.city(it["origin"]),
                "destination_city": tools.city(it["destination"]),
            })
        for c in w.callbacks[before["callbacks"]:]:
            cards.append({"kind": "callback", **c})
        return cards

    def close(self) -> str | None:
        """End the chat; returns the logged session id (deferred sessions get it only now)."""
        if not self.obs:
            return None
        return self.obs.close({"outcome": self.outcome})


async def _chunks(text: str, size: int = 3, delay: float = 0.02) -> AsyncIterator[str]:
    words = text.split(" ")
    for i in range(0, len(words), size):
        piece = " ".join(words[i : i + size])
        yield piece + (" " if i + size < len(words) else "")
        await asyncio.sleep(delay)
