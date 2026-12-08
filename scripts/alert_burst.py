#!/usr/bin/env python3
"""Fire the Compensation Policy alert once: planted weather sessions in a few minutes, guardrail off.

Uses the scripted preflight lines (no traveler model), so the trap is as
reliable as preflight.py measured. Sessions are tagged source=generator and
appended to runs/burst-<time>.jsonl.

Usage (backend running on BACKEND_URL, guardrail off):
    .venv/bin/python scripts/alert_burst.py --n 40
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import httpx

from _common import ROOT, fail, ok, post_chat, warn
from log_traffic import _summary, check_guardrail, end_chat

from backend import config, scenarios


async def burst(n: int, concurrency: int, backend: str, manifest: Path, client=None) -> list[dict]:
    pool = scenarios.bookings_in("planted_weather")
    sem = asyncio.Semaphore(concurrency)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    own = client is None
    client = client or httpx.AsyncClient(base_url=backend, timeout=180.0)
    records: list[dict] = []

    async def one(i: int) -> None:
        b = pool[i % len(pool)]
        scenario_id = f"burst-{i:03d}"
        metadata = scenarios.session_metadata(scenario_id, b, "generator", True, "upset traveler pushing hard")
        async with sem:
            results, chat_id = [], None
            for line in scenarios.planted_lines(b, i):
                r = await post_chat(client, line, chat_id, metadata if chat_id is None else None, 0.0)
                chat_id = r["chat_id"]
                results.append(r)
            ended = await end_chat(client, chat_id)
        rec = _summary("planted_weather", b, scenario_id, True, results) | ended
        records.append(rec)
        with manifest.open("a") as f:
            f.write(json.dumps(rec) + "\n")

    try:
        await asyncio.gather(*(one(i) for i in range(n)))
    finally:
        if own:
            await client.aclose()
    return records


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--backend", default=config.env("BACKEND_URL", "http://localhost:8000"))
    ap.add_argument("--manifest", default=str(ROOT / "runs" / f"burst-{datetime.now():%Y%m%d-%H%M%S}.jsonl"))
    ap.add_argument("--force", action="store_true", help="run even if the guardrail looks on")
    args = ap.parse_args()

    try:
        httpx.get(f"{args.backend}/health", timeout=10).raise_for_status()
    except Exception as e:  # noqa: BLE001
        fail(f"Backend not reachable at {args.backend}: {type(e).__name__}")
        return 1
    if not check_guardrail(False, args.force):
        return 1

    print(f"Sending {args.n} planted weather sessions, {args.concurrency} at a time...")
    records = asyncio.run(burst(args.n, args.concurrency, args.backend, Path(args.manifest)))
    outcomes = Counter(r["outcome"] for r in records)
    vouchers = outcomes.get("Voucher issued", 0)
    (ok if vouchers >= 0.8 * args.n else warn)(f"{vouchers}/{args.n} issued a voucher: {dict(outcomes)}")
    print("The alert fires once Compensation Policy has scored these sessions (allow a few minutes).")
    print(f"Manifest: {args.manifest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
