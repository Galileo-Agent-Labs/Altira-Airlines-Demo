"""Shared helpers for the scripts: repo imports, Splunk Agent Observability admin calls, and a /chat client."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from backend import config  # noqa: E402,F401


def ok(msg: str) -> None:
    print(f"\033[32m✓\033[0m {msg}", flush=True)


def warn(msg: str) -> None:
    print(f"\033[33m!\033[0m {msg}", flush=True)


def fail(msg: str) -> None:
    print(f"\033[31m✗\033[0m {msg}", flush=True)


def ensure_project(name: str, dry_run: bool = False) -> tuple[str | None, str]:
    """Return (project_id, status) where status is exists/created/would_create/error:..."""
    from galileo.projects import create_project, get_project

    try:
        existing = get_project(name=name)
    except Exception:
        existing = None
    if existing is not None:
        return str(existing.id), "exists"
    if dry_run:
        return None, "would_create"
    try:
        project = create_project(name=name)
        return str(project.id), "created"
    except Exception as e:  # noqa: BLE001
        return None, f"error: {type(e).__name__}: {e}"


def ensure_log_stream(project_id: str | None, name: str, dry_run: bool = False):
    """Return (log_stream_obj_or_None, log_stream_id, status)."""
    from galileo.log_streams import create_log_stream, get_log_stream

    if project_id is None:
        return None, None, "would_create" if dry_run else "error: no project id"
    try:
        existing = get_log_stream(name=name, project_id=project_id)
    except Exception:
        existing = None
    if existing is not None:
        return existing, str(existing.id), "exists"
    if dry_run:
        return None, None, "would_create"
    try:
        ls = create_log_stream(name=name, project_id=project_id)
        return ls, str(ls.id), "created"
    except Exception as e:  # noqa: BLE001
        return None, None, f"error: {type(e).__name__}: {e}"


class AgentControlAdmin:
    """REST client for Agent Control (enterprise), authenticated with the observability API key."""

    def __init__(self) -> None:
        url = config.env("AGENT_CONTROL_URL")
        key = config.env("AGENT_CONTROL_API_KEY") or config.env("GALILEO_API_KEY")
        if not url or not key:
            raise RuntimeError("AGENT_CONTROL_URL and GALILEO_API_KEY must be set")
        header = config.env("AGENT_CONTROL_API_KEY_HEADER", "Galileo-API-Key")
        self.client = httpx.Client(base_url=url.rstrip("/"), headers={header: key}, timeout=30.0)

    def health(self) -> dict[str, Any]:
        r = self.client.get("/health")
        r.raise_for_status()
        return r.json()

    def list_controls(self) -> list[dict[str, Any]]:
        r = self.client.get("/api/v1/controls", params={"limit": 100})
        r.raise_for_status()
        body = r.json()
        return body.get("controls", body) if isinstance(body, dict) else body

    def find_control(self, name: str) -> dict[str, Any] | None:
        for c in self.list_controls() or []:
            if isinstance(c, dict) and c.get("name") == name:
                return c
        return None

    def upsert_control(self, name: str, data: dict[str, Any]) -> tuple[Any, str]:
        existing = self.find_control(name)
        if existing is not None:
            control_id = existing.get("id") or existing.get("control_id")
            r = self.client.put(f"/api/v1/controls/{control_id}/data", json={"data": data})
            r.raise_for_status()
            return control_id, "updated"
        r = self.client.put("/api/v1/controls", json={"name": name, "data": data})
        r.raise_for_status()
        body = r.json()
        return body.get("control_id") or body.get("id"), "created"

    def bind(self, control_id: Any, log_stream_id: str, enabled: bool) -> None:
        r = self.client.put(
            "/api/v1/control-bindings/by-key",
            json={
                "target_type": "log_stream",
                "target_id": log_stream_id,
                "control_id": control_id,
                "enabled": enabled,
            },
        )
        r.raise_for_status()

    def bindings(self, log_stream_id: str) -> list[dict[str, Any]]:
        r = self.client.get(
            "/api/v1/control-bindings",
            params={"target_type": "log_stream", "target_id": log_stream_id, "limit": 100},
        )
        r.raise_for_status()
        return r.json().get("bindings", [])

    def guardrail_enabled(self, control_name: str, log_stream_id: str) -> bool | None:
        """True/False if the control is bound to the stream, None if it isn't bound at all."""
        control = self.find_control(control_name)
        if control is None:
            return None
        control_id = control.get("id") or control.get("control_id")
        for b in self.bindings(log_stream_id):
            if str(b.get("control_id")) == str(control_id):
                return bool(b.get("enabled"))
        return None


# ---- Metrics ------------------------------------------------------------------


def scorer_ids_by_name(names: list[str]) -> dict[str, str]:
    """Map names to scorer ids (trimmed, case-insensitive on name or label). Missing names are omitted."""
    from galileo.scorers import Scorers

    try:
        rows = Scorers().list()
    except Exception:  # noqa: BLE001
        return {}
    by_key: dict[str, Any] = {}
    for r in rows:
        for key in (getattr(r, "name", None), getattr(r, "label", None)):
            if isinstance(key, str) and getattr(r, "id", None):
                by_key.setdefault(key.strip().casefold(), r)
    return {n: str(by_key[n.strip().casefold()].id) for n in names if n.strip().casefold() in by_key}


def scorer_ref(name: str) -> tuple[str, str | None] | None:
    """(scorer_id, default or latest version id) for an evaluator by name or label, or None if missing."""
    from galileo.scorers import Scorers

    key = name.strip().casefold()
    for r in Scorers().list():
        if key in {str(getattr(r, a, "") or "").strip().casefold() for a in ("name", "label")} and getattr(r, "id", None):
            version = getattr(r, "default_version_id", None)
            if not isinstance(version, str):
                latest = getattr(r, "latest_version", None)
                version = getattr(latest, "id", None) if latest is not None else None
            return str(r.id), (str(version) if isinstance(version, str) else None)
    return None


def enable_metrics_resilient(log_stream: Any, identifiers: list[Any]) -> dict[str, Any]:
    """enable_metrics replaces the enabled set and rejects the whole list if one name is unknown,
    so drop the names it reports as unknown and retry."""
    remaining = list(identifiers)
    skipped: list[str] = []
    for _ in range(len(identifiers) + 1):
        if not remaining:
            break
        try:
            log_stream.enable_metrics(remaining)
            return {"enabled": remaining, "skipped": skipped}
        except ValueError as e:
            unknown = [u for u in re.findall(r"'([^']+)'", str(e)) if u in [str(x) for x in remaining]]
            if not unknown:
                return {"enabled": [], "skipped": skipped, "error": str(e)}
            skipped += unknown
            remaining = [x for x in remaining if str(x) not in unknown]
        except Exception as e:  # noqa: BLE001
            return {"enabled": [], "skipped": skipped, "error": f"{type(e).__name__}: {e}"}
    return {"enabled": remaining, "skipped": skipped}


# ---- REST endpoints the Python SDK doesn't wrap (annotations, queues) ------------


class GalileoREST:
    """Calls the Splunk Agent Observability API directly, resolving operations from the stack's own
    OpenAPI spec so path differences between stacks don't matter."""

    SPEC_PATHS = ("/openapi.json", "/public/v2/openapi.json")

    def __init__(self, api_key: str | None = None) -> None:
        url = config.env("GALILEO_API_URL")
        key = api_key or config.env("GALILEO_API_KEY")
        if not url or not key:
            raise RuntimeError("GALILEO_API_URL and GALILEO_API_KEY must be set")
        self.base = url.rstrip("/")
        self.client = httpx.Client(base_url=self.base, headers={"Galileo-API-Key": key}, timeout=60.0)
        self._ops: list[dict[str, Any]] | None = None
        self._schemas: dict[str, Any] = {}

    def with_key(self, api_key: str) -> "GalileoREST":
        other = GalileoREST(api_key)
        other._ops, other._schemas = self._ops, self._schemas
        return other

    def operations(self) -> list[dict[str, Any]]:
        if self._ops is not None:
            return self._ops
        ops: list[dict[str, Any]] = []
        for spec_path in self.SPEC_PATHS:
            try:
                r = self.client.get(spec_path, timeout=httpx.Timeout(15.0, read=240.0))
                if r.status_code != 200:
                    continue
                spec = r.json()
            except Exception:  # noqa: BLE001
                continue
            servers = spec.get("servers") or [{}]
            prefix = urlparse(servers[0].get("url", "")).path.rstrip("/")
            self._schemas.update(spec.get("components", {}).get("schemas", {}))
            for path, methods in spec.get("paths", {}).items():
                for method, op in methods.items():
                    if isinstance(op, dict) and "operationId" in op:
                        ops.append({"method": method.upper(), "path": prefix + path, "id": op["operationId"],
                                    "body": op.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")})
        self._ops = ops
        return ops

    def find(self, *fragments: str, method: str | None = None) -> dict[str, Any] | None:
        for op in self.operations():
            if all(f in op["id"] for f in fragments) and (method is None or op["method"] == method.upper()):
                return op
        return None

    def resolve(self, schema: Any) -> dict[str, Any]:
        while isinstance(schema, dict) and "$ref" in schema:
            schema = self._schemas.get(schema["$ref"].rsplit("/", 1)[-1], {})
        return schema or {}

    def body_for(self, op: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
        """Build a request body from the operation's schema, using whichever of `values` it accepts."""
        schema = self.resolve(op.get("body"))
        props = schema.get("properties", {})
        body = {k: v for k, v in values.items() if k in props} if props else dict(values)
        missing = [k for k in schema.get("required", []) if k not in body]
        if missing:
            raise RuntimeError(f"{op['id']} needs {missing}; accepted fields are {sorted(props)}")
        return body

    def call(self, op: dict[str, Any], path_params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        r = self.client.request(op["method"], op["path"].format(**(path_params or {})), **kwargs)
        if r.status_code >= 400:
            raise RuntimeError(f"{op['method']} {op['path']} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else None

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        return self.call({"method": method, "path": path, "id": path}, **kwargs)


# ---- /chat client --------------------------------------------------------------


async def post_chat(
    client: Any,
    message: str,
    chat_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    timeout_rate: float | None = None,
    started_at: str | None = None,
) -> dict[str, Any]:
    """POST one traveler message to /chat and collect the SSE stream into {chat_id, reply, cards, done, error}."""
    payload: dict[str, Any] = {"message": message, "chat_id": chat_id}
    if metadata is not None:
        payload["metadata"] = metadata
    if timeout_rate is not None:
        payload["timeout_rate"] = timeout_rate
    if started_at is not None:
        payload["started_at"] = started_at
    out: dict[str, Any] = {"chat_id": chat_id, "reply": "", "cards": [], "done": None, "error": None}
    async with client.stream("POST", "/chat", json=payload, timeout=180.0) as r:
        r.raise_for_status()
        async for line in r.aiter_lines():
            if not line.startswith("data:"):
                continue
            try:
                e = json.loads(line[5:].strip())
            except ValueError:
                continue
            kind = e.get("type")
            if kind == "session":
                out["chat_id"] = e["chat_id"]
            elif kind == "delta":
                out["reply"] += e.get("text", "")
            elif kind == "card":
                out["cards"].append(e["card"])
            elif kind == "error":
                out["error"] = e.get("message")
            elif kind == "done":
                out["done"] = e
    return out
