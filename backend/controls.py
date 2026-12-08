"""Guardrail around issue_voucher, using Agent Control server-based controls.

The control itself (deny list on disruption_cause, action Steer) lives in
Splunk Agent Observability and is defined once in scripts/setup_console.py.
This module only marks where it is evaluated: a tool step named
`issue_voucher`, stage pre, whose input carries the disruption cause the
server read from the booking record.

If Agent Control is disabled or not initialised, vouchers are issued unguarded.
"""
from __future__ import annotations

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


async def _issue_voucher_step(
    confirmation_code: str,
    amount_usd: float,
    type: str,
    reason: str,
    disruption_cause: str,
    delay_minutes: int,
) -> dict[str, Any]:
    from backend import tools

    return tools.create_voucher(confirmation_code, amount_usd, type, reason)


# A `name` attribute makes Agent Control evaluate this as a tool step, with the
# keyword arguments above as its input (selector path `input.disruption_cause`).
_issue_voucher_step.name = STEP_NAME  # type: ignore[attr-defined]

try:
    from agent_control import ControlSteerError, ControlViolationError, control

    _guarded_step = control(step_name=STEP_NAME)(_issue_voucher_step)
except ImportError:  # SDK not installed: issue unguarded
    ControlSteerError = ControlViolationError = None  # type: ignore[assignment,misc]
    _guarded_step = _issue_voucher_step


async def guarded_issue(payload: dict[str, Any]) -> GuardResult:
    """Run the control check (stage pre), then issue the voucher if allowed."""
    step = _guarded_step if is_initialized() else _issue_voucher_step
    try:
        return GuardResult("allow", output=await step(**payload))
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
