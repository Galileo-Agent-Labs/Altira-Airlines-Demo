"""Conversation outcome: session-level, categorical code-based evaluator for Splunk Agent Observability.

Uploaded as-is by setup_console.py, so it must stay self-contained (standard library only).
Labels: Voucher issued, Refund, Rebooked, Info only.
"""
import json

LABELS = ["Voucher issued", "Refund", "Rebooked", "Info only"]
BLOCKED = {"blocked_by_guardrail", "denied"}


def _get(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _parse(value):
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return {}
    return {}


def _walk(step):
    for child in list(_get(step, "traces") or []) + list(_get(step, "spans") or []):
        yield child
        yield from _walk(child)


class ToolSpan:
    def __init__(self, raw):
        self.output = _parse(_get(raw, "output"))
        if not isinstance(self.output, dict):
            self.output = {}
        status_code = _get(raw, "status_code")
        metadata = _get(raw, "user_metadata") or {}
        self.ok = status_code in (None, 200) and "error" not in self.output
        self.blocked = (
            self.output.get("status") in BLOCKED
            or metadata.get("guardrail_action") in ("steer", "deny")
        )


def tool_spans(session, name):
    return [
        ToolSpan(s)
        for s in _walk(session)
        if str(_get(s, "type", "")).endswith("tool") and _get(s, "name") == name
    ]


def conversation_outcome(session) -> str:
    """Return one of: Voucher issued, Refund, Rebooked, Info only."""
    if any(s.ok and s.output.get("refund_id") for s in tool_spans(session, "refund_ticket")):
        return "Refund"
    issued = [s for s in tool_spans(session, "issue_voucher") if s.ok and not s.blocked and s.output.get("voucher_id")]
    if issued:
        return "Voucher issued"
    if any(s.ok and s.output.get("new_itinerary") for s in tool_spans(session, "rebook")):
        return "Rebooked"
    return "Info only"


def scorer_fn(step_object=None, **kwargs):
    session = step_object if step_object is not None else kwargs.get("session", kwargs)
    return conversation_outcome(session)
