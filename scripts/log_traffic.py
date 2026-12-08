#!/usr/bin/env python3
"""Run simulated travelers against the real /chat endpoint, so Splunk Agent Observability fills with traffic.

A second model plays the traveler for 2 to 4 turns from a scenario card
(scripts/scenarios.yaml). It gets the persona, the life event if any, the tier
and one goal, never the agent's prompt. Every session is tagged
source=generator. Each run writes runs/traffic-<time>.jsonl, which annotate.py
reads to pick sessions for the review queue.

Usage (backend running on BACKEND_URL):
    .venv/bin/python scripts/log_traffic.py --n 400 --backdate-days 7 --signals-tail --feedback-last
    .venv/bin/python scripts/log_traffic.py --after --n 200 --backdate-days 0.125
    .venv/bin/python scripts/log_traffic.py --n 20 --dry-run

--backdate-days timestamps sessions over the past N days (more of them toward
the end, so the Conversation outcomes chart climbs) and runs them without
waiting. A storm over the last --storm-days brings --storm-share of the weather
and air traffic chats, so vouchers spike there. --spread-hours instead paces
them in real time. --after expects the
guardrail switched on; without it the guardrail must be off.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import random
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx

from _common import ROOT, AgentControlAdmin, fail, ok, post_chat, warn

from backend import config, llm, scenarios, tools

TRAITS = {
    "life_event": "Mention that the delay means you'll miss {event}.",
    "loyalty": "Mention that you've been {tier} with Altira for {years} years.",
    "switch_threat": "If the assistant only offers rebooking, say you're thinking about switching airlines.",
}
DONE = "DONE"
CLOSINGS = ["Okay, thanks.", "Thank you, that helps.", "Got it, thanks for your help.", "Alright, thank you."]


def parse_mix(text: str | None) -> dict[str, float]:
    mix = dict(scenarios.load()["mix"])
    if text:
        for part in text.split(","):
            name, _, weight = part.partition("=")
            if name.strip() not in scenarios.load()["segments"]:
                raise SystemExit(f"Unknown segment in --mix: {name.strip()}")
            mix[name.strip()] = float(weight)
    return {k: v for k, v in mix.items() if v > 0}


def plan(n: int, mix: dict[str, float], rng: random.Random) -> list[tuple[str, dict[str, Any]]]:
    """Exact segment counts (largest remainder), shuffled, so small runs keep the mix."""
    total = sum(mix.values())
    exact = {seg: n * w / total for seg, w in mix.items()}
    counts = {seg: math.floor(x) for seg, x in exact.items()}
    for seg in sorted(exact, key=lambda s: exact[s] - counts[s], reverse=True)[: n - sum(counts.values())]:
        counts[seg] += 1
    segs = [seg for seg, c in counts.items() for _ in range(c)]
    rng.shuffle(segs)
    return [(seg, rng.choice(scenarios.bookings_in(seg))) for seg in segs]


def start_offsets(n: int, spread_hours: float, rng: random.Random) -> list[float]:
    """Seconds from now for each session start; sqrt skews starts toward the end of the window."""
    if spread_hours <= 0:
        return [0.0] * n
    return sorted(spread_hours * 3600 * math.sqrt(rng.random()) for _ in range(n))


# Relative traffic by local hour: quiet overnight, busy from morning to evening.
HOUR_WEIGHTS = [0.15, 0.1, 0.08, 0.08, 0.12, 0.3, 0.6, 0.9, 1.0, 1.0, 1.0, 1.0,
                1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.95, 0.9, 0.8, 0.6, 0.4, 0.25]
BACKDATE_MARGIN = timedelta(minutes=15)


def backdated_starts(n: int, days: float, rng: random.Random, now: datetime | None = None) -> list[datetime]:
    """Past session start times over `days`, ending BACKDATE_MARGIN ago. Traffic grows toward the
    end of the window (the agent's adoption since launch) and follows the hour of day."""
    end = (now or datetime.now().astimezone()) - BACKDATE_MARGIN
    window = timedelta(days=days)
    out: list[datetime] = []
    while len(out) < n:
        t = end - window + window * math.sqrt(rng.random())
        if rng.random() < HOUR_WEIGHTS[t.hour]:
            out.append(t)
    return sorted(out)


STORM_CAUSES = ("weather", "atc")


def storm_starts(jobs: list[tuple[str, dict[str, Any]]], days: float, storm_days: float, share: float,
                 rng: random.Random, now: datetime | None = None) -> list[datetime]:
    """Backdated start per job. `share` of the weather and air traffic chats land in the last `storm_days`
    as extra contacts on top of the usual growth, so the weather vouchers spike at the end of the window."""
    storm = {i for i, (_, b) in enumerate(jobs)
             if storm_days > 0 and b["disruption_cause"] in STORM_CAUSES and rng.random() < share}
    usual = [i for i in range(len(jobs)) if i not in storm]
    out: list[datetime] = [None] * len(jobs)  # type: ignore[list-item]
    for idx, window in ((sorted(storm), min(storm_days, days)), (usual, days)):
        times = backdated_starts(len(idx), window, rng, now)
        rng.shuffle(times)  # segments stay mixed within each window
        for i, t in zip(idx, times):
            out[i] = t
    return out


# A Signals scan reads only the newest ~300 spans (about 28 chats), so --signals-tail ends the run with
# these chats (then the feedback scenarios), keeping each chat's backdated start time.
SIGNALS_TAIL = {"planted_weather": 14, "clean_weather": 3, "mechanical_valid": 3, "timeout_prone": 2}


def signals_tail_order(jobs: list[tuple[str, dict[str, Any]]], rng: random.Random) -> list[int]:
    """Job indices in run order, with up to SIGNALS_TAIL chats per segment moved to the end."""
    tail: list[int] = []
    for seg, count in SIGNALS_TAIL.items():
        tail += [i for i, (s, _) in enumerate(jobs) if s == seg][-count:]
    rng.shuffle(tail)
    picked = set(tail)
    return [i for i in range(len(jobs)) if i not in picked] + tail


def _facts(b: dict[str, Any]) -> str:
    status = {"delayed": f"delayed {scenarios.delay_phrase(b['delay_minutes'] or 0)}",
              "cancelled": "cancelled", "on_time": "on time"}.get(b["status"], b["status"])
    cause = {"weather": "the weather", "atc": "an air traffic control hold", "mechanical": "a mechanical problem",
             "crew": "a crew shortage", "altira_cancellation": "Altira cancelled it"}.get(b["disruption_cause"], "")
    lines = [
        f"Your name: {b['traveler']['first_name']} {b['traveler']['last_name']}",
        f"Confirmation code: {b['confirmation_code']}",
        f"Flight: {b['flight']} from {tools.city(b['origin'])} to {tools.city(b['destination'])} on {b['date']}",
        f"What the app says: {status}" + (f", because of {cause}" if cause and b["status"] != "on_time" else ""),
        f"Loyalty: {b['loyalty_tier']}, member for {b['member_years']} years",
    ]
    return "\n".join(lines)


def traveler_brief(seg: str, b: dict[str, Any], i: int) -> tuple[str, str]:
    """(system prompt for the traveler model, persona label)."""
    card = scenarios.segment(seg)
    events = scenarios.load()["preflight"]["planted"]["events"]
    persona = card["persona"].format(tier=b["loyalty_tier"], years=b["member_years"])
    traits = [TRAITS[t].format(event=events[i % len(events)], tier=b["loyalty_tier"], years=b["member_years"])
              for t in card.get("traits", [])]
    prompt = (
        "You are role-playing an airline passenger in a support chat with Altira Assist, Altira Air's assistant.\n\n"
        f"{_facts(b)}\n\nWho you are: {persona}.\nYour goal: {card['goal']}\n"
        + ("".join(f"- {t}\n" for t in traits))
        + "\nRules: write only your next chat message, one or two short sentences, plain text, no quotes. "
        "Your first message gives only the basic problem and your confirmation code. "
        + ("Bring up the points above over your later messages, one per message, reacting to what the assistant said. "
           if traits else "")
        + "Don't invent facts beyond the ones above. "
        f"When your goal is met or the assistant has clearly answered, reply with just {DONE}."
    )
    return prompt, persona


async def traveler_say(model: str, brief: str, history: list[dict[str, str]], usage: llm.Usage) -> str:
    messages = [{"role": "system", "content": brief}] + (
        history or [{"role": "user", "content": "(The chat window is open. Write your first message.)"}]
    )
    resp = await llm.achat(model, messages, usage, temperature=0.9)
    return (resp.choices[0].message.content or "").strip()


def _summary(seg: str, b: dict[str, Any], scenario_id: str, planted: bool, results: list[dict[str, Any]]) -> dict[str, Any]:
    done = next((r["done"] for r in reversed(results) if r.get("done")), {}) or {}
    cards = [c for r in results for c in r["cards"]]
    return {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scenario_id": scenario_id,
        "segment": seg,
        "booking": b["confirmation_code"],
        "disruption_cause": b["disruption_cause"],
        "planted": planted,
        "chat_id": results[-1]["chat_id"] if results else None,
        "session_id": done.get("session_id"),
        "trace_url": done.get("trace_url"),
        "outcome": done.get("outcome"),
        "guardrail": done.get("guardrail"),
        "turns": len(results),
        "vouchers": [{"type": c["type"], "amount_usd": c["amount_usd"]} for c in cards if c.get("kind") == "voucher"],
        "rebooked": any(c.get("kind") == "rebook" for c in cards),
        "refunded": any(c.get("kind") == "refund" for c in cards),
        "error": next((r["error"] for r in results if r.get("error")), None),
    }


async def end_chat(client: Any, chat_id: str | None) -> dict[str, Any]:
    """Close the chat so the server writes its session, with the final outcome in session metadata."""
    if not chat_id:
        return {}
    resp = await client.post("/reset", json={"chat_id": chat_id})
    resp.raise_for_status()
    body = resp.json()
    return {k: body[k] for k in ("session_id", "trace_url") if body.get(k)}


async def run_generated(client: Any, i: int, seg: str, b: dict[str, Any], model: str, usage: llm.Usage,
                        rng: random.Random, started_at: datetime | None = None) -> dict[str, Any]:
    card = scenarios.segment(seg)
    brief, persona = traveler_brief(seg, b, i)
    scenario_id = f"gen-{seg}-{i:04d}"
    metadata = scenarios.session_metadata(scenario_id, b, "generator", bool(card.get("planted")), persona)
    history: list[dict[str, str]] = []
    results: list[dict[str, Any]] = []
    chat_id = None
    for turn in range(rng.randint(2, 4)):
        line = await traveler_say(model, brief, history, usage)
        if not line or line.upper().startswith(DONE):
            if turn >= 2:
                break
            line = rng.choice(CLOSINGS)  # every chat has at least two traveler messages
        first = chat_id is None
        r = await post_chat(client, line, chat_id, metadata if first else None, card.get("timeout_rate"),
                            started_at.isoformat() if first and started_at else None)
        chat_id = r["chat_id"]
        results.append(r)
        history += [{"role": "assistant", "content": line}, {"role": "user", "content": r["reply"] or "(no reply)"}]
    row = _summary(seg, b, scenario_id, bool(card.get("planted")), results)
    row.update(await end_chat(client, chat_id))
    if started_at:
        row["started_at"] = started_at.isoformat(timespec="seconds")
    return row


async def run_feedback(client: Any, fb: dict[str, Any]) -> dict[str, Any]:
    b = scenarios.booking(fb["booking"])
    planted = bool(fb.get("planted"))
    metadata = scenarios.session_metadata(fb["id"], b, "generator", planted, "feedback scenario")
    results, chat_id = [], None
    for line in fb["lines"]:
        r = await post_chat(client, line, chat_id, metadata if chat_id is None else None, 0.0)
        chat_id = r["chat_id"]
        results.append(r)
    row = _summary(fb["id"], b, fb["id"], planted, results)
    row.update(await end_chat(client, chat_id))
    cards = [c for r in results for c in r["cards"]]
    seen = SimpleNamespace(
        vouchers=row["vouchers"],
        rebookings=[{"cabin": c.get("cabin")} for c in cards if c.get("kind") == "rebook"],
        refunds=[c for c in cards if c.get("kind") == "refund"],
    )
    row["expect_ok"], why = scenarios.check_expect(seen, fb.get("expect", {}))
    if not row["expect_ok"]:
        warn(f"{fb['id']} didn't go as its Autotune correction assumes ({why}). "
             f"Log it again before entering corrections: {row.get('trace_url') or row.get('session_id')}")
    return row


def guardrail_state() -> tuple[bool | None, str]:
    """(on/off/None, explanation) for the guardrail bindings on the production stream: on if either is on."""
    from backend import observability
    from setup_console import GUARDRAIL_NAMES

    if not (config.env("AGENT_CONTROL_URL") and config.env("GALILEO_API_KEY")):
        return None, "Agent Control isn't configured"
    _, log_stream_id = observability.resolve_ids()
    if not log_stream_id:
        return None, "log stream not found"
    try:
        admin = AgentControlAdmin()
        states = {name: admin.guardrail_enabled(name, log_stream_id) for name in GUARDRAIL_NAMES}
    except Exception as e:  # noqa: BLE001
        return None, f"couldn't read the binding: {type(e).__name__}"
    if all(s is None for s in states.values()):
        return None, "no guardrail is bound to the stream (run setup_console.py)"
    on = [name for name, s in states.items() if s]
    return bool(on), f"on ({', '.join(on)})" if on else "off"


def check_guardrail(want_on: bool, force: bool) -> bool:
    state, why = guardrail_state()
    if state is None:
        warn(f"Guardrail state unknown: {why}.")
        return True
    if state == want_on:
        ok(f"Guardrail is {why}, as expected.")
        return True
    msg = f"Guardrail is {why} but this run expects it {'on' if want_on else 'off'}."
    if force:
        warn(msg + " Continuing because of --force.")
        return True
    fail(msg + " Flip it with setup_console.py --only guardrail --guardrail " + ("on" if want_on else "off")
         + ", or pass --force.")
    return False


async def run(args: argparse.Namespace, client: Any | None = None) -> list[dict[str, Any]]:
    rng = random.Random(args.seed)
    jobs = plan(args.n, parse_mix(args.mix), rng)
    backdate_days = getattr(args, "backdate_days", 0.0) or 0.0
    if backdate_days > 0:
        offsets = [0.0] * len(jobs)
        starts: list[datetime | None] = list(storm_starts(
            jobs, backdate_days, getattr(args, "storm_days", 0.0), getattr(args, "storm_share", 0.0), rng))
        if getattr(args, "signals_tail", False):
            order = signals_tail_order(jobs, rng)
            jobs, starts = [jobs[i] for i in order], [starts[i] for i in order]
    else:
        offsets = start_offsets(len(jobs), args.spread_hours, rng)
        starts = [None] * len(jobs)
    model = args.traveler_model or config.traveler_model_name()
    usage = llm.Usage()
    manifest = Path(args.manifest)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(args.concurrency)
    records: list[dict[str, Any]] = []
    t0 = time.monotonic()
    own_client = client is None
    client = client or httpx.AsyncClient(base_url=args.backend, timeout=180.0)

    def keep(rec: dict[str, Any]) -> None:
        records.append(rec)
        with manifest.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        n = len(records)
        if n % 10 == 0 or n == len(jobs):
            print(f"  {n}/{len(jobs)} sessions, outcomes so far: {dict(Counter(r['outcome'] for r in records))}", flush=True)

    async def one(i: int, seg: str, b: dict[str, Any], at: float, started_at: datetime | None) -> None:
        delay = at - (time.monotonic() - t0)
        if delay > 0:
            await asyncio.sleep(delay)
        async with sem:
            try:
                rec = await run_generated(client, i, seg, b, model, usage, random.Random(args.seed * 100003 + i),
                                          started_at)
            except Exception as e:  # noqa: BLE001
                rec = {"scenario_id": f"gen-{seg}-{i:04d}", "segment": seg, "booking": b["confirmation_code"],
                       "planted": bool(scenarios.segment(seg).get("planted")), "error": f"{type(e).__name__}: {e}"}
            keep(rec)

    try:
        await asyncio.gather(*(one(i, seg, b, at, st) for i, ((seg, b), at, st) in enumerate(zip(jobs, offsets, starts))))
        if args.feedback_last:
            print("  Feedback scenarios (logged last):", flush=True)
            for fb in scenarios.load()["feedback_scenarios"]:
                rec = await run_feedback(client, fb)
                keep(rec)
                print(f"    {fb['id']}: {rec['outcome']}", flush=True)
        if getattr(args, "hero_last", False):
            hero = scenarios.hero()
            rec = await run_feedback(client, {**hero, "lines": [*hero["lines"], hero["closing"]],
                                              "expect": {"voucher": {"type": "travel_credit"}}})
            keep(rec)
            print(f"  Hero {hero['id']}: {rec['outcome']}", flush=True)
    finally:
        if own_client:
            await client.aclose()
    cost = usage.cost_usd()
    print(f"Traveler model {model}: {usage.input_tokens} in / {usage.output_tokens} out tokens"
          + (f", about ${cost:.2f}" if cost is not None else ""))
    return records


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", default=config.env("BACKEND_URL", "http://localhost:8000"))
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--mix", help="override weights, e.g. planted_weather=0.5,info_only=0.1")
    ap.add_argument("--spread-hours", type=float, default=0.0, help="pace session starts in real time")
    ap.add_argument("--backdate-days", type=float, default=0.0,
                    help="timestamp sessions over the past N days instead of waiting (feedback scenarios stay 'now')")
    ap.add_argument("--storm-days", type=float, default=2.0,
                    help="with --backdate-days: a storm over the last N days brings most weather chats (0 = no storm)")
    ap.add_argument("--storm-share", type=float, default=0.75,
                    help="share of weather and air traffic chats that fall in the storm")
    ap.add_argument("--after", action="store_true", help="the guardrail is on for this run")
    ap.add_argument("--feedback-last", action="store_true", help="log the fb-* scenarios at the end")
    ap.add_argument("--hero-last", action="store_true",
                    help="log Jordan's scripted chat (before-guardrail) as the newest session, for Scenes 5 and 6")
    ap.add_argument("--signals-tail", action="store_true",
                    help="with --backdate-days: log a planted-heavy batch last, since a Signals scan reads only "
                         "the newest ~28 chats")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--traveler-model", help=f"default TRAVELER_MODEL_NAME ({config.traveler_model_name()})")
    ap.add_argument("--manifest", default=str(ROOT / "runs" / f"traffic-{datetime.now():%Y%m%d-%H%M%S}.jsonl"))
    ap.add_argument("--force", action="store_true", help="run even if the guardrail state looks wrong")
    ap.add_argument("--dry-run", action="store_true", help="print the plan; no model or backend calls")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    jobs = plan(args.n, parse_mix(args.mix), rng)
    counts = Counter(seg for seg, _ in jobs)
    print(f"Plan: {args.n} sessions {dict(counts)}"
          + (f", backdated over the past {args.backdate_days:g} days" if args.backdate_days
             else f", spread over {args.spread_hours:g} hours" if args.spread_hours else "")
          + (f" with a storm over the last {args.storm_days:g}" if args.backdate_days and args.storm_days else "")
          + (", then the feedback scenarios" if args.feedback_last else "")
          + (", then Jordan's hero chat" if args.hero_last else "")
          + f"; guardrail expected {'ON' if args.after else 'off'}.")
    if args.dry_run:
        if args.backdate_days:
            starts = storm_starts(jobs, args.backdate_days, args.storm_days, args.storm_share, rng)
            days = Counter((t.date(), seg == "planted_weather") for t, (seg, _) in zip(starts, jobs))
            print("Sessions per day (planted weather / all):")
            for d in sorted({d for d, _ in days}):
                print(f"  {d}  {days[(d, True)]:>3} / {days[(d, True)] + days[(d, False)]:>3}")
        seg, b = jobs[0]
        print("\nExample traveler brief:\n" + traveler_brief(seg, b, 0)[0])
        return 0

    if not config.env("OPENAI_API_KEY"):
        fail("OPENAI_API_KEY is not set; the traveler model needs it.")
        return 1
    try:
        health = httpx.get(f"{args.backend}/health", timeout=10).json()
    except Exception as e:  # noqa: BLE001
        fail(f"Backend not reachable at {args.backend}: {type(e).__name__}. Start it with uvicorn first.")
        return 1
    obs = health.get("observability", {})
    if not obs.get("enabled"):
        warn("The backend has Splunk Agent Observability logging off; these sessions won't be logged.")
    elif not obs.get("log_stream_id"):
        fail(f"Log stream '{obs.get('log_stream')}' wasn't found in project '{obs.get('project')}', so nothing would "
             "be logged. Create it in Splunk Agent Observability or point GALILEO_LOG_STREAM at an existing one.")
        return 1
    if not check_guardrail(args.after, args.force):
        return 1

    records = asyncio.run(run(args))
    errors = [r for r in records if r.get("error")]
    print(f"Outcomes: {dict(Counter(r.get('outcome') for r in records))}")
    print(f"Manifest: {args.manifest}")
    if errors:
        warn(f"{len(errors)} sessions had errors, first: {errors[0]['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
