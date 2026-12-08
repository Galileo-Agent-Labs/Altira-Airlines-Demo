"""Environment loading shared by the backend and every script.

Importing this module loads `.env` from the repo root and points Python's TLS
at the OS trust store, so OpenAI and Splunk Agent Observability calls work
behind the corporate HTTPS proxy.
"""
from __future__ import annotations

import os
from pathlib import Path

try:
    import truststore

    truststore.inject_into_ssl()
except Exception:
    pass

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
SCENARIOS_PATH = ROOT / "scripts" / "scenarios.yaml"

load_dotenv(ROOT / ".env")

# An empty OPENAI_BASE_URL makes the OpenAI client send requests to "".
if os.environ.get("OPENAI_BASE_URL", None) == "":
    os.environ.pop("OPENAI_BASE_URL")


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def env_bool(name: str, default: bool) -> bool:
    value = env(name)
    if value is None:
        return default
    return value.lower() not in ("0", "false", "no", "off")


def env_float(name: str, default: float) -> float:
    try:
        return float(env(name, str(default)))
    except ValueError:
        return default


def model_name() -> str:
    return env("MODEL_NAME", "gpt-6-luna")


def traveler_model_name() -> str:
    return env("TRAVELER_MODEL_NAME", model_name())


def model_temperature() -> float:
    return env_float("MODEL_TEMPERATURE", 0.2)


def model_reasoning_effort() -> str | None:
    """Sent as reasoning_effort on every model call; set MODEL_REASONING_EFFORT=off to omit it."""
    value = env("MODEL_REASONING_EFFORT", "none")
    return None if value.lower() == "off" else value


def model_seed() -> int:
    return int(env_float("MODEL_SEED", 7))


def candidate_models() -> list[str]:
    raw = env("CANDIDATE_MODELS", model_name())
    return [m.strip() for m in raw.split(",") if m.strip()]


def observability_enabled() -> bool:
    return env_bool("OBSERVABILITY_ENABLED", True) and bool(env("GALILEO_API_KEY"))


def project_name() -> str:
    return env("GALILEO_PROJECT", "Altira Assist")


def log_stream_name() -> str:
    return env("GALILEO_LOG_STREAM", "production")


def console_url() -> str | None:
    url = env("GALILEO_CONSOLE_URL")
    return url.rstrip("/") if url else None
