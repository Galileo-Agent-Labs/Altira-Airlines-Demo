"""Run the API with the rule-based fake model, for UI rehearsal without an OpenAI key.

Usage: .venv/bin/python tests/fake_server.py [--guardrail]   (port 8000)
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "scripts")]
os.environ["OBSERVABILITY_ENABLED"] = "false"
os.environ["AGENT_CONTROL_ENABLED"] = "false"
os.environ["REBOOKING_TIMEOUT_RATE"] = "0"

import uvicorn  # noqa: E402

import fake_llm  # noqa: E402
from backend import llm  # noqa: E402

llm.achat = fake_llm.achat
if "--guardrail" in sys.argv:
    import _local_guardrail  # noqa: E402

    _local_guardrail.install(["weather", "atc"])

from backend.app import app  # noqa: E402

uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
