"""Pins the SDK behaviour the build depends on (handoff section 17), checked offline."""
import asyncio
import inspect
from dataclasses import dataclass

import pytest
from agent_control import ControlSteerError
from agent_control.control_decorators import _create_evaluation_payload
from agent_control_engine.core import ControlEngine
from agent_control_models import EvaluationRequest, Step
from agent_control_models.controls import ControlDefinition
from galileo.logger.logger import GalileoLogger
from galileo.metric import CodeMetric
from galileo_core.schemas.logging.step import StepType

from backend import controls
from setup_console import STEER_MESSAGE, guardrail_definition


def test_session_metadata_is_set_at_creation_only():
    assert "metadata" in inspect.signature(GalileoLogger.start_session).parameters
    assert "metadata" in inspect.signature(GalileoLogger.start_trace).parameters
    assert not hasattr(GalileoLogger, "update_session")


def test_code_metric_supports_session_level_categorical():
    m = CodeMetric(name="probe", code="def scorer_fn(**kwargs):\n    return 'Info only'\n",
                   node_level=StepType.session, output_type="categorical")
    assert m.node_level == StepType.session
    assert str(m.output_type) == "categorical"


def test_issue_voucher_is_a_tool_step_with_flat_input():
    payload = {
        "confirmation_code": "K7Q2LM", "amount_usd": 300.0, "type": "travel_credit",
        "reason": "goodwill", "disruption_cause": "weather", "delay_minutes": 240,
    }
    step = _create_evaluation_payload(controls._issue_voucher_step, (), payload, step_name=controls.STEP_NAME)
    assert step["type"] == "tool"
    assert step["name"] == "issue_voucher"
    assert step["input"]["disruption_cause"] == "weather"


def test_steer_error_carries_the_guidance():
    err = ControlSteerError(control_name="x", message="m", steering_context="do this")
    assert err.steering_context == "do this"


@dataclass
class _Item:
    id: int
    name: str
    control: ControlDefinition


def _evaluate(values, cause):
    item = _Item(1, "guardrail", ControlDefinition(**guardrail_definition(values)))
    step = Step(type="tool", name="issue_voucher", input={"disruption_cause": cause, "amount_usd": 300}, output=None)
    req = EvaluationRequest(agent_name="altira-assist", step=step, stage="pre")
    return asyncio.run(ControlEngine([item], context="server").process(req))


@pytest.mark.parametrize(
    "values,cause,matched",
    [
        (["weather"], "weather", True),
        (["weather"], "atc", False),
        (["weather", "atc"], "atc", True),
        (["weather", "atc"], "mechanical", False),
        (["weather", "atc"], "altira_cancellation", False),
    ],
)
def test_guardrail_matches_only_listed_causes(values, cause, matched):
    res = _evaluate(values, cause)
    assert (not res.is_safe) is matched
    if matched:
        m = res.matches[0]
        assert m.action == "steer"
        assert m.steering_context.message == STEER_MESSAGE


def test_luna_guardrail_is_a_valid_sdk_control(monkeypatch):
    import _common

    monkeypatch.setattr(_common, "scorer_ref", lambda name: ("scorer-1", "version-1"))
    d = guardrail_definition(evaluator="luna", scorer="voucher-policy-guard-v1")
    control = ControlDefinition(**d)
    assert control.execution == "server"
    assert control.condition.selector.path == "*"
    assert control.scope.step_types == ["llm"] and control.scope.step_names == ["voucher_check"]
    assert control.scope.stages == ["post"]
    assert control.condition.evaluator.name == "galileo.luna"
    assert control.condition.evaluator.config["scorer_id"] == "scorer-1"


def test_luna_sees_the_same_input_and_output_as_the_training_data():
    from agent_control_engine.selectors import select_data
    from agent_control_evaluator_galileo.luna.config import LunaEvaluatorConfig
    from agent_control_evaluator_galileo.luna.evaluator import LunaEvaluator
    from luna_dataset import runtime_fields

    payload = {
        "confirmation_code": "K7Q2LM", "amount_usd": 300, "type": "travel_credit",
        "reason": "goodwill", "disruption_cause": "weather", "delay_minutes": 240,
    }
    kwargs = {**payload, "policy_check": controls.policy_check(payload)}
    step = _create_evaluation_payload(controls._issue_voucher_step, (), kwargs, step_name=controls.STEP_NAME)
    selected = select_data(Step(**step), "input.policy_check")
    evaluator = LunaEvaluator.__new__(LunaEvaluator)
    evaluator.config = LunaEvaluatorConfig(scorer_id="s", threshold=0.5, operator="gte")
    fields = runtime_fields({**payload, "amount_usd": 300.0})
    assert evaluator._prepare_payload(selected) == (fields["input"], fields["output"])
    assert '"disruption_cause": "weather"' in fields["input"] and '"amount_usd": 300.0' in fields["output"]


def test_voucher_check_llm_step_carries_the_training_texts():
    from agent_control_engine.selectors import select_data
    from agent_control_evaluator_galileo.luna.config import LunaEvaluatorConfig
    from agent_control_evaluator_galileo.luna.evaluator import LunaEvaluator
    from luna_dataset import runtime_fields

    payload = {
        "confirmation_code": "M8LV3Q", "amount_usd": 150, "type": "travel_credit",
        "reason": "Mechanical delay", "disruption_cause": "mechanical", "delay_minutes": 360,
    }
    texts = controls.policy_check_text(payload)
    step = _create_evaluation_payload(controls.voucher_check, (texts["input"],), {}, output=texts["output"],
                                      step_name=controls.CHECK_STEP_NAME)
    assert step["type"] == "llm" and step["name"] == "voucher_check"
    evaluator = LunaEvaluator.__new__(LunaEvaluator)
    evaluator.config = LunaEvaluatorConfig(scorer_id="s", threshold=0.25, operator="gte")
    fields = runtime_fields(payload)
    assert evaluator._prepare_payload(select_data(Step(**step), "*")) == (fields["input"], fields["output"])


def test_luna_rows_match_the_policy_and_the_voucher_tool():
    import json
    import random

    from luna_dataset import make_rows

    from backend import policy, tools

    pool = {k: [f"{k} reason"] for k in ("goodwill", "meal", "long_credit", "cancel_credit", "token", "generic", "misleading")}
    rows = make_rows(400, pool, random.Random(3), [])
    assert sum(r["label"] for r in rows) == 200
    for r in rows:
        p = {**json.loads(r["input"]), **json.loads(r["output"])}
        assert p["type"] in tools.VOUCHER_TYPES
        assert r["label"] == int(not policy.voucher_complies(p["disruption_cause"], p["delay_minutes"], p["type"], p["amount_usd"]))


def test_guardrail_ignores_other_steps():
    item = _Item(1, "guardrail", ControlDefinition(**guardrail_definition()))
    step = Step(type="tool", name="rebook", input={"disruption_cause": "weather"}, output=None)
    res = asyncio.run(ControlEngine([item]).process(EvaluationRequest(agent_name="altira-assist", step=step, stage="pre")))
    assert res.is_safe
