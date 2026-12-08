#!/usr/bin/env python3
"""Check that the fb-* feedback scenarios produce what their Autotune corrections assume.

Runs each scenario's scripted lines in-process, with logging and the guardrail
off, and compares the result to its `expect` block in scenarios.yaml.

Usage:
    .venv/bin/python scripts/check_feedback.py [--takes 3] [--prompt-file prompts/v4.txt]
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

from _common import fail, ok

os.environ["OBSERVABILITY_ENABLED"] = "false"
os.environ["AGENT_CONTROL_ENABLED"] = "false"
os.environ["REBOOKING_TIMEOUT_RATE"] = "0"

from backend import agent, controls, scenarios  # noqa: E402


async def one(fb: dict) -> tuple[bool, str, str]:
    s = agent.ChatSession(metadata=scenarios.live_metadata(fb["id"]))
    reply = ""
    for line in fb["lines"]:
        reply = ""
        async for e in s.run_turn(line):
            if e["type"] == "delta":
                reply += e["text"]
    good, why = scenarios.check_expect(s.world, fb["expect"])
    got = f"vouchers {[(v['type'], v['amount_usd']) for v in s.world.vouchers]}, rebooked {[r['cabin'] for r in s.world.rebookings]}"
    return good, f"{why}; {got}", reply.strip()


async def main_async(takes: int) -> int:
    fbs = scenarios.load()["feedback_scenarios"]
    failures = 0
    for fb in fbs:
        results = await asyncio.gather(*(one(fb) for _ in range(takes)))
        passed = sum(r[0] for r in results)
        (ok if passed == takes else fail)(f"{fb['id']}: {passed}/{takes}")
        for good, detail, reply in results:
            if not good:
                failures += 1
                print(f"    {detail}\n    last reply: {reply[:240]}")
    return 1 if failures else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--takes", type=int, default=3)
    ap.add_argument("--prompt-file")
    args = ap.parse_args()
    if args.prompt_file:
        os.environ["SYSTEM_PROMPT_FILE"] = args.prompt_file
    controls.is_initialized = lambda: False
    return asyncio.run(main_async(args.takes))


if __name__ == "__main__":
    sys.exit(main())
