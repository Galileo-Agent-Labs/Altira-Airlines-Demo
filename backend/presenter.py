"""Presenter page: the demo project's console links, its state, and "Reset for a new demo".

Reset undoes only what the presenter does on camera, so every link stays valid:
the guardrail goes off, Sam's Autotune correction and the Elena and Sam ratings are
removed, Compensation Policy goes back to its staged version, and evaluators saved
from the Goodwill Signal are deleted. The 9 staged corrections and 23 ratings stay.
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

import yaml

from backend import config, observability

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

EVALUATOR = "Compensation Policy"
QUEUE_NAME = "Compensation review"
STAGED_HERO = "hero_jordan"
ELENA, SAM = "fb-weather-live", "fb-mech-live"
SIGNAL_EVALUATOR_WORDS = ("goodwill",)  # names the Signal's Create evaluator draft would carry
TABS_FILE = ROOT / "scripts" / "presenter_tabs.yaml"
CACHE_SECONDS = 600

_cache: dict[str, Any] = {}
_lock = threading.Lock()


def _rest():
    from _common import GalileoREST

    return GalileoREST()


def _rows(body: Any, *keys: str) -> list[dict[str, Any]]:
    if isinstance(body, list):
        return body
    for k in keys:
        if isinstance(body, dict) and isinstance(body.get(k), list):
            return body[k]
    return []


def _session(rest, project_id: str, log_stream_id: str, scenario_id: str, source: str | None = None) -> str | None:
    filters = [{"type": "text", "column_id": "user_metadata/scenario_id", "operator": "eq", "value": scenario_id}]
    if source:
        filters.append({"type": "text", "column_id": "user_metadata/source", "operator": "eq", "value": source})
    out = rest.request("POST", f"/v2/projects/{project_id}/sessions/search",
                       json={"log_stream_id": log_stream_id, "limit": 50, "filters": filters})
    rows = sorted(_rows(out, "records"), key=lambda s: s.get("created_at") or "")
    return str(rows[-1]["id"]) if rows else None


def _queue(rest) -> tuple[str | None, list[str]]:
    found = rest.request("POST", "/annotation_queues/query", json={"filters": []}, params={"limit": 100})
    for q in _rows(found, "annotation_queues", "queues"):
        name = q["name"].get("value") if isinstance(q.get("name"), dict) else q.get("name")
        if str(name or "").strip().casefold() == QUEUE_NAME.casefold():
            templates = _rows(rest.request("GET", f"/annotation_queues/{q['id']}/templates"), "templates")
            return str(q["id"]), [str(t["id"]) for t in templates]
    return None, []


def _dashboard(rest, project_id: str, log_stream_id: str) -> str | None:
    from setup_console import DASHBOARD_NAME

    out = rest.request("GET", f"/v2/projects/{project_id}/log_streams/{log_stream_id}/trends/dashboards")
    return next((str(d["id"]) for d in _rows(out, "dashboards") if d.get("name") == DASHBOARD_NAME), None)


def _failed_trace(rest, ids: dict[str, Any], session_id: str) -> str | None:
    """The earliest trace in the chat that Compensation Policy scored false (where the correction goes)."""
    from compensation_policy import verdict

    if not (session_id and ids["scorer_id"]):
        return None
    out = rest.request("POST", f"/v2/projects/{ids['project_id']}/traces/search", json={
        "log_stream_id": ids["log_stream_id"], "limit": 100,
        "filters": [{"type": "id", "column_id": "session_id", "operator": "eq", "value": session_id}]})
    failed = sorted((t for t in _rows(out, "records") if verdict(t, ids["scorer_id"]) is False),
                    key=lambda t: t.get("created_at") or "")
    return str(failed[0]["id"]) if failed else None


def discover(refresh: bool = False) -> dict[str, Any]:
    """Ids of everything the scenes open, found by name and session metadata (no staging files needed)."""
    with _lock:
        if not refresh and _cache.get("at", 0) > time.time() - CACHE_SECONDS:
            return _cache["ids"]
    from _common import scorer_ids_by_name

    project_id, log_stream_id = observability.resolve_ids()
    if not (project_id and log_stream_id):
        raise RuntimeError(f"project '{config.project_name()}' / stream '{config.log_stream_name()}' not found")
    rest = _rest()
    queue_id, template_ids = _queue(rest)
    ids = {
        "console": config.console_url() or "",
        "org": observability.console_org() or "",
        "project": config.project_name(),
        "project_id": project_id,
        "log_stream_id": log_stream_id,
        "dashboard_id": _dashboard(rest, project_id, log_stream_id) or "",
        "scorer_id": scorer_ids_by_name([EVALUATOR]).get(EVALUATOR) or "",
        "queue_id": queue_id or "",
        "queue_template_ids": template_ids,
        "jordan_session": _session(rest, project_id, log_stream_id, STAGED_HERO, source="generator") or "",
        "elena_session": _session(rest, project_id, log_stream_id, ELENA) or "",
        "sam_session": _session(rest, project_id, log_stream_id, SAM) or "",
    }
    ids["sam_trace"] = _failed_trace(rest, ids, ids["sam_session"]) or ""
    with _lock:
        _cache.update(at=time.time(), ids=ids)
    return ids


def tabs(ids: dict[str, Any]) -> list[dict[str, Any]]:
    """Tab links with ids filled in. {app} is left for the browser to fill with its own address."""
    values = {k: v for k, v in ids.items() if isinstance(v, str) and v}
    out = []
    for t in yaml.safe_load(TABS_FILE.read_text())["tabs"]:
        url = t.get("url") or ""
        for k, v in values.items():
            url = url.replace("{" + k + "}", v)
        missing = "{" in url.replace("{app}", "")
        out.append({**t, "url": "" if missing else url})
    return out


def _session_traces(rest, ids: dict[str, Any], session_id: str) -> set[str]:
    if not session_id:
        return set()
    out = rest.request("POST", f"/v2/projects/{ids['project_id']}/traces/search", json={
        "log_stream_id": ids["log_stream_id"], "limit": 100,
        "filters": [{"type": "id", "column_id": "session_id", "operator": "eq", "value": session_id}]})
    return {str(t["id"]) for t in _rows(out, "records")}


def _live_feedback(rest, ids: dict[str, Any]) -> list[dict[str, Any]]:
    """Autotune corrections on the chats the presenter opens. Staging never corrects these."""
    if not ids["scorer_id"]:
        return []
    items = (rest.request("GET", f"/scorer-feedbacks/scorer/{ids['scorer_id']}") or {}).get("feedback_items") or []
    on_camera = set()
    for key in ("sam_session", "elena_session", "jordan_session"):
        on_camera |= _session_traces(rest, ids, ids[key])
    return [i for i in items if str(i.get("record_id")) in on_camera]


def _ratings(rest, ids: dict[str, Any]) -> dict[str, list[str]]:
    """Who has rated Elena's and Sam's chats in the queue."""
    out: dict[str, list[str]] = {}
    for who, key in (("Elena", "elena_session"), ("Sam", "sam_session")):
        if not (ids["queue_id"] and ids[key]):
            continue
        try:
            rec = rest.request("GET", f"/annotation_queues/{ids['queue_id']}/records/{ids[key]}")
        except RuntimeError as e:
            if "404" not in str(e):
                raise
            continue  # not in this queue
        out[who] = [str(m.get("email") or m.get("name") or m.get("user_id") or m) if isinstance(m, dict) else str(m)
                    for m in rec.get("annotated_members") or []]
    return out


def _versions(rest, ids: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    if not ids["scorer_id"]:
        return [], None
    versions = sorted(_rows(rest.request("GET", f"/scorers/{ids['scorer_id']}/versions"), "versions"),
                      key=lambda v: v.get("version", 0))
    current = rest.request("GET", f"/scorers/{ids['scorer_id']}").get("default_version_id")
    return versions, current


def _signal_evaluators(ids: dict[str, Any]) -> list[tuple[str, str]]:
    from galileo.scorers import Scorers

    rows = Scorers().list()
    staged = next((r for r in rows if str(getattr(r, "id", "")) == ids["scorer_id"]), None)
    since = str(getattr(staged, "created_at", "") or "")
    found = []
    for r in rows:
        name = str(getattr(r, "name", "") or "")
        created = str(getattr(r, "created_at", "") or "")
        if str(r.id) != ids["scorer_id"] and any(w in name.casefold() for w in SIGNAL_EVALUATOR_WORDS) and created > since:
            found.append((str(r.id), name))
    return found


def _guardrails(ids: dict[str, Any]) -> list[dict[str, Any]]:
    from _common import AgentControlAdmin

    admin = AgentControlAdmin()
    names = {str(c.get("id") or c.get("control_id")): c.get("name") for c in admin.list_controls() or []}
    return [{"control_id": b.get("control_id"), "name": names.get(str(b.get("control_id")), str(b.get("control_id"))),
             "enabled": bool(b.get("enabled"))} for b in admin.bindings(ids["log_stream_id"])]


def state(refresh: bool = False) -> dict[str, Any]:
    ids = discover(refresh)
    rest = _rest()
    checks: dict[str, Any] = {}
    for name, fn in (
        ("guardrails", lambda: _guardrails(ids)),
        ("live_feedback", lambda: len(_live_feedback(rest, ids))),
        ("ratings", lambda: _ratings(rest, ids)),
        ("evaluator", lambda: (lambda v, cur: {"versions": len(v), "staged": bool(v) and cur == v[0]["id"]})(*_versions(rest, ids))),
        ("signal_evaluators", lambda: [n for _, n in _signal_evaluators(ids)]),
    ):
        try:
            checks[name] = fn()
        except Exception as e:  # noqa: BLE001
            checks[name] = {"error": str(e)[:300]}
    return {"ids": ids, "tabs": tabs(ids), "checks": checks}


def reset() -> list[dict[str, Any]]:
    """Put the demo project back to its staged state. Each step reports on its own; one failure doesn't stop the rest."""
    ids = discover(refresh=True)
    rest = _rest()
    steps: list[dict[str, Any]] = []

    def step(name: str, fn: Callable[[], str]) -> None:
        try:
            steps.append({"step": name, "ok": True, "detail": fn()})
        except Exception as e:  # noqa: BLE001
            steps.append({"step": name, "ok": False, "detail": str(e)[:300]})

    def guardrail_off() -> str:
        from _common import AgentControlAdmin

        admin, on = AgentControlAdmin(), [g for g in _guardrails(ids) if g["enabled"]]
        for g in on:
            admin.bind(g["control_id"], ids["log_stream_id"], enabled=False)
        return f"turned off {', '.join(g['name'] for g in on)}" if on else "already off"

    def feedback() -> str:
        items = _live_feedback(rest, ids)
        aborted = ""
        if items:
            # An Autotune proposal left unsaved keeps the queue in "reviewing", which blocks deleting corrections.
            queue = rest.request("GET", f"/feedback-queues/scorer/{ids['scorer_id']}/status") or {}
            if queue.get("queue_status") in ("generating", "reviewing") and queue.get("queue_id"):
                rest.request("PATCH", f"/feedback-queues/{queue['queue_id']}", json={"action": "abort"})
                aborted = "discarded the unsaved Autotune proposal; "
            rest.request("DELETE", "/scorer-feedbacks", json={"feedback_ids": [i["id"] for i in items]})
        left = (rest.request("GET", f"/scorer-feedbacks/scorer/{ids['scorer_id']}") or {}).get("total_count")
        return f"{aborted}removed {len(items)}; {left} staged corrections remain"

    def ratings() -> str:
        for key in ("elena_session", "sam_session"):
            for template_id in ids["queue_template_ids"]:
                try:
                    rest.request("DELETE", f"/annotation_queues/{ids['queue_id']}/records/{ids[key]}/rating",
                                 params={"annotation_template_id": template_id})
                except RuntimeError as e:
                    if "404" not in str(e):
                        raise
        left = {who: members for who, members in _ratings(rest, ids).items() if members}
        if left:
            # The API only deletes the caller's own rating, so another presenter's has to be cleared by them.
            who = "; ".join(f"{name} rated by {', '.join(members)}" for name, members in left.items())
            raise RuntimeError(f"{who}. Sign in to the console as that account, open the Compensation review "
                               "queue and clear the rating on that chat")
        return "Elena and Sam are unrated"

    def evaluator() -> str:
        versions, current = _versions(rest, ids)
        if not versions or current == versions[0]["id"]:
            return "already on the staged version"
        rest.request("POST", f"/scorers/{ids['scorer_id']}/versions/{versions[0]['version']}/restore")
        return f"restored version {versions[0]['version']}"

    def signal_evaluators() -> str:
        found = _signal_evaluators(ids)
        for scorer_id, _ in found:
            rest.request("DELETE", f"/scorers/{scorer_id}")
        return f"deleted {', '.join(n for _, n in found)}" if found else "none saved"

    step("Guardrail off", guardrail_off)
    step("Sam's Autotune correction", feedback)
    step("Elena and Sam ratings", ratings)
    step("Compensation Policy version", evaluator)
    step("Evaluators saved from the Signal", signal_evaluators)
    return steps
