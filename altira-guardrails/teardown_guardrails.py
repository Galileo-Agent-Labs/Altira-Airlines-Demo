#!/usr/bin/env python3
"""Detach and delete the screenshot guardrails in guardrails.yaml, for a clean retake. Touches nothing else.

    .venv/bin/python altira-guardrails/teardown_guardrails.py [--project "Altira Air"] [--stream production]
"""
from __future__ import annotations

import argparse
import sys

from setup_guardrails import PROJECT, load

from _common import AgentControlAdmin, ensure_log_stream, fail, ok  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=PROJECT)
    ap.add_argument("--stream", default="production")
    args = ap.parse_args()

    from galileo.projects import get_project

    project = get_project(name=args.project)
    _, log_stream_id, _ = ensure_log_stream(str(project.id), args.stream, dry_run=True) if project else (None, None, None)
    admin = AgentControlAdmin()
    failures = 0
    for g in load():
        control = admin.find_control(g["name"])
        if control is None:
            continue
        control_id = control.get("id") or control.get("control_id")
        try:
            if log_stream_id:
                admin.client.post("/api/v1/control-bindings/by-key:delete", json={
                    "target_type": "log_stream", "target_id": log_stream_id, "control_id": control_id})
            admin.client.delete(f"/api/v1/controls/{control_id}").raise_for_status()
            ok(f"Deleted {g['name']}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            fail(f"{g['name']}: {type(e).__name__}: {e}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
