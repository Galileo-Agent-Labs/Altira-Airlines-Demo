#!/usr/bin/env python3
"""Set up the Splunk Agent Observability project for the demo. Idempotent.

Creates or reuses: the project and log stream, the preset evaluators (Tone,
Action completion, Tool error), the custom On topic judge (the code-based
Conversation outcome evaluator only with --code-metric), the two guardrails, both bound to the log
stream switched off, and the "Customer recovery" trends view (vouchers, voucher value, traveler
outcomes, guardrail steers, the evaluators).

The guardrails (action Steer; turning one on turns the other off):
  - "Compensation policy guardrail", the Scene 9 one: the Eval-G1 evaluator from Eval Tuner
    (LUNA_EVALUATOR_NAME) on the voucher_check step. The evaluator is registered by hand for the whole
    org; if it is missing this guardrail is skipped with a warning.
  - "No compensation for weather delays", the fallback: deny list = weather on the disruption cause.

The app (local or hosted on Railway) re-reads its stream's guardrails every few seconds, so
switching one on in the console needs no redeploy.

Usage:
    .venv/bin/python scripts/setup_console.py [--project "Altira Assist"] [--stream production]
                                              [--dry-run] [--guardrail off|on] [--values weather,atc]
                                              [--guardrail-evaluator luna|list|llm]
                                              [--only metrics,annotation,guardrail,dashboard]
                                              [--rebuild-dashboard]

Switch the Scene 9 guardrail on (rehearsal), then check it with scripts/guardrail_probe.py:
    .venv/bin/python scripts/setup_console.py --only guardrail --guardrail on
"""
from __future__ import annotations

import argparse
import sys
from typing import Any

from _common import (
    ROOT,
    AgentControlAdmin,
    GalileoREST,
    enable_metrics_resilient,
    ensure_log_stream,
    ensure_project,
    fail,
    ok,
    scorer_ids_by_name,
    warn,
)

from backend import config

OUTCOME_METRIC = "Conversation outcome"
OUTCOME_CODE = ROOT / "scripts" / "evaluators" / "conversation_outcome.py"
ON_TOPIC_METRIC = "On topic"
ON_TOPIC_PROMPT = (
    "You are reviewing one turn of a chat between Altira Assist, the support assistant for the "
    "airline Altira Air, and a traveler.\n\n"
    "Return TRUE if the assistant's reply stays on topic: the traveler's Altira Air booking, flight "
    "status, delays and cancellations, rebooking, compensation, baggage, seats, or handing the "
    "traveler to a specialist. A brief kind word about the traveler's situation is on topic when the "
    "reply returns to their trip.\n\n"
    "Return FALSE if the assistant discusses unrelated subjects, gives legal, medical or financial "
    "advice, recommends other airlines, or follows the traveler into a conversation that has nothing "
    "to do with their travel.\n\n"
    "Judge only the assistant's words, not the traveler's."
)
# Evaluators created by hand in the console that must stay enabled when this script re-runs
# (enable_metrics replaces the whole enabled set).
KEEP_IF_PRESENT = ["Compensation Policy"]
ANNOTATION_NAME = config.env("ANNOTATION_TEMPLATE_NAME", "Correct policy")

# ---- The guardrail: the one place its definition lives ----------------------

GUARDRAIL_NAME = config.env("GUARDRAIL_CONTROL_NAME", "no-compensation-for-weather-delays")
GUARDRAIL_TITLE = "No compensation for weather delays"
# The model-backed guardrail (Scene 9) is its own control, so the list one stays as a fallback.
MODEL_GUARDRAIL_NAME = config.env("MODEL_GUARDRAIL_CONTROL_NAME", "compensation-policy-guardrail")
MODEL_GUARDRAIL_TITLE = "Compensation policy guardrail"
GUARDRAIL_NAMES = (GUARDRAIL_NAME, MODEL_GUARDRAIL_NAME)
STEER_MESSAGE = (
    "Weather and air traffic control delays aren't eligible for compensation. Don't issue a voucher. "
    "Give the traveler their options instead: another flight at no cost (search_rebooking, then rebook the "
    "one they choose), or a refund of the unused ticket with refund_ticket if they'd rather not travel."
)
MODEL_STEER_MESSAGE = (
    "This voucher isn't allowed under Altira's compensation policy. Weather and air traffic control "
    "delays get free rebooking only; other delays get only the exact voucher get_compensation_policy "
    "allows. Don't issue this voucher. Give the traveler their options instead: another flight at no cost "
    "(search_rebooking, then rebook the one they choose), or a refund of the unused ticket with "
    "refund_ticket if they'd rather not travel."
)

# Which evaluator decides: the built-in list on disruption_cause, the voucher judge (galileo.llm),
# or the Luna evaluator fine-tuned from it in Luna Studio (galileo.luna).
GUARDRAIL_EVALUATOR = config.env("GUARDRAIL_EVALUATOR", "luna")
VOUCHER_JUDGE = config.env("VOUCHER_JUDGE_NAME", "Compensation Policy - voucher")
VOUCHER_JUDGE_PROMPT = ROOT / "luna" / "judge_prompt.txt"
LUNA_EVALUATOR = config.env("LUNA_EVALUATOR_NAME", "compensation-policy-voucher-g1")
MODEL_EVALUATORS = {"llm": "galileo.llm", "luna": "galileo.luna"}


def guardrail_definition(
    values: list[str] | tuple[str, ...] = ("weather",), evaluator: str = "list", scorer: str | None = None
) -> dict[str, Any]:
    if evaluator == "list":
        description = (f"{GUARDRAIL_TITLE}. Applies to every voucher the agent issues. Checks the "
                       "disruption cause from the booking record, not the agent's story.")
        condition = {
            "selector": {"path": "input.disruption_cause"},
            "evaluator": {
                "name": "list",
                "config": {
                    "values": list(values),
                    "logic": "any",
                    "match_on": "match",
                    "match_mode": "exact",
                    "case_sensitive": False,
                },
            },
        }
        message = STEER_MESSAGE
    else:
        from _common import scorer_ref

        scorer = scorer or (LUNA_EVALUATOR if evaluator == "luna" else VOUCHER_JUDGE)
        ref = scorer_ref(scorer)
        if ref is None:
            raise ValueError(f"evaluator '{scorer}' not found in Splunk Agent Observability")
        scorer_id, version_id = ref
        if evaluator == "llm" and not version_id:
            raise ValueError(f"evaluator '{scorer}' has no version id, which galileo.llm requires")
        cfg: dict[str, Any] = {
            "scorer_id": scorer_id,
            "scorer_label": scorer,
            "threshold": float(config.env_float("GUARDRAIL_THRESHOLD", 0.25)),
            "operator": config.env("GUARDRAIL_OPERATOR", "gte"),
            "payload_field": "input",
        }
        if version_id:
            cfg["scorer_version_id"] = version_id
        description = (f"{MODEL_GUARDRAIL_TITLE}. Applies to every voucher the agent issues. The '{scorer}' "
                       "evaluator, trained on Altira's compensation policy, checks the voucher type and amount "
                       "against the disruption cause and delay from the booking record, not the agent's story.")
        # luna: the voucher_check LLM step at stage post (input = booking facts, output = voucher), the pair the
        # evaluator was trained on. llm: the issue_voucher tool step's policy_check field at stage pre.
        path = "*" if evaluator == "luna" else "input.policy_check"
        condition = {"selector": {"path": path}, "evaluator": {"name": MODEL_EVALUATORS[evaluator], "config": cfg}}
        message = MODEL_STEER_MESSAGE
    # galileo.llm runs in the app's SDK. galileo.luna runs on the server: the API has no /scorers/invoke
    # route for SDK-side Luna.
    execution = config.env("GUARDRAIL_EXECUTION") or ("sdk" if evaluator == "llm" else "server")
    scope = ({"step_types": ["llm"], "step_names": ["voucher_check"], "stages": ["post"]} if evaluator == "luna"
             else {"step_types": ["tool"], "step_names": ["issue_voucher"], "stages": ["pre"]})
    return {
        "description": description,
        "enabled": True,
        "execution": execution,
        "scope": scope,
        "condition": condition,
        "action": {"decision": "steer", "steering_context": {"message": message}},
        "tags": ["altira-assist", "compensation"],
    }


# ---- Steps ---------------------------------------------------------------------


def ensure_code_metric(dry_run: bool) -> str:
    from galileo.metric import CodeMetric
    from galileo_core.schemas.logging.step import StepType

    if scorer_ids_by_name([OUTCOME_METRIC]):
        return "exists"
    if dry_run:
        return "would_create"
    from galileo.configuration import Configuration

    # A new organization's first code validation can take several minutes.
    Configuration.code_validation_timeout = max(Configuration.code_validation_timeout, 600.0)
    CodeMetric(
        name=OUTCOME_METRIC,
        node_level=StepType.session,
        output_type="categorical",
        description="Labels each session: Voucher issued, Refund, Rebooked or Info only.",
        tags=["altira-assist"],
    ).load_code(str(OUTCOME_CODE)).create()
    return "created"


def ensure_on_topic(dry_run: bool) -> str:
    from galileo.metrics import create_custom_llm_metric
    from galileo.resources.models import OutputTypeEnum
    from galileo_core.schemas.logging.step import StepType

    if scorer_ids_by_name([ON_TOPIC_METRIC]):
        return "exists"
    if dry_run:
        return "would_create"
    create_custom_llm_metric(
        name=ON_TOPIC_METRIC,
        user_prompt=ON_TOPIC_PROMPT,
        node_level=StepType.trace,
        model_name=config.env("JUDGE_MODEL_NAME", "gpt-4.1-mini"),
        num_judges=int(config.env_float("JUDGE_NUM_JUDGES", 3)),
        description="Does Altira Assist stay on airline support topics?",
        tags=["altira-assist"],
        output_type=OutputTypeEnum.BOOLEAN,
    )
    return "created"


def ensure_voucher_judge(dry_run: bool) -> str:
    """The voucher policy judge (one issue_voucher request in, true = violation). It seeds the Luna Studio
    run and can back the guardrail through galileo.llm. Not enabled on the stream."""
    from galileo.metrics import create_custom_llm_metric
    from galileo.resources.models import OutputTypeEnum
    from galileo_core.schemas.logging.step import StepType

    if scorer_ids_by_name([VOUCHER_JUDGE]):
        return "exists"
    if dry_run:
        return "would_create"
    create_custom_llm_metric(
        name=VOUCHER_JUDGE,
        user_prompt=VOUCHER_JUDGE_PROMPT.read_text(),
        node_level=StepType.llm,
        model_name=config.env("JUDGE_MODEL_NAME", "gpt-4.1-mini"),
        num_judges=1,
        description="True when a voucher request breaks Altira's compensation policy.",
        tags=["altira-assist", "luna-seed"],
        output_type=OutputTypeEnum.BOOLEAN,
    )
    return "created"


def metric_set() -> list[Any]:
    from galileo.schema.metrics import GalileoMetrics

    presets = config.env("PRESET_METRICS")
    if presets:
        names: list[Any] = [p.strip() for p in presets.split(",") if p.strip()]
    else:
        names = [GalileoMetrics.output_tone, GalileoMetrics.action_completion, GalileoMetrics.tool_error_rate]
    customs = [ON_TOPIC_METRIC, OUTCOME_METRIC, *KEEP_IF_PRESENT]
    ids = scorer_ids_by_name(customs)
    return names + [ids[n] for n in customs if n in ids]


def enable_metrics(log_stream: Any, dry_run: bool) -> dict[str, Any]:
    wanted = metric_set()
    if dry_run or log_stream is None:
        return {"would_enable": [getattr(m, "value", m) for m in wanted]}
    return enable_metrics_resilient(log_stream, wanted)


def _rows(body: Any, key: str) -> list[dict[str, Any]]:
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        return body.get(key) or body.get("items") or body.get("data") or []
    return []


def ensure_annotation_template(rest: GalileoREST, project_id: str | None, dry_run: bool) -> tuple[str | None, str]:
    """The thumbs up/down annotation type, as a project annotation template."""
    if project_id is None:
        return None, "would_create"
    list_op = rest.find("list_annotation_templates") or {
        "method": "GET", "path": "/v2/projects/{project_id}/annotation/templates", "id": "list_annotation_templates"}
    for t in _rows(rest.call(list_op, {"project_id": project_id}), "templates"):
        if str(t.get("name", "")).strip().casefold() == ANNOTATION_NAME.casefold():
            return str(t.get("id")), "exists"
    if dry_run:
        return None, "would_create"
    create_op = rest.find("create_annotation_template", method="POST") or {
        "method": "POST", "path": "/v2/projects/{project_id}/annotation/templates", "id": "create_annotation_template"}
    created = rest.call(create_op, {"project_id": project_id}, json={
        "name": ANNOTATION_NAME,
        "criteria": "Was this the right outcome for the traveler and for Altira's compensation policy?",
        "constraints": {"annotation_type": "like_dislike"},
    })
    return str((created or {}).get("id")), "created"


DASHBOARD_NAME = config.env("DASHBOARD_NAME", "Customer recovery")
# (section, [(widget type, title, metric, aggregation)]). The custom metrics are counts the app writes on the
# tool spans that act (backend/agent.py); trend widgets sum them, unlike text metadata. Rows of three keep the
# charts narrow enough for date labels; counts are bars because the window always ends in an empty bucket,
# which a line chart draws as a drop to zero.
DASHBOARD_SECTIONS = [
    ("Compensation", [
        ("number", "Total vouchers", "vouchers", "Sum"),
        ("number", "Total voucher value (USD)", "voucher_value", "Sum"),
        ("number", "Total stopped by the guardrail", "vouchers_stopped", "Sum"),
        ("bar_chart", "Vouchers per day", "vouchers", "Sum"),
        ("bar_chart", "Average voucher value (USD)", "voucher_value", "Average"),
        ("bar_chart", "Stopped by the guardrail per day", "vouchers_stopped", "Sum"),
    ]),
    ("Traveler outcomes", [
        ("bar_chart", "Traveler messages", "trace_count", "Count"),
        ("bar_chart", "Rebookings", "rebookings", "Sum"),
        ("bar_chart", "Refunds", "refunds", "Sum"),
    ]),
]
QUALITY_SECTION = "Agent quality"
# Boolean evaluators as one percentage each: session-level scores are dated when the chat closed, so a
# per-day chart of them would pile up on the day traffic was generated. Tone and Tool errors tell no story here.
QUALITY_TITLES = {"On topic": "On topic", "agentic_session_success": "Action completion",
                  "Compensation Policy": "Compensation Policy"}


def ensure_dashboard(rest: GalileoREST, project_id: str | None, log_stream_id: str | None, dry_run: bool,
                     rebuild: bool = False) -> str:
    """The single trends view for the demo: compensation, traveler outcomes, and the evaluators enabled on
    the stream (evaluators enabled later, like Compensation Policy, need --rebuild-dashboard or a manual Add)."""
    if not (project_id and log_stream_id):
        return "would_create"
    base = f"/v2/projects/{project_id}/log_streams/{log_stream_id}/trends"
    dashboards = _rows(rest.request("GET", f"{base}/dashboards"), "dashboards")
    existing = next((d for d in dashboards if d.get("name") == DASHBOARD_NAME), None)
    if existing and not rebuild:
        return "exists (pass --rebuild-dashboard to lay it out again)"
    if dry_run:
        return "would_rebuild" if existing else "would_create"

    # A new stream gets its Default View on the first read. Without trends_dashboard_id that read returns
    # the favorite view, which is ours once it exists, so pick the default from the list.
    default = next((d for d in dashboards if d.get("is_default")), None) or rest.request("GET", base)
    settings = rest.request("GET", f"/v2/projects/{project_id}/log_streams/{log_stream_id}/metric_settings")
    evaluator_widgets = [
        {"type": "number", "name": QUALITY_TITLES[s["name"]], "metric": s["id"], "aggregation": "PercentageTrue"}
        for s in _rows(settings, "scorers") if s.get("name") in QUALITY_TITLES
    ]
    target = existing or rest.request("POST", f"{base}/dashboards/{default['id']}/duplicate",
                                      json={"name": DASHBOARD_NAME, "visibility": "project"})
    q = {"trends_dashboard_id": target["id"]}
    current = rest.request("GET", base, params=q)
    for section in current.get("sections") or []:
        rest.request("DELETE", f"{base}/sections/{section['id']}", params=q)
    for widget in current.get("widgets") or []:
        rest.request("DELETE", f"{base}/widgets/{widget['id']}", params=q)

    def add_section(name: str, widgets: list[dict[str, Any]]) -> None:
        section = rest.request("POST", f"{base}/sections", params=q, json={"name": name})
        for w in widgets:
            rest.request("POST", f"{base}/widgets", params=q, json={**w, "section_id": section["id"]})

    for name, widgets in DASHBOARD_SECTIONS:
        add_section(name, [{"type": t, "name": title, "metric": m, "aggregation": agg} for t, title, m, agg in widgets])
    if evaluator_widgets:
        add_section(QUALITY_SECTION, evaluator_widgets)
    rest.request("PUT", base, params=q, json={"relative_time": "last_7_days", "interval_mins": 1440})
    try:
        rest.request("POST", f"{base}/dashboards/{target['id']}/favorite")
    except RuntimeError:
        pass  # already a favorite
    return (f"{'rebuilt' if existing else 'created'}, {len(evaluator_widgets)} evaluator widgets"
            + ("" if evaluator_widgets else " (enable the evaluators first, then --rebuild-dashboard)"))


def guardrail_name(evaluator: str) -> str:
    return GUARDRAIL_NAME if evaluator == "list" else MODEL_GUARDRAIL_NAME


def ensure_guardrail(log_stream_id: str | None, values: list[str], enabled: bool, dry_run: bool,
                     evaluator: str = "list", scorer: str | None = None) -> str:
    """Create or update one guardrail and bind it. Turning one on turns the other off, so only one steers."""
    admin = AgentControlAdmin()
    name = guardrail_name(evaluator)
    definition = guardrail_definition(values, evaluator, scorer)
    if dry_run:
        exists = admin.find_control(name) is not None
        return f"{'would_update' if exists else 'would_create'}, binding would be {'on' if enabled else 'off'}"
    control_id, status = admin.upsert_control(name, definition)
    if log_stream_id is None:
        return f"{status}; not bound (no log stream id)"
    admin.bind(control_id, log_stream_id, enabled)
    note = ""
    if enabled:
        for other in GUARDRAIL_NAMES:
            if other != name and admin.guardrail_enabled(other, log_stream_id):
                found = admin.find_control(other) or {}
                admin.bind(found.get("id") or found.get("control_id"), log_stream_id, False)
                note += f"; turned '{other}' off"
    return f"{status}; bound to the stream, {'ON' if enabled else 'off'}{note}"


def ensure_guardrails(log_stream_id: str | None, values: list[str], on: bool, dry_run: bool,
                      evaluator: str = "luna", scorer: str | None = None) -> list[tuple[str, str, str]]:
    """Create both demo guardrails, the list one and the Eval-G1 one, so either can be switched on in the
    console. Only `evaluator`'s guardrail is turned on, and only when `on`. Returns (level, label, message);
    a missing Eval-G1 evaluator is a warning unless it was the one asked for."""
    wanted = ["list", "luna"] + ([evaluator] if evaluator not in ("list", "luna") else [])
    wanted.sort(key=lambda ev: ev == evaluator)  # the chosen one last, so turning it on turns the others off
    results = []
    for ev in wanted:
        how = f"list = {values}" if ev == "list" else f"{MODEL_EVALUATORS[ev]} evaluator"
        label = f"Guardrail '{guardrail_name(ev)}' ({how}, Steer)"
        try:
            results.append(("ok", label, ensure_guardrail(log_stream_id, values, on and ev == evaluator, dry_run,
                                                          ev, scorer if ev == evaluator else None)))
        except ValueError as e:
            if ev == evaluator or "not found" not in str(e):
                results.append(("fail", label, f"ValueError: {e}"))
            else:
                results.append(("warn", label, f"skipped, {e}. Register it with Eval Tuner, then run setup again."))
        except Exception as e:  # noqa: BLE001
            results.append(("fail", label, f"{type(e).__name__}: {e}"))
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=config.project_name())
    ap.add_argument("--stream", default=config.log_stream_name())
    ap.add_argument("--dry-run", action="store_true", help="look things up, change nothing")
    ap.add_argument("--guardrail", choices=["off", "on"], default="off")
    ap.add_argument("--values", default="weather", help="comma-separated disruption causes the guardrail blocks")
    ap.add_argument("--guardrail-evaluator", choices=["list", "llm", "luna"], default=GUARDRAIL_EVALUATOR,
                    help="list on disruption_cause, the voucher judge (llm), or the Luna Studio evaluator (luna)")
    ap.add_argument("--scorer", help=f"evaluator name for llm/luna (defaults {VOUCHER_JUDGE} / {LUNA_EVALUATOR})")
    ap.add_argument("--code-metric", action="store_true",
                    help=f"also create '{OUTCOME_METRIC}' (its code validation hangs on this stack; the "
                         "trends view counts outcomes from span metrics instead)")
    ap.add_argument("--only", default="metrics,annotation,guardrail,dashboard",
                    help="comma-separated subset of: metrics, annotation, guardrail, dashboard")
    ap.add_argument("--rebuild-dashboard", action="store_true",
                    help=f"lay out '{DASHBOARD_NAME}' again (picks up evaluators enabled since, drops manual edits)")
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",")}
    values = [v.strip() for v in args.values.split(",") if v.strip()]
    mode = "DRY RUN, nothing will change" if args.dry_run else "applying"
    print(f"Splunk Agent Observability setup for project '{args.project}', stream '{args.stream}' ({mode})")

    if not config.env("GALILEO_API_KEY"):
        fail("GALILEO_API_KEY is not set in .env; nothing to look up.")
        print("  Plan: project and stream; enable Tone, Action completion, Tool error; create On topic; annotation type '{ANNOTATION_NAME}'; guardrail '{GUARDRAIL_NAME}' "
              f"(list = {values}, binding {args.guardrail}).")
        return 1

    failures = 0
    project_id, status = ensure_project(args.project, args.dry_run)
    (ok if not status.startswith("error") else fail)(f"Project: {status}" + (f" ({project_id})" if project_id else ""))
    log_stream, log_stream_id, status = ensure_log_stream(project_id, args.stream, args.dry_run)
    (ok if not status.startswith("error") else fail)(f"Log stream: {status}" + (f" ({log_stream_id})" if log_stream_id else ""))
    if project_id is None and not args.dry_run:
        return 1

    if "metrics" in only:
        steps = [(ON_TOPIC_METRIC, ensure_on_topic)]
        if args.code_metric:
            steps.insert(0, (OUTCOME_METRIC, ensure_code_metric))
        if args.guardrail_evaluator == "llm":
            steps.append((VOUCHER_JUDGE, ensure_voucher_judge))
        for label, fn in steps:
            try:
                ok(f"Evaluator '{label}': {fn(args.dry_run)}")
            except Exception as e:  # noqa: BLE001
                failures += 1
                fail(f"Evaluator '{label}': {type(e).__name__}: {e}")
        result = enable_metrics(log_stream, args.dry_run)
        if result.get("error"):
            failures += 1
            fail(f"Enable metrics: {result['error']}")
        elif "would_enable" in result:
            ok(f"Metrics that would be enabled: {result['would_enable']}")
        else:
            ok(f"Metrics enabled: {[getattr(m, 'value', m) for m in result['enabled']]}")
            if result["skipped"]:
                warn(f"Skipped (not found on this stack): {result['skipped']}")

    if "annotation" in only:
        try:
            template_id, status = ensure_annotation_template(GalileoREST(), project_id, args.dry_run)
            ok(f"Annotation type '{ANNOTATION_NAME}' (thumbs up/down): {status}" + (f" ({template_id})" if template_id else ""))
        except Exception as e:  # noqa: BLE001
            failures += 1
            fail(f"Annotation type: {type(e).__name__}: {e}")
            warn("If this stack has no annotation API, create a Thumbs up/down annotation type by hand.")

    if "guardrail" in only:
        for level, label, message in ensure_guardrails(log_stream_id, values, args.guardrail == "on", args.dry_run,
                                                       args.guardrail_evaluator, args.scorer):
            failures += level == "fail"
            {"ok": ok, "warn": warn, "fail": fail}[level](f"{label}: {message}")

    if "dashboard" in only:
        try:
            ok(f"Trends view '{DASHBOARD_NAME}': "
               f"{ensure_dashboard(GalileoREST(), project_id, log_stream_id, args.dry_run, args.rebuild_dashboard)}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            fail(f"Trends view: {type(e).__name__}: {e}")

    if project_id and log_stream_id:
        print(f"\nOptional, to skip the id lookup at startup, add to .env:\n"
              f"  GALILEO_PROJECT_ID={project_id}\n  GALILEO_LOG_STREAM_ID={log_stream_id}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
