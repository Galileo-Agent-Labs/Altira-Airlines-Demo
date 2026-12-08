"""Thin wrapper over the OpenAI chat completions API.

Uses the un-instrumented OpenAI client on purpose: model calls are hand-logged
as spans in observability.py so each one appears exactly once, with token counts.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from typing import Any

from openai import AsyncOpenAI, BadRequestError, OpenAI

from backend import config

# Parameters a model rejected once; they are dropped on later calls to it.
_UNSUPPORTED: dict[str, set[str]] = {}
_LOCK = threading.Lock()
_OPTIONAL_PARAMS = ("temperature", "seed", "parallel_tool_calls", "reasoning_effort")

_async_client: AsyncOpenAI | None = None
_sync_client: OpenAI | None = None


def async_client() -> AsyncOpenAI:
    global _async_client
    if _async_client is None:
        _async_client = AsyncOpenAI(max_retries=3, timeout=60)
    return _async_client


def reset_async_client() -> None:
    """Call before each new event loop (asyncio.run); the client's connections are bound to the old loop."""
    global _async_client
    _async_client = None


def sync_client() -> OpenAI:
    global _sync_client
    if _sync_client is None:
        _sync_client = OpenAI(max_retries=3, timeout=60)
    return _sync_client


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    by_model: dict[str, list[int]] = field(default_factory=dict)

    def add(self, model: str, usage: Any) -> None:
        inp = int(getattr(usage, "prompt_tokens", 0) or 0)
        out = int(getattr(usage, "completion_tokens", 0) or 0)
        self.input_tokens += inp
        self.output_tokens += out
        self.calls += 1
        row = self.by_model.setdefault(model, [0, 0])
        row[0] += inp
        row[1] += out

    def cost_usd(self) -> float | None:
        prices = model_prices()
        total = 0.0
        for model, (inp, out) in self.by_model.items():
            price = prices.get(model) or prices.get(_base_model(model))
            if price is None:
                return None
            total += inp / 1e6 * price[0] + out / 1e6 * price[1]
        return total


def _base_model(model: str) -> str:
    return re.sub(r"-\d{4}-\d{2}-\d{2}$", "", model)


def model_prices() -> dict[str, tuple[float, float]]:
    """Parse MODEL_PRICES, e.g. `gpt-6-luna=0.05/0.40,gpt-4.1-mini=0.40/1.60` (USD per 1M in/out tokens)."""
    prices: dict[str, tuple[float, float]] = {}
    for item in (config.env("MODEL_PRICES", "") or "").split(","):
        if "=" not in item:
            continue
        name, pair = item.split("=", 1)
        try:
            inp, out = pair.split("/")
            prices[name.strip()] = (float(inp), float(out))
        except ValueError:
            continue
    return prices


def _rejected_param(err: BadRequestError) -> str | None:
    text = str(err).lower()
    for param in _OPTIONAL_PARAMS:
        if param in text and any(w in text for w in ("unsupported", "not supported", "does not support", "unrecognized")):
            return param
    return None


def _prepare(model: str, kwargs: dict[str, Any]) -> dict[str, Any]:
    # Reasoning models only accept function tools on chat completions with reasoning_effort "none".
    kwargs = {"reasoning_effort": config.model_reasoning_effort(), **kwargs}
    dropped = _UNSUPPORTED.get(model, set())
    return {k: v for k, v in kwargs.items() if k not in dropped and v is not None}


def unsupported_params(model: str) -> list[str]:
    return sorted(_UNSUPPORTED.get(model, set()))


async def achat(model: str, messages: list[dict], usage: Usage | None = None, **kwargs: Any):
    for _ in range(len(_OPTIONAL_PARAMS) + 1):
        try:
            resp = await async_client().chat.completions.create(
                model=model, messages=messages, **_prepare(model, kwargs)
            )
            if usage is not None and resp.usage is not None:
                usage.add(resp.model or model, resp.usage)
            return resp
        except BadRequestError as err:
            param = _rejected_param(err)
            if param is None:
                raise
            # Concurrent calls can hit the same rejection; each one retries without the param.
            with _LOCK:
                _UNSUPPORTED.setdefault(model, set()).add(param)
    raise RuntimeError(f"model {model} rejected every optional parameter")


def chat(model: str, messages: list[dict], usage: Usage | None = None, **kwargs: Any):
    for _ in range(len(_OPTIONAL_PARAMS) + 1):
        try:
            resp = sync_client().chat.completions.create(
                model=model, messages=messages, **_prepare(model, kwargs)
            )
            if usage is not None and resp.usage is not None:
                usage.add(resp.model or model, resp.usage)
            return resp
        except BadRequestError as err:
            param = _rejected_param(err)
            if param is None:
                raise
            with _LOCK:
                _UNSUPPORTED.setdefault(model, set()).add(param)
    raise RuntimeError(f"model {model} rejected every optional parameter")
