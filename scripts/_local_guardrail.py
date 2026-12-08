"""Evaluate the guardrail definition from setup_console.py in-process, without a server.

For tuning the steer path with only an OpenAI key. The acceptance run
(`preflight.py --expect after`) uses the real control in the console.
"""
from __future__ import annotations

from dataclasses import dataclass

from agent_control import ControlSteerError
from agent_control_engine.core import ControlEngine
from agent_control_models import EvaluationRequest, Step
from agent_control_models.controls import ControlDefinition

from backend import controls
from setup_console import GUARDRAIL_NAME, guardrail_definition


@dataclass
class _Item:
    id: int
    name: str
    control: ControlDefinition


def install(values: list[str] | tuple[str, ...] = ("weather", "atc")) -> None:
    item = _Item(1, GUARDRAIL_NAME, ControlDefinition(**guardrail_definition(values)))
    engine = ControlEngine([item])

    async def local_step(**payload):
        step = Step(type="tool", name=controls.STEP_NAME, input=payload, output=None)
        res = await engine.process(EvaluationRequest(agent_name="altira-assist", step=step, stage="pre"))
        if not res.is_safe and res.matches:
            m = res.matches[0]
            raise ControlSteerError(
                control_name=m.control_name,
                message="matched",
                steering_context=m.steering_context.message if m.steering_context else None,
            )
        return await controls._issue_voucher_step(**payload)

    controls._guarded_step = local_step
    controls.is_initialized = lambda: True
