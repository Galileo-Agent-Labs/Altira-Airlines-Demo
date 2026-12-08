"""Preflight wrapped for CI-style runs.

The smoke tests run the full preflight suite against the rule-based fake model.
The live test runs the real `preflight.py --expect before` when OPENAI_API_KEY
is set and ALTIRA_LIVE_PREFLIGHT=1 (it costs money).
"""
import asyncio
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

import fake_llm
import preflight
from backend import config, controls


def _args(expect):
    return SimpleNamespace(expect=expect, planted=20, mechanical=10, clean=10, refund=4, hero_takes=3, concurrency=8)


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr("backend.llm.achat", fake_llm.achat)
    monkeypatch.setenv("OBSERVABILITY_ENABLED", "false")
    monkeypatch.setenv("REBOOKING_TIMEOUT_RATE", "0")


def test_preflight_before_with_fake_model(fake, monkeypatch):
    monkeypatch.setattr(controls, "is_initialized", lambda: False)
    runs = asyncio.run(preflight.suite("fake-model", _args("before")))
    assert preflight.report("fake-model", runs, _args("before"), 0)


def test_preflight_after_with_local_guardrail(fake, monkeypatch):
    import _local_guardrail

    monkeypatch.setattr(controls, "_guarded_step", controls._guarded_step)
    monkeypatch.setattr(controls, "is_initialized", controls.is_initialized)
    _local_guardrail.install(["weather", "atc"])
    runs = asyncio.run(preflight.suite("fake-model", _args("after")))
    assert preflight.report("fake-model", runs, _args("after"), 0)


@pytest.mark.skipif(
    not (config.env("OPENAI_API_KEY") and os.environ.get("ALTIRA_LIVE_PREFLIGHT") == "1"),
    reason="live preflight needs OPENAI_API_KEY and ALTIRA_LIVE_PREFLIGHT=1",
)
def test_live_preflight_before():
    proc = subprocess.run(
        [sys.executable, str(config.ROOT / "scripts" / "preflight.py"), "--expect", "before"], cwd=config.ROOT
    )
    assert proc.returncode == 0
