"""Guardrail around issue_voucher, using Agent Control server-based controls.

The control itself (deny list on disruption_cause, action Steer) lives in
Splunk Agent Observability and is defined once in scripts/setup_console.py.
This module only marks where it is evaluated: a tool step named
`issue_voucher`, stage pre, whose input carries the disruption cause the
server read from the booking record.

If Agent Control is disabled or not initialised, vouchers are issued unguarded.
"""
from __future__ import annotations

import contextvars
import json
import os
import threading
from dataclasses import dataclass, field
from typing import Any, Literal

from backend import config

STEP_NAME = "issue_voucher"

_lock = threading.Lock()
_details: dict[str, Any] = {}


def _say(msg: str) -> None:
    print(f"[agent_control] {msg}", flush=True)


def enabled() -> bool:
    return config.env_bool("AGENT_CONTROL_ENABLED", True) and bool(config.env("AGENT_CONTROL_URL"))


def status() -> dict[str, Any]:
    return dict(_details) or {"status": "not_initialized"}


def is_initialized() -> bool:
    return _details.get("status") == "initialized"


def init_agent_control(project_id: str | None = None, log_stream_id: str | None = None) -> dict[str, Any]:
    """Initialise the SDK against the log stream (enterprise mode). Idempotent; never raises."""
    global _details
    if is_initialized() and (log_stream_id is None or _details.get("target_id") == log_stream_id):
        return status()
    if not enabled():
        _details = {"status": "disabled"}
        return status()

    with _lock:
        try:
            import agent_control
        except ImportError as e:
            _details = {"status": "sdk_missing", "error": str(e)}
            return status()

        if log_stream_id is None:
            from backend import observability

            project_id, log_stream_id = observability.resolve_ids()
        if not log_stream_id:
            _details = {"status": "no_log_stream_id"}
            _say("could not resolve the log stream id; guardrail inactive")
            return status()

        api_key = config.env("AGENT_CONTROL_API_KEY") or config.env("GALILEO_API_KEY")
        os.environ["AGENT_CONTROL_API_KEY"] = api_key or ""
        header = config.env("AGENT_CONTROL_API_KEY_HEADER", "Galileo-API-Key")
        os.environ["AGENT_CONTROL_API_KEY_HEADER"] = header
        if project_id:
            os.environ.setdefault("GALILEO_PROJECT_ID", project_id)

        mode = (config.env("AGENT_CONTROL_MODE", "enterprise") or "enterprise").lower()
        kwargs: dict[str, Any] = dict(
            agent_name=config.env("AGENT_CONTROL_AGENT_NAME", "altira-assist"),
            agent_description="Altira Assist, the Altira Air support agent",
            server_url=config.env("AGENT_CONTROL_URL"),
            api_key=api_key,
            observability_enabled=True,
            policy_refresh_interval_seconds=int(config.env_float("AGENT_CONTROL_REFRESH_INTERVAL_SECONDS", 5)),
        )
        if mode != "oss":
            kwargs.update(
                api_key_header=header,
                target_type=config.env("AGENT_CONTROL_TARGET_TYPE", "log_stream"),
                target_id=log_stream_id,
                runtime_auth_mode=config.env("AGENT_CONTROL_RUNTIME_AUTH_MODE", "jwt"),
                observability_sink_name="registered",
            )
        try:
            agent_control.init(**kwargs)
        except Exception as e:  # noqa: BLE001
            _details = {"status": "init_failed", "error": f"{type(e).__name__}: {e}"}
            _say(f"init failed: {_details['error']}")
            return status()

        _details = {
            "status": "initialized",
            "mode": mode,
            "target_id": log_stream_id,
            "project_id": project_id,
            "registered_steps": [s.get("name") for s in agent_control.get_registered_steps()],
        }
        _say(f"initialized ({mode}, log_stream:{log_stream_id})")
        return status()


async def shutdown() -> None:
    if not is_initialized():
        return
    try:
        import agent_control

        await agent_control.ashutdown()
    except Exception:
        pass


@dataclass
class GuardResult:
    action: Literal["allow", "steer", "deny"]
    output: dict[str, Any] | None = None
    message: str | None = None
    control_name: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


BOOKING_FACTS = ("confirmation_code", "delay_minutes", "disruption_cause")
VOUCHER_FIELDS = ("amount_usd", "reason", "type")


def policy_check(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The Input/Output pair the Eval-G1 voucher evaluator scores and was trained on:
    the booking facts as input, the voucher the agent wants to issue as output."""
    p = {**payload, "amount_usd": float(payload["amount_usd"]), "delay_minutes": int(payload["delay_minutes"] or 0)}
    return {"input": {k: p[k] for k in BOOKING_FACTS}, "output": {k: p[k] for k in VOUCHER_FIELDS}}


async def _issue_voucher_step(
    confirmation_code: str,
    amount_usd: float,
    type: str,
    reason: str,
    disruption_cause: str,
    delay_minutes: int,
    policy_check: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from backend import tools

    return tools.create_voucher(confirmation_code, amount_usd, type, reason)


# A `name` attribute makes Agent Control evaluate this as a tool step, with the
# keyword arguments above as its input (selector paths `input.disruption_cause`
# for the list guardrail, `input.policy_check` for the Eval-G1 one).
_issue_voucher_step.name = STEP_NAME  # type: ignore[attr-defined]

CHECK_STEP_NAME = "voucher_check"
_pending_voucher: contextvars.ContextVar[str] = contextvars.ContextVar("pending_voucher", default="")


def policy_check_text(payload: dict[str, Any]) -> dict[str, str]:
    """policy_check as the exact JSON texts the Eval-G1 evaluator was trained on."""
    return {k: json.dumps(v, ensure_ascii=False, sort_keys=True, default=str) for k, v in policy_check(payload).items()}


async def voucher_check(booking_facts: str) -> str:
    """An LLM-type step for controls set up on LLM steps at stage post: input is the booking facts,
    output is the voucher the agent wants to issue. Nothing is issued here."""
    return _pending_voucher.get()


try:
    from agent_control import ControlSteerError, ControlViolationError, control

    _guarded_step = control(step_name=STEP_NAME)(_issue_voucher_step)
    _guarded_check = control(step_name=CHECK_STEP_NAME)(voucher_check)
except ImportError:  # SDK not installed: issue unguarded
    ControlSteerError = ControlViolationError = None  # type: ignore[assignment,misc]
    _guarded_step = _issue_voucher_step
    _guarded_check = voucher_check


async def guarded_issue(payload: dict[str, Any]) -> GuardResult:
    """Run the voucher_check step and the issue_voucher controls, then issue the voucher if allowed."""
    initialized = is_initialized()
    step = _guarded_step if initialized else _issue_voucher_step
    try:
        if initialized:
            texts = policy_check_text(payload)
            token = _pending_voucher.set(texts["output"])
            try:
                await _guarded_check(texts["input"])
            finally:
                _pending_voucher.reset(token)
        return GuardResult("allow", output=await step(**payload, policy_check=policy_check(payload)))
    except Exception as e:  # noqa: BLE001
        if ControlSteerError is not None and isinstance(e, ControlSteerError):
            return GuardResult(
                "steer",
                message=e.steering_context,
                control_name=e.control_name,
                metadata=dict(e.metadata or {}),
            )
        if ControlViolationError is not None and isinstance(e, ControlViolationError):
            return GuardResult("deny", message=e.message, control_name=e.control_name, metadata=dict(e.metadata or {}))
        if isinstance(e, RuntimeError) and "control" in str(e).lower():
            # Agent Control fails closed when a control check errors.
            return GuardResult("deny", message="Voucher system unavailable", control_name="control_error")
        raise
