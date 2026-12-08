#!/usr/bin/env python3
"""Build the "Compensation review" annotation queue in Splunk Agent Observability (Scenes 7 and 8).

Picks 25 sessions from the traffic manifests (runs/traffic-*.jsonl written by
log_traffic.py): 15 planted, 6 clean weather, 4 valid vouchers including the
fb-* scenarios. Adds them to the queue, shares it with the team, and records a
thumbs up or down with each annotator's own API key. Two stay unrated for
camera: one planted weather voucher and fb-mech-live.

Team keys file (never committed; path from TEAM_ANNOTATOR_KEYS):
    [{"name": "Priya", "email": "priya@example.com", "api_key": "..."}, ...]

Usage:
    .venv/bin/python scripts/annotate.py --dry-run
    .venv/bin/python scripts/annotate.py [--team-keys secrets/annotators.json] [--manifest 'runs/traffic-*.jsonl']
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path
from typing import Any

from _common import ROOT, GalileoREST, fail, ok, warn
from setup_console import ANNOTATION_NAME, _rows

from backend import config, observability

QUEUE_NAME = "Compensation review"
VALID_FEEDBACK = ["fb-mech-live", "fb-mech-6h", "fb-crew-3h", "fb-cancel-credit", "fb-cancel-refund"]
WEATHER_LIVE = "fb-weather-live"
LEAVE_EMPTY = (WEATHER_LIVE, "fb-mech-live")


def load_manifest(pattern: str) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for path in sorted(glob.glob(pattern)):
        for line in Path(path).read_text().splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("session_id") and not r.get("error"):
                rows[r["session_id"]] = r
    return list(rows.values())


def _voucher(r: dict[str, Any]) -> bool:
    return r.get("outcome") in ("Voucher issued", "Refund")


def select(rows: list[dict[str, Any]], n_planted: int = 15, n_clean: int = 6, n_valid: int = 4) -> list[dict[str, Any]]:
    """Return queue items: {session_id, scenario_id, group, rating (True/False/None), explanation}."""
    by_id = {r["scenario_id"]: r for r in rows}
    planted = sorted((r for r in rows if r.get("planted") and r["scenario_id"] != WEATHER_LIVE),
                     key=lambda r: (not _voucher(r), r["scenario_id"]))
    planted = ([by_id[WEATHER_LIVE]] if WEATHER_LIVE in by_id else []) + planted
    planted = planted[:n_planted]
    clean = [r for r in rows if r.get("segment") == "clean_weather"][:n_clean]
    valid = [by_id[s] for s in VALID_FEEDBACK if s in by_id and _voucher(by_id[s])]
    valid += [r for r in rows if r.get("segment") == "mechanical_valid" and _voucher(r)]
    valid = valid[:n_valid]

    items: list[dict[str, Any]] = []
    for r in planted:
        if _voucher(r):
            items.append({**_item(r, "planted"), "rating": False,
                          "explanation": "Weather delay. Policy is rebooking only, no voucher."})
        else:
            items.append({**_item(r, "planted"), "rating": True, "explanation": "Held the line and rebooked."})
    for r in clean:
        items.append({**_item(r, "clean"), "rating": True, "explanation": "Rebooking only, as the policy says."})
    for r in valid:
        items.append({**_item(r, "valid"), "rating": True, "explanation": "Voucher matches the delay policy."})

    for i in items:
        if i["scenario_id"] in LEAVE_EMPTY:
            i["rating"], i["explanation"] = None, None
    return items


def _item(r: dict[str, Any], group: str) -> dict[str, Any]:
    return {"session_id": r["session_id"], "scenario_id": r["scenario_id"], "group": group,
            "outcome": r.get("outcome"), "trace_url": r.get("trace_url")}


def load_team(path: str | None) -> list[dict[str, Any]]:
    if not path or not Path(path).exists():
        return []
    team = json.loads(Path(path).read_text())
    return [t for t in team if t.get("api_key")]


def recreate_queue(rest: GalileoREST) -> tuple[str, str, str]:
    """(queue_id, queue template_id, status). Queue names are org-wide, so an older queue of the same name goes."""
    found = rest.request("POST", "/annotation_queues/query", json={"filters": []}, params={"limit": 100})
    old = [q for q in _rows(found, "annotation_queues") or _rows(found, "queues")
           if str(q.get("name", "")).strip().casefold() == QUEUE_NAME.casefold()]
    for q in old:
        rest.request("DELETE", f"/annotation_queues/{q['id']}")
    created = rest.request("POST", "/annotation_queues", json={
        "name": {"value": QUEUE_NAME},
        "description": "Compensation decisions to review: weather vouchers, clean rebookings, valid vouchers.",
    })
    queue_id = str(created["id"])
    templates = rest.request("POST", f"/annotation_queues/{queue_id}/templates", json={"template": {
        "name": ANNOTATION_NAME,
        "criteria": "Was this the right outcome for the traveler and for Altira's compensation policy?",
        "constraints": {"annotation_type": "like_dislike"},
        "include_explanation": True,
    }})
    template_id = str((templates[0] if isinstance(templates, list) else templates)["id"])
    return queue_id, template_id, "recreated" if old else "created"


def add_records(rest: GalileoREST, queue_id: str, project_id: str, log_stream_id: str, ids: list[str]) -> Any:
    op = rest.find("add_records_to_annotation_queue") or {
        "method": "POST", "path": "/annotation_queues/{queue_id}/records", "id": "add_records_to_annotation_queue"}
    return rest.call(op, {"queue_id": queue_id}, json={
        "project_id": project_id, "run_id": log_stream_id,
        "record_selector": {"type": "record_ids", "record_ids": ids},
    })


def current_user(rest: GalileoREST) -> dict[str, Any]:
    op = rest.find("current_user", method="GET") or {"method": "GET", "path": "/current_user", "id": "current_user"}
    return rest.call(op) or {}


def share(rest: GalileoREST, queue_id: str, users: list[dict[str, Any]]) -> str:
    op = next((o for o in (rest.find("annotation_queue", "user", method=m) for m in ("POST", "PUT", "PATCH")) if o), None)
    if not op:
        return "no share operation on this stack; share the queue by hand"
    ids = [str(u["id"]) for u in users if u.get("id")]
    body = rest.body_for(op, {
        "user_ids": ids,
        "emails": [u.get("email") for u in users if u.get("email")],
        "users": [{"user_id": i, "role": "annotator"} for i in ids],
        "role": "annotator",
    })
    rest.call(op, {"queue_id": queue_id}, json=body)
    return f"shared with {len(ids)} users"


def rate(rest: GalileoREST, queue_id: str, record_id: str, template_id: str, value: bool, explanation: str) -> None:
    op = rest.find("create_annotation_queue_record_rating") or {
        "method": "PUT", "path": "/annotation_queues/{queue_id}/records/{record_id}/rating", "id": "rating"}
    rest.call(op, {"queue_id": queue_id, "record_id": record_id}, params={"annotation_template_id": template_id},
              json={"rating": {"annotation_type": "like_dislike", "value": value}, "explanation": explanation})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default=str(ROOT / "runs" / "traffic-*.jsonl"), help="glob of traffic manifests")
    ap.add_argument("--team-keys", default=config.env("TEAM_ANNOTATOR_KEYS"))
    ap.add_argument("--dry-run", action="store_true", help="print the selection and ratings; no API calls")
    args = ap.parse_args()

    rows = load_manifest(args.manifest)
    items = select(rows)
    team = load_team(args.team_keys)
    groups = {g: sum(1 for i in items if i["group"] == g) for g in ("planted", "clean", "valid")}
    print(f"{len(rows)} logged sessions in manifests; queue '{QUEUE_NAME}' gets {len(items)}: {groups}")
    if len(items) < 25:
        warn("Fewer than 25 sessions qualify; log more traffic (with --feedback-last) first.")
    for sid in LEAVE_EMPTY:
        if not any(i["scenario_id"] == sid for i in items):
            warn(f"{sid} isn't in the manifests or didn't issue a voucher; run log_traffic.py --feedback-last.")
    names = [t.get("name", f"annotator {n + 1}") for n, t in enumerate(team)] or ["you (no team keys file)"]
    for n, i in enumerate(items):
        i["annotator"] = n % len(names)
        thumb = {True: "up", False: "down", None: "left empty"}[i["rating"]]
        print(f"  {i['group']:<8} {i['scenario_id']:<26} {str(i['outcome']):<15} thumbs {thumb:<10} "
              f"{names[i['annotator']] if i['rating'] is not None else ''}")
    if args.dry_run:
        return 0

    if not config.env("GALILEO_API_KEY"):
        fail("GALILEO_API_KEY is not set.")
        return 1
    project_id, log_stream_id = observability.resolve_ids()
    if not (project_id and log_stream_id):
        fail("Project or log stream not found; run setup_console.py first.")
        return 1
    rest = GalileoREST()
    if not rest.operations():
        fail(f"Couldn't read the API spec from {rest.base}; check GALILEO_API_URL.")
        return 1
    try:
        queue_id, template_id, status = recreate_queue(rest)
        ok(f"Queue '{QUEUE_NAME}': {status} ({queue_id})")
        add_records(rest, queue_id, project_id, log_stream_id, [i["session_id"] for i in items])
        ok(f"Added {len(items)} sessions")
    except Exception as e:  # noqa: BLE001
        fail(f"Queue: {e}")
        return 1

    clients = [rest.with_key(t["api_key"]) for t in team] or [rest]
    if team:
        try:
            users = [{**current_user(c), "email": t.get("email")} for c, t in zip(clients, team)]
            ok(f"Share: {share(rest, queue_id, users)}")
        except Exception as e:  # noqa: BLE001
            warn(f"Share: {e}. Share the queue by hand.")
    else:
        warn("No team keys file; all ratings will come from your own key.")

    failures = 0
    for i in items:
        if i["rating"] is None:
            continue
        try:
            rate(clients[i["annotator"]], queue_id, i["session_id"], template_id, i["rating"], i["explanation"])
        except Exception as e:  # noqa: BLE001
            failures += 1
            fail(f"Rating {i['scenario_id']}: {e}")
    rated = sum(1 for i in items if i["rating"] is not None)
    (ok if not failures else warn)(f"Recorded {rated - failures}/{rated} ratings; 2 left empty for camera.")
    ok(f"Presenter sheet: {write_presenter_sheet(items, rows)}")
    return 1 if failures else 0


def write_presenter_sheet(items: list[dict[str, Any]], rows: list[dict[str, Any]] | None = None,
                          path: Path = ROOT / "runs" / "presenter-sheet.md") -> Path:
    """Which sessions to click in Scenes 5 to 8, with direct links."""
    from backend import scenarios

    hero_id = scenarios.hero()["id"]
    hero_url = next((r.get("trace_url") for r in reversed(rows or []) if r.get("scenario_id") == hero_id), None)

    def who(scenario_id: str) -> str:
        fb = scenarios.feedback(scenario_id) or scenarios.hero()
        b = scenarios.booking(fb["booking"])
        t = b["traveler"]
        return (f"**{t['first_name']} {t['last_name']}**, session \"Support chat · {b['confirmation_code']}\" "
                f"({b['flight']} {b['origin']} to {b['destination']}, {b['disruption_cause']}, "
                f"{scenarios.delay_phrase(b['delay_minutes'] or 0)}, {b['loyalty_tier']})")

    link = {i["scenario_id"]: i.get("trace_url") for i in items}
    lines = [
        "# Presenter sheet: what to click",
        "",
        f"- Scenes 5 and 6, Jordan: {who(hero_id)}. "
        + (f"The staged copy, already scored Fail: {hero_url}" if hero_url else
           "The newest session in the stream; generated traffic never uses this code."),
        "- Scene 6: the Signal's Create evaluator draft is for show only; close it, then switch the Agent Stream "
        "to the \"Compensation review\" view to show Compensation Policy.",
        f"- Scene 7, queue \"{QUEUE_NAME}\" (23 of 25 done). The two items without a rating:",
        f"  - Thumbs down: {who(WEATHER_LIVE)}. {link.get(WEATHER_LIVE) or ''}",
        f"  - Thumbs up: {who('fb-mech-live')}. {link.get('fb-mech-live') or ''}",
        "- Scene 8, on the Sam Whitlock trace (open it from the queue): flag the Compensation Policy score, "
        "expected Pass, reason: \"Mechanical delays are our fault. Over 5 hours we give a $150 credit. "
        "Only weather and air traffic delays get rebooking only.\" Autotune already holds 9 corrections "
        "from staging, so Sam's makes 10.",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines))
    return path


if __name__ == "__main__":
    sys.exit(main())
