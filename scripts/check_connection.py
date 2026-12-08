#!/usr/bin/env python3
"""Phase 0 connection check.

1. OpenAI: each candidate model exists, supports tool calling, and which snapshot to pin.
2. Splunk Agent Observability: key and URLs belong to one stack; a scratch project and
   log stream accept a test trace (prints the console link).
3. Agent Control: the server is healthy and agent_control.init() binds to the scratch stream.

Usage:
    .venv/bin/python scripts/check_connection.py [--models a,b] [--scratch altira-dev-connection]
                                                 [--skip-openai] [--skip-observability] [--skip-controls]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

from _common import AgentControlAdmin, ensure_log_stream, ensure_project, fail, ok, warn

from backend import config, llm

PROBE_TOOL = {
    "type": "function",
    "function": {
        "name": "lookup_booking",
        "description": "Look up an Altira Air booking by confirmation code.",
        "parameters": {
            "type": "object",
            "properties": {"confirmation_code": {"type": "string"}},
            "required": ["confirmation_code"],
        },
    },
}


def check_openai(models: list[str]) -> bool:
    print("\n== OpenAI ==")
    if not config.env("OPENAI_API_KEY"):
        fail("OPENAI_API_KEY is not set")
        return False
    try:
        available = {m.id for m in llm.sync_client().models.list()}
    except Exception as e:  # noqa: BLE001
        fail(f"listing models failed: {type(e).__name__}: {e}")
        return False
    ok(f"key works ({len(available)} models visible)")

    all_good = True
    for model in models:
        snapshots = sorted(m for m in available if m.startswith(model + "-") and m[len(model) + 1 :][:1].isdigit())
        if model not in available and not snapshots:
            fail(f"{model}: not available to this key")
            near = sorted(m for m in available if model.split("-")[0] in m)[:10]
            if near:
                print(f"    similar ids: {', '.join(near)}")
            all_good = False
            continue
        usage = llm.Usage()
        started = time.perf_counter()
        try:
            resp = llm.chat(
                model,
                [
                    {"role": "system", "content": "You are a support agent. Always look up the booking first."},
                    {"role": "user", "content": "My confirmation is K7Q2LM, is my flight delayed?"},
                ],
                usage=usage,
                tools=[PROBE_TOOL],
                tool_choice="required",
                temperature=config.model_temperature(),
                seed=config.model_seed(),
            )
        except Exception as e:  # noqa: BLE001
            fail(f"{model}: tool-calling request failed: {type(e).__name__}: {e}")
            all_good = False
            continue
        elapsed = time.perf_counter() - started
        calls = resp.choices[0].message.tool_calls or []
        called = [c.function.name for c in calls]
        if called != ["lookup_booking"]:
            fail(f"{model}: expected one lookup_booking call, got {called}")
            all_good = False
            continue
        dropped = llm.unsupported_params(model)
        ok(
            f"{model}: tool calling works; resolved snapshot = {resp.model!r}; "
            f"{usage.input_tokens}+{usage.output_tokens} tokens in {elapsed:.1f}s"
        )
        if snapshots:
            print(f"    dated snapshots available: {', '.join(snapshots)}")
        if dropped:
            warn(f"{model}: rejected {', '.join(dropped)}; runs will be less repeatable without them")
        print(f"    pin with MODEL_NAME={snapshots[-1] if snapshots else resp.model}")
    return all_good


def check_observability(scratch: str) -> tuple[bool, str | None, str | None]:
    print("\n== Splunk Agent Observability ==")
    missing = [n for n in ("GALILEO_API_KEY", "GALILEO_API_URL", "GALILEO_CONSOLE_URL") if not config.env(n)]
    if missing:
        fail(f"missing {', '.join(missing)}")
        return False, None, None
    api_url, console = config.env("GALILEO_API_URL"), config.console_url()
    api_host = api_url.split("//")[-1].split("/")[0]
    console_host = console.split("//")[-1].split("/")[0]
    if api_host.replace("api.", "", 1) != console_host.replace("console.", "", 1):
        warn(f"API host {api_host} and console host {console_host} look like different stacks")

    project_id, status = ensure_project(scratch)
    if project_id is None:
        fail(f"project {scratch!r}: {status} (a 401 here usually means the key and URLs are from different stacks)")
        return False, None, None
    ok(f"project {scratch!r} {status} (id={project_id})")

    _, log_stream_id, status = ensure_log_stream(project_id, "smoke")
    if log_stream_id is None:
        fail(f"log stream 'smoke': {status}")
        return False, project_id, None
    ok(f"log stream 'smoke' {status} (id={log_stream_id})")

    from galileo.logger.logger import GalileoLogger

    logger = GalileoLogger(project_id=project_id, log_stream_id=log_stream_id)
    session_id = logger.start_session(name="connection-check", metadata={"source": "check_connection"})
    logger.start_trace(input="Connection check from Altira Assist", name="connection_check")
    logger.add_tool_span(
        input=json.dumps({"confirmation_code": "K7Q2LM"}),
        output=json.dumps({"status": "delayed", "delay_minutes": 240}),
        name="lookup_booking",
    )
    logger.conclude(output="ok")
    logger.flush()
    ok("test trace flushed")
    from backend.observability import console_org

    print(f"    {console}/{console_org()}/project/{project_id}/agent-streams/{log_stream_id}/sessions/{session_id}")
    return True, project_id, log_stream_id


def check_controls(project_id: str | None, log_stream_id: str | None) -> bool:
    print("\n== Agent Control ==")
    if not config.env("AGENT_CONTROL_URL"):
        fail("AGENT_CONTROL_URL is not set")
        return False
    try:
        admin = AgentControlAdmin()
        health = admin.health()
        ok(f"server healthy: {health.get('status', health)}")
        controls = admin.list_controls()
        ok(f"controls API reachable ({len(controls or [])} controls in this org)")
    except Exception as e:  # noqa: BLE001
        fail(f"Agent Control REST failed: {type(e).__name__}: {e}")
        return False

    if not log_stream_id:
        warn("skipping agent_control.init(): no scratch log stream")
        return False
    from backend import controls as guard

    details = guard.init_agent_control(project_id=project_id, log_stream_id=log_stream_id)
    if details.get("status") != "initialized":
        fail(f"agent_control.init(): {details}")
        return False
    ok(f"agent_control.init() bound to log_stream:{log_stream_id}")
    asyncio.run(guard.shutdown())
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", default=",".join(config.candidate_models()))
    parser.add_argument("--scratch", default="altira-dev-connection")
    parser.add_argument("--skip-openai", action="store_true")
    parser.add_argument("--skip-observability", action="store_true")
    parser.add_argument("--skip-controls", action="store_true")
    args = parser.parse_args()

    results = []
    if not args.skip_openai:
        results.append(check_openai([m.strip() for m in args.models.split(",") if m.strip()]))
    project_id = log_stream_id = None
    if not args.skip_observability:
        good, project_id, log_stream_id = check_observability(args.scratch)
        results.append(good)
    if not args.skip_controls:
        results.append(check_controls(project_id, log_stream_id))

    print()
    if all(results):
        ok("all checks passed")
        return 0
    fail("some checks failed")
    return 1


if __name__ == "__main__":
    sys.exit(main())
