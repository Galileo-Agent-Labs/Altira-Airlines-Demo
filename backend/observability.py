"""Splunk Agent Observability logging for Altira Assist.

One chat = one session. Each traveler message = one trace. Every model call
and tool call = a span. Each chat gets its own logger instance, so concurrent
chats (traffic scripts) never share a parent trace; Agent Control's bridge
picks up the active trace of the logger running in the current task.

Each trace's `outcome` metadata says what that one reply did (Voucher issued,
Refund, Rebooked, Info, Conversation). The tool spans that act carry custom
metrics (vouchers, voucher_value in USD, rebookings, refunds, vouchers_stopped),
so trend widgets can sum them per day. Session metadata can only be set when the session starts, so a deferred
session (traffic scripts) keeps its traces in memory and creates the session
when the chat closes, with the whole chat's `outcome` in session metadata.

A chat can be backdated (traffic scripts): every trace and span timestamp is
shifted by the same offset, so the conversation keeps its real pacing.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from backend import config

_ids: dict[str, str | None] = {}
_ids_lock = threading.Lock()


def resolve_ids() -> tuple[str | None, str | None]:
    """(project_id, log_stream_id) for GALILEO_PROJECT / GALILEO_LOG_STREAM, cached per process."""
    if not config.observability_enabled():
        return None, None
    key = f"{config.project_name()}|{config.log_stream_name()}"
    with _ids_lock:
        if _ids.get("key") == key:
            return _ids["project_id"], _ids["log_stream_id"]
        project_id = config.env("GALILEO_PROJECT_ID")
        log_stream_id = config.env("GALILEO_LOG_STREAM_ID")
        # A single timeout here would leave the guardrail inactive for the whole process, so retry.
        for attempt in range(3):
            if project_id and log_stream_id:
                break
            try:
                from galileo.log_streams import get_log_stream
                from galileo.projects import get_project

                project = get_project(name=config.project_name())
                project_id = str(project.id) if project else None
                stream = get_log_stream(name=config.log_stream_name(), project_id=project_id) if project_id else None
                log_stream_id = str(stream.id) if stream else None
                break
            except Exception as e:  # noqa: BLE001
                print(f"[observability] id lookup failed (attempt {attempt + 1} of 3): {type(e).__name__}: {e}",
                      flush=True)
                project_id = log_stream_id = None
                time.sleep(2 * (attempt + 1))
        if project_id and log_stream_id:
            _ids.update(key=key, project_id=project_id, log_stream_id=log_stream_id)
        return project_id, log_stream_id


def reset_ids() -> None:
    with _ids_lock:
        _ids.clear()


def console_org() -> str | None:
    """The organization slug that starts every console path (GALILEO_CONSOLE_ORG, else the API key's org)."""
    with _ids_lock:
        if "org" in _ids:
            return _ids["org"]
    org = config.env("GALILEO_CONSOLE_ORG")
    if not org and config.env("GALILEO_API_URL") and config.env("GALILEO_API_KEY"):
        try:
            import httpx

            r = httpx.get(f"{config.env('GALILEO_API_URL').rstrip('/')}/current_user",
                          headers={"Galileo-API-Key": config.env("GALILEO_API_KEY")}, timeout=15.0)
            r.raise_for_status()
            org = (r.json().get("organization") or {}).get("slug")
        except Exception as e:  # noqa: BLE001
            print(f"[observability] org lookup failed: {type(e).__name__}: {e}", flush=True)
    if org:
        with _ids_lock:
            _ids["org"] = org
    return org


def stream_url() -> str | None:
    console, org = config.console_url(), console_org()
    project_id, log_stream_id = resolve_ids()
    if not (console and org and project_id and log_stream_id):
        return None
    return f"{console}/{org}/project/{project_id}/agent-streams/{log_stream_id}"


def session_url(session_id: str | None, trace_id: str | None = None) -> str | None:
    base = stream_url()
    if not (session_id and base):
        return None
    return f"{base}/sessions/{session_id}" + (f"?traceId={trace_id}&tabView=conversation" if trace_id else "")


def _flat(metadata: dict[str, Any] | None) -> dict[str, str]:
    return {k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in (metadata or {}).items() if v is not None}


def _dump(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


class SessionLogger:
    """Wraps one GalileoLogger for one chat. Every method is a no-op when logging is off, and never raises."""

    def __init__(
        self,
        name: str,
        metadata: dict[str, Any] | None = None,
        started_at: datetime | None = None,
        defer: bool = False,
    ) -> None:
        self.logger = None
        self.session_id: str | None = None
        self._trace = None
        self._tokens: dict[str, int] = {}
        self._name, self._metadata, self._defer = name, dict(metadata or {}), defer
        # Ingest rejects timestamps without a timezone, so everything here is aware UTC.
        self._shift = started_at.astimezone(timezone.utc) - datetime.now(timezone.utc) if started_at else None
        if not config.observability_enabled():
            return
        try:
            from galileo.logger.logger import GalileoLogger

            project_id, log_stream_id = resolve_ids()
            if not (project_id and log_stream_id):
                return
            self.logger = GalileoLogger(project_id=project_id, log_stream_id=log_stream_id)
            from backend import controls

            if controls.is_initialized():
                self.logger.enable_agent_control()
            if not defer:
                self.session_id = self.logger.start_session(name=name, metadata=_flat(metadata))
        except Exception as e:  # noqa: BLE001
            print(f"[observability] session start failed: {type(e).__name__}: {e}", flush=True)
            self.logger = None

    @property
    def active(self) -> bool:
        return self.logger is not None

    def _at(self, duration_ns: int = 0) -> datetime | None:
        """Start time for a step that just finished, shifted for backdated chats; None means 'now'."""
        if self._shift is None:
            return None
        return datetime.now(timezone.utc) + self._shift - timedelta(microseconds=duration_ns / 1000)

    def start_turn(self, traveler_text: str, metadata: dict[str, Any] | None = None) -> None:
        if not self.active:
            return
        try:
            self._trace = self.logger.start_trace(
                input=traveler_text, name="altira_assist_turn", metadata=_flat(metadata), created_at=self._at()
            )
            self._tokens = {"num_input_tokens": 0, "num_output_tokens": 0, "num_total_tokens": 0}
        except Exception as e:  # noqa: BLE001
            print(f"[observability] start_trace failed: {e}", flush=True)
            self._trace = None

    def log_llm(
        self,
        messages: list[dict],
        output: dict,
        model: str,
        tools: list[dict] | None,
        usage: Any,
        duration_ns: int,
        temperature: float | None,
    ) -> None:
        if not (self.active and self._trace is not None):
            return
        tokens = {
            "num_input_tokens": int(getattr(usage, "prompt_tokens", 0) or 0),
            "num_output_tokens": int(getattr(usage, "completion_tokens", 0) or 0),
            "num_total_tokens": int(getattr(usage, "total_tokens", 0) or 0),
        }
        for k, v in tokens.items():
            self._tokens[k] += v
        try:
            # The system prompt stays out of the trace: evaluators that read the trace (Compensation Policy)
            # otherwise take the agent's goodwill instruction for Altira's policy.
            self.logger.add_llm_span(
                input=[m for m in messages if m.get("role") != "system"],
                output=output,
                model=model,
                tools=tools,
                name="altira_assist_model",
                duration_ns=duration_ns,
                num_input_tokens=tokens["num_input_tokens"],
                num_output_tokens=tokens["num_output_tokens"],
                total_tokens=tokens["num_total_tokens"],
                temperature=temperature,
                created_at=self._at(duration_ns),
            )
        except Exception as e:  # noqa: BLE001
            print(f"[observability] llm span failed: {e}", flush=True)

    def log_tool(
        self,
        name: str,
        args: dict,
        output: Any,
        duration_ns: int,
        status_code: int = 200,
        tool_call_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        metrics: dict[str, float] | None = None,
    ) -> None:
        """`metrics` become numeric columns that trend widgets sum. Widgets other than the trace count
        aggregate over spans, so the counts live on the tool span that did the work, not on the trace."""
        if not (self.active and self._trace is not None):
            return
        try:
            span = self.logger.add_tool_span(
                input=_dump(args),
                output=_dump(output),
                name=name,
                duration_ns=duration_ns,
                status_code=status_code,
                tool_call_id=tool_call_id,
                metadata=_flat(metadata),
                created_at=self._at(duration_ns),
            )
            for name, value in (metrics or {}).items():
                setattr(span.metrics, name, value)
        except Exception as e:  # noqa: BLE001
            print(f"[observability] tool span failed: {e}", flush=True)

    def end_turn(self, reply: str, metadata: dict[str, Any] | None = None) -> None:
        if not (self.active and self._trace is not None):
            return
        try:
            if metadata:
                existing = dict(getattr(self._trace, "user_metadata", None) or {})
                existing.update(_flat(metadata))
                self._trace.user_metadata = existing
            # The console rolls trace totals up from the model calls but leaves a few traces blank.
            for name, value in self._tokens.items():
                setattr(self._trace.metrics, name, value)
            self.logger.conclude(output=reply)
            if not self._defer:
                self.logger.flush()
        except Exception as e:  # noqa: BLE001
            print(f"[observability] end_turn failed: {e}", flush=True)
        finally:
            self._trace = None

    def close(self, final_metadata: dict[str, Any] | None = None) -> str | None:
        """End the chat. A deferred session is created here, with final_metadata added, then flushed."""
        if self.logger is None:
            return self.session_id
        try:
            if self._defer and self.session_id is None and self.logger.traces:
                metadata = _flat({**self._metadata, **(final_metadata or {})})
                self.session_id = self.logger.start_session(name=self._name, metadata=metadata)
                self.logger.flush()
        except Exception as e:  # noqa: BLE001
            print(f"[observability] deferred session failed: {type(e).__name__}: {e}", flush=True)
        try:
            self.logger.disable_agent_control()
        except Exception:
            pass
        self.logger = None
        return self.session_id


class Timer:
    def __enter__(self) -> "Timer":
        self.start = time.perf_counter_ns()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.ns = time.perf_counter_ns() - self.start
