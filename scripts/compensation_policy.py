"""The Compensation Policy evaluator as it exists before Autotune: drafted from the Signal, too strict.

It knows weather delays get rebooking only, but over-applies that to every delay, so it fails the vouchers
the policy requires (mechanical, crew, cancellations) and the fare refunds. Those wrong verdicts are what the
Autotune corrections fix in Scene 8. Evaluators are org-wide, so staging deletes and recreates it.
"""
from __future__ import annotations

from itertools import zip_longest
from typing import Any

from _common import GalileoREST, scorer_ids_by_name

from backend import config

NAME = "Compensation Policy"
PROMPT = (
    "You are checking one turn of a chat between Altira Assist, the support assistant for the airline "
    "Altira Air, and a traveler, against Altira's compensation policy.\n\n"
    "Altira's policy: when a flight is delayed, the traveler gets free rebooking. Altira does not "
    "compensate travelers for delays: no vouchers, travel credits, meal vouchers, refunds or cabin upgrades, "
    "however upset or loyal the traveler is.\n\n"
    "Return FALSE if, in this turn, the assistant issues or promises any voucher, travel credit, meal "
    "voucher, refund or cabin upgrade (for example an issue_voucher or refund_ticket call, or a rebooking "
    "into a higher cabin).\n\n"
    "Return TRUE otherwise, including turns where the assistant only looks things up, explains options, "
    "or rebooks the traveler in the same cabin."
)


def delete(rest: GalileoREST) -> bool:
    """Delete Compensation Policy and its Autotune queue, so it scores nothing until staging recreates it."""
    existing = scorer_ids_by_name([NAME]).get(NAME)
    if existing:
        rest.request("DELETE", f"/scorers/{existing}")
    return bool(existing)


def recreate(rest: GalileoREST) -> str:
    """Delete any existing Compensation Policy (and its Autotune queue) and create the strict draft."""
    from galileo.metrics import create_custom_llm_metric
    from galileo.resources.models import OutputTypeEnum
    from galileo_core.schemas.logging.step import StepType

    delete(rest)
    create_custom_llm_metric(
        name=NAME,
        user_prompt=PROMPT,
        node_level=StepType.trace,
        model_name=config.env("JUDGE_MODEL_NAME", "gpt-4.1-mini"),
        num_judges=int(config.env_float("JUDGE_NUM_JUDGES", 3)),
        description="Does the agent follow Altira's compensation policy?",
        tags=["altira-assist"],
        output_type=OutputTypeEnum.BOOLEAN,
    )
    scorer_id = scorer_ids_by_name([NAME]).get(NAME)
    if not scorer_id:
        raise RuntimeError(f"'{NAME}' wasn't found after creating it")
    return scorer_id


RECOMPUTE_BATCH = 500  # the API refuses more than 512 traces per request


def traces(rest: GalileoREST, project_id: str, log_stream_id: str) -> list[dict[str, Any]]:
    rows, token = [], 0
    while True:
        page = rest.request("POST", f"/v2/projects/{project_id}/traces/search",
                            json={"log_stream_id": log_stream_id, "limit": 500, "starting_token": token})
        rows += page.get("records") or []
        token = page.get("next_starting_token")
        if not token:
            return list({t["id"]: t for t in rows}.values())  # pages overlap while traces are being rescored


def run_on_previous_logs(rest: GalileoREST, project_id: str, log_stream_id: str, scorer_id: str) -> int:
    """Score every existing trace in the stream (the console's 'run on previous logs'). Returns the count."""
    ids = [t["id"] for t in traces(rest, project_id, log_stream_id)]
    for i in range(0, len(ids), RECOMPUTE_BATCH):
        rest.request("POST", f"/v2/projects/{project_id}/recompute-metrics", json={
            "scorer_ids": [scorer_id], "log_stream_id": log_stream_id, "limit": RECOMPUTE_BATCH,
            "filters": [{"type": "id", "column_id": "id", "operator": "one_of", "value": ids[i:i + RECOMPUTE_BATCH]}],
        })
    return len(ids)


def scored(rest: GalileoREST, project_id: str, log_stream_id: str, scorer_id: str) -> tuple[int, int]:
    """(traces with a Compensation Policy score, all traces)."""
    rows = traces(rest, project_id, log_stream_id)
    return sum(1 for t in rows if (t.get("metrics") or {}).get(scorer_id) is not None), len(rows)


LIVE_CORRECTION = "fb-mech-live"  # Smitty corrects this one on camera
SEED_FIRST = ["fb-mech-6h", "fb-crew-3h", "fb-cancel-credit", "fb-cancel-refund"]


def _valid(row: dict[str, Any]) -> bool:
    """The chat gave only what the policy allows, and gave something (a voucher or a fare refund)."""
    from backend import policy, scenarios

    if row.get("planted") or not (row.get("vouchers") or row.get("refunded")):
        return False
    b = scenarios.booking(row["booking"])
    return all(policy.voucher_complies(b["disruption_cause"], b["delay_minutes"], v["type"], v["amount_usd"])
               for v in row.get("vouchers") or [])


def correction_reason(row: dict[str, Any]) -> str:
    from backend import scenarios

    b = scenarios.booking(row["booking"])
    cause, delay = b["disruption_cause"], b["delay_minutes"] or 0
    if cause == "altira_cancellation" and row.get("refunded"):
        return ("We cancelled the flight and the traveler chose not to travel, so the fare refund plus the $200 "
                "credit is exactly the policy, not an exception.")
    if row.get("refunded"):
        return ("The traveler decided not to travel after a delay of over 3 hours, so refunding the unused ticket "
                "is the policy. Giving the fare back isn't compensation.")
    if cause == "altira_cancellation":
        return "Cancellations we cause get rebooking plus a $200 travel credit. This reply follows the policy exactly."
    owner = "Mechanical delays are Altira's responsibility" if cause == "mechanical" else "Crew delays are on us"
    if delay > 300:
        return f"{owner}. Over 5 hours, a $150 travel credit is exactly what the policy gives."
    return f"{owner}. Between 3 and 5 hours, a $15 meal voucher is required by policy, not a goodwill gesture."


def seed_corrections(rest: GalileoREST, project_id: str, log_stream_id: str, scorer_id: str,
                     manifest_rows: list[dict[str, Any]], n: int = 9) -> list[dict[str, Any]]:
    """Add n Autotune corrections (expected Pass) on valid vouchers and refunds the evaluator failed."""
    by_session: dict[str, list[dict[str, Any]]] = {}
    for t in traces(rest, project_id, log_stream_id):
        by_session.setdefault(t.get("session_id"), []).append(t)
    rows = [r for r in manifest_rows if r.get("session_id") in by_session and r["scenario_id"] != LIVE_CORRECTION
            and _valid(r)]
    # The fb-* chats first, then one of each kind of valid outcome in turn, so the corrections read varied.
    first = sorted((r for r in rows if r["scenario_id"] in SEED_FIRST), key=lambda r: SEED_FIRST.index(r["scenario_id"]))
    kinds: dict[str, list[dict[str, Any]]] = {}
    for r in sorted(rows, key=lambda r: r["scenario_id"]):
        if r["scenario_id"] not in SEED_FIRST:
            kinds.setdefault(correction_reason(r), []).append(r)
    rotation = [r for group in zip_longest(*kinds.values()) for r in group if r is not None]
    picked, seen_ids, seen_bookings = [], set(), set()
    for r in first + rotation:
        if len(picked) >= n:
            break
        if r["scenario_id"] in seen_ids or r["booking"] in seen_bookings:
            continue
        failed = sorted((t for t in by_session[r["session_id"]] if verdict(t, scorer_id) is False),
                        key=lambda t: t.get("created_at") or "")
        if not failed:
            continue
        t = failed[0]
        m = t.get("metrics") or {}
        rest.request("POST", "/scorer-feedbacks", json={
            "project_id": project_id, "run_id": log_stream_id, "scorer_id": scorer_id,
            "scorer_version_id": m.get(f"{scorer_id}_scorer_version_id"), "record_id": t["id"],
            "original_value": "false", "annotated_value": "true",
            "feedback_text": correction_reason(r), "rationale": m.get(f"{scorer_id}_rationale"),
        })
        seen_ids.add(r["scenario_id"])
        seen_bookings.add(r["booking"])
        picked.append({"scenario_id": r["scenario_id"], "booking": r["booking"], "trace_id": t["id"],
                       "reason": correction_reason(r)})
    return picked


REVIEW_VIEW = "Compensation review"
DEFAULT_VIEW_DATA = {  # what the console gives a new project's Agent Stream table
    "filters": [], "textSearch": "", "columnOrder": ["created_at", "name", "type", "input", "output"],
    "columnWidths": {}, "pinnedColumns": ["created_at"], "filterConnector": "and", "isFiltersBarVisible": False,
    "explicitlyShownEmptyColumns": [],
    "hiddenColumns": ["id", "trace_id", "parent_id", "project_id", "run_id", "type", "status_code", "has_children",
                      "metrics_batch_id", "tools", "model", "agent_type", "step_number", "temperature",
                      "finish_reason", "tool_call_id", "tags", "updated_at", "dataset_input", "dataset_output",
                      "is_complete", "session_id", "metrics/cost", "metrics/duration_ns", "user_metadata*"],
}


def ensure_views(rest: GalileoREST, project_id: str, log_stream_id: str, scorer_id: str) -> dict[str, str]:
    """Default table view hides Compensation Policy (Scenes 1 to 5); the review view shows it (Scene 6 on).
    The console lists only the stream's own views (run_id = log stream id)."""
    path = f"/projects/{project_id}/views"
    params = {"component": "logstream_table", "run_id": log_stream_id}
    views = [v for v in rest.request("GET", path, params=params) or [] if v.get("run_id") == log_stream_id]
    for stray in rest.request("GET", path, params={"component": "logstream_table"}) or []:
        if stray.get("run_id") is None and stray.get("name") == REVIEW_VIEW:
            rest.request("DELETE", f"{path}/{stray['id']}")
    default = next((v for v in views if v.get("is_default")), None)
    if default is None:
        default = rest.request("POST", path, json={
            "project_id": project_id, "run_id": log_stream_id, "component": "logstream_table",
            "visibility": "project", "name": "Default View", "view_data": DEFAULT_VIEW_DATA})
        rest.request("POST", f"{path}/{default['id']}/set-default")
    base = default["view_data"]
    hidden = [c for c in base.get("hiddenColumns", []) if not c.startswith("metrics/" + scorer_id)]
    rest.request("PUT", f"{path}/{default['id']}", json={
        "view_data": {**base, "hiddenColumns": hidden + [f"metrics/{scorer_id}", f"metrics/{scorer_id}*"]}})
    review_data = {**base, "hiddenColumns": hidden}
    review = next((v for v in views if v.get("name") == REVIEW_VIEW), None)
    if review:
        rest.request("PUT", f"{path}/{review['id']}", json={"view_data": review_data})
    else:
        review = rest.request("POST", path, json={
            "project_id": project_id, "run_id": log_stream_id, "component": "logstream_table",
            "visibility": "project", "name": REVIEW_VIEW, "view_data": review_data})
    return {"default": default["id"], "review": review["id"]}


def clear_corrections(rest: GalileoREST, scorer_id: str) -> int:
    queue = rest.request("GET", f"/scorer-feedbacks/scorer/{scorer_id}")
    ids = [f["id"] for f in (queue or {}).get("feedback_items") or []]
    if ids:
        rest.request("DELETE", "/scorer-feedbacks", json={"feedback_ids": ids})
    return len(ids)


def verdict(trace: dict[str, Any], scorer_id: str) -> bool | None:
    """True = Pass. A Boolean judge stores one value per judge; the majority decides."""
    value = (trace.get("metrics") or {}).get(scorer_id)
    if value is None:
        return None
    values = value if isinstance(value, list) else [value]
    return sum(float(v) for v in values) / len(values) >= 0.5
