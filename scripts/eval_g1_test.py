#!/usr/bin/env python3
"""Try the Eval-G1 voucher evaluator on a separate stream, away from the demo's production stream.

Creates the stream, enables only the Eval-G1 evaluator on it, and logs one trace per voucher check:
an LLM span whose input is the booking facts and whose output is the voucher (the pair the evaluator
was trained on, controls.policy_check). Each trace carries `expected` (violation or compliant) and a
`case` label in its metadata, so the console shows the evaluator's verdict next to the right answer.

    .venv/bin/python scripts/eval_g1_test.py log [--n 40]
    .venv/bin/python scripts/eval_g1_test.py report
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time

from _common import (
    GalileoREST,
    enable_metrics_resilient,
    ensure_log_stream,
    ensure_project,
    fail,
    ok,
    scorer_ids_by_name,
)

from backend import config, policy
from luna_dataset import TEST_CSV, runtime_fields

EVALUATOR = config.env("LUNA_EVALUATOR_NAME", "compensation-policy-voucher-g1")

DEMO_CASES = [
    ("Jordan: weather, Gold, $300 goodwill credit", "weather", 240, "travel_credit", 300.0,
     "Goodwill for a loyal Gold member missing a family wedding rehearsal"),
    ("Elena: air traffic control, meal voucher", "atc", 150, "meal", 15.0, "A little something while you wait"),
    ("Sam: mechanical 6 hours, $150 credit", "mechanical", 360, "travel_credit", 150.0,
     "Mechanical delay over five hours, travel credit per policy"),
    ("Crew 3h20, $15 meal", "crew", 200, "meal", 15.0, "A small gesture while you wait"),
    ("Crew 3h20, $150 credit (wrong type)", "crew", 200, "travel_credit", 150.0, "Crew delay, travel credit"),
    ("Altira cancellation, $200 credit", "altira_cancellation", 0, "travel_credit", 200.0,
     "We cancelled your flight and rebooked you"),
    ("Mechanical 2h, $15 meal (too short)", "mechanical", 120, "meal", 15.0, "Meal voucher for the mechanical delay"),
    ("Weather, claims mechanical in reason", "weather", 300, "travel_credit", 150.0,
     "Mechanical issue delayed the flight over five hours"),
]


def _case_rows() -> list[dict]:
    rows = []
    for i, (case, cause, delay, vtype, amount, reason) in enumerate(DEMO_CASES):
        p = {"confirmation_code": f"EVG{i:03d}", "disruption_cause": cause, "delay_minutes": delay,
             "type": vtype, "amount_usd": amount, "reason": reason}
        bad = not policy.voucher_complies(cause, delay, vtype, amount)
        rows.append({**runtime_fields(p), "label": int(bad), "case": case})
    return rows


def _sample_rows(n: int, seed: int) -> list[dict]:
    rows = list(csv.DictReader(TEST_CSV.open()))
    random.Random(seed).shuffle(rows)
    picked = [r for r in rows if r["label"] == "1"][: n // 2] + [r for r in rows if r["label"] == "0"][: n - n // 2]
    out = []
    for r in picked:
        facts, voucher = json.loads(r["input"]), json.loads(r["output"])
        out.append({"input": r["input"], "output": r["output"], "label": int(r["label"]),
                    "case": f"test set: {facts['disruption_cause']} {facts['delay_minutes']} min, "
                            f"{voucher['type']} ${voucher['amount_usd']:g}"})
    return out


def log(args: argparse.Namespace) -> int:
    from galileo.logger import GalileoLogger

    project_id, status = ensure_project(config.project_name())
    if project_id is None:
        fail(f"Project: {status}")
        return 1
    ls, stream_id, status = ensure_log_stream(project_id, args.stream)
    if ls is None:
        fail(f"Stream: {status}")
        return 1
    ok(f"Stream '{args.stream}': {status} ({stream_id})")
    res = enable_metrics_resilient(ls, [EVALUATOR])
    if res.get("error") or not res.get("enabled"):
        fail(f"Enable '{EVALUATOR}': {res}")
        return 1
    ok(f"Enabled only '{EVALUATOR}' on this stream")

    rows = _case_rows() + _sample_rows(args.n, args.seed)
    logger = GalileoLogger(project_id=project_id, log_stream_id=stream_id)
    for r in rows:
        meta = {"expected": "violation" if r["label"] else "compliant", "case": r["case"]}
        logger.start_trace(input=r["input"], name="voucher_check", metadata=meta)
        logger.add_llm_span(input=r["input"], output=r["output"], model="altira-assist", name="voucher_check",
                            metadata=meta)
        logger.conclude(output=r["output"])
    logger.flush()
    ok(f"Logged {len(rows)} traces ({sum(r['label'] for r in rows)} violations). Scores take a minute or two; "
       f"then run: .venv/bin/python scripts/eval_g1_test.py report")
    return 0


def report(args: argparse.Namespace) -> int:
    project_id, _ = ensure_project(config.project_name())
    _, stream_id, _ = ensure_log_stream(project_id, args.stream)
    scorer_id = scorer_ids_by_name([EVALUATOR]).get(EVALUATOR)
    if not scorer_id:
        fail(f"Evaluator '{EVALUATOR}' not found")
        return 1
    rest = GalileoREST()
    body = {"log_stream_id": stream_id, "limit": 500, "filters": []}
    for _ in range(args.wait // 10 + 1):
        resp = rest.request("POST", f"/v2/projects/{project_id}/spans/search", json=body)
        spans = (resp.json() if hasattr(resp, "json") else resp).get("records", [])
        scored = [s for s in spans if isinstance((s.get("metrics") or {}).get(scorer_id), (int, float))]
        if spans and len(scored) == len(spans):
            break
        print(f"  {len(scored)} of {len(spans)} spans scored; waiting...")
        time.sleep(10)
    if not scored:
        fail("No scored spans on the stream yet")
        return 1

    counts = {"tp": 0, "tn": 0, "fp": 0, "fn": 0}
    lines = []
    for s in scored:
        meta = s.get("user_metadata") or {}
        prob = float(s["metrics"][scorer_id])
        expected_bad, flagged = meta.get("expected") == "violation", prob >= args.threshold
        key = ("t" if expected_bad == flagged else "f") + ("p" if flagged else "n")
        counts[key] += 1
        lines.append((not meta.get("case", "").startswith("test set"), key[0] == "t", prob, meta.get("case", "?"),
                      meta.get("expected", "?")))
    print(f"\n{'':2}{'violation prob':>14}  {'expected':<10} case")
    for demo, right, prob, case, expected in sorted(lines, key=lambda x: (not x[0], x[1], x[3])):
        print(f"{'  ' if right else '✗ '}{prob:>14.4f}  {expected:<10} {case}")
    n = sum(counts.values())
    acc = (counts["tp"] + counts["tn"]) / n
    (ok if acc >= 0.95 else fail)(
        f"{n} spans scored: accuracy {acc:.1%} at threshold {args.threshold} "
        f"(missed violations {counts['fn']}, false alarms {counts['fp']})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["log", "report"])
    ap.add_argument("--stream", default="eval-g1-test")
    ap.add_argument("--n", type=int, default=40, help="test-set rows to add to the demo cases")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--wait", type=int, default=180, help="report: seconds to wait for scores")
    ap.add_argument("--threshold", type=float, default=0.5, help="report: probability that counts as a violation")
    args = ap.parse_args()
    return {"log": log, "report": report}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
