#!/usr/bin/env python3
"""Create or update the 9 screenshot guardrails from guardrails.yaml and attach them to the "production"
Agent Stream of the "Altira Air" project, each switched on or off as listed. Idempotent; nothing needs to call
them.

    .venv/bin/python altira-guardrails/setup_guardrails.py [--project "Altira Air"] [--stream production]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from _common import AgentControlAdmin, ensure_log_stream, ensure_project, fail, ok, scorer_ref  # noqa: E402

DEFINITIONS = HERE / "guardrails.yaml"
PROJECT = "Altira Air"


def load() -> list[dict[str, Any]]:
    return yaml.safe_load(DEFINITIONS.read_text())


def condition(node: dict[str, Any]) -> dict[str, Any]:
    """guardrails.yaml condition -> the control's condition tree (and / or / not, or a selector leaf)."""
    if "and" in node:
        return {"and": [condition(n) for n in node["and"]]}
    if "or" in node:
        return {"or": [condition(n) for n in node["or"]]}
    if "not" in node:
        return {"not": condition(node["not"])}
    ev = node["evaluator"]
    cfg = dict(ev.get("config") or {})
    if ev.get("scorer"):
        ref = scorer_ref(ev["scorer"])
        if ref is None:
            raise ValueError(f"evaluator '{ev['scorer']}' not found in Splunk Agent Observability")
        cfg.update(scorer_id=ref[0], scorer_label=ev["scorer"])
        if ref[1]:
            cfg["scorer_version_id"] = ref[1]
    return {"selector": {"path": node["selector"]}, "evaluator": {"name": ev["name"], "config": cfg}}


def control_data(g: dict[str, Any]) -> dict[str, Any]:
    scope: dict[str, Any] = {"step_types": [g["applies_to"]], "stages": [g["stage"]]}
    if g.get("step"):
        scope["step_names"] = [g["step"]]
    action: dict[str, Any] = {"decision": g["action"]}
    if g.get("steer_message"):
        action["steering_context"] = {"message": g["steer_message"]}
    return {
        "description": f"{g['title']}. {g['description']}",
        "enabled": True,  # the per-stream binding carries the on/off state
        "execution": "server",
        "scope": scope,
        "condition": condition(g["condition"]),
        "action": action,
        "tags": ["altira-air"],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=PROJECT)
    ap.add_argument("--stream", default="production")
    args = ap.parse_args()

    project_id, status = ensure_project(args.project)
    ok(f"Project '{args.project}': {status} ({project_id})")
    _, log_stream_id, status = ensure_log_stream(project_id, args.stream)
    ok(f"Agent Stream '{args.stream}': {status} ({log_stream_id})")
    if not log_stream_id:
        return 1

    admin = AgentControlAdmin()
    rows, failures = [], 0
    for g in load():
        try:
            data = control_data(g)
            check = admin.client.post("/api/v1/controls/validate", json={"data": data})
            if check.status_code >= 400:
                raise ValueError(check.text[:400])
            control_id, status = admin.upsert_control(g["name"], data)
            admin.bind(control_id, log_stream_id, bool(g["enabled"]))
            rows.append((g["name"], "on" if g["enabled"] else "off", g["stage"], g["action"], status))
        except Exception as e:  # noqa: BLE001
            failures += 1
            fail(f"{g['name']}: {type(e).__name__}: {e}")

    width = max(len(r[0]) for r in rows) if rows else 10
    print(f"\n{'Name':<{width}}  Enabled  Stage  Action   ")
    for name, enabled, stage, action, status in rows:
        print(f"{name:<{width}}  {enabled:<7}  {stage:<5}  {action:<7}  ({status})")
    on = sum(1 for r in rows if r[1] == "on")
    print(f"\n{on} on, {len(rows) - on} off, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
