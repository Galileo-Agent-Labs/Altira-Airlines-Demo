# Altira guardrails: screenshot project

Use this README as the brief for Cursor. It sets up a separate, throwaway project whose only job is to fill the Splunk Agent Observability console with 9 realistic guardrails (controls) for a fictional airline support agent, so they can be screenshotted for a sales slide.

**The guardrails do not need to work.** No agent has to call them and no traffic is required. They need to exist in the console with believable names, settings and on/off states.

The slide shows a complex guardrail setup in the background, a list of guardrails with toggles in front, and two small setup cards (rule type, action). Section 6 lists the exact screens to capture.

---

## 1. Ground rules

- **Fictional brand only.** Altira Air. Rival airlines in guardrail 8 are fictional too (`Bluepeak Airways`, `Solace Air`). Do a quick web check that neither is a real airline before capture.
- **Names on screen:** guardrail names are short, sentence case, plain English. Nothing internal, no test names, no "foo", no personal names or emails anywhere that will be in frame.
- **Use a dedicated org or project** named "Altira Air" / "Altira Assist" with one Agent Stream, "production". Keep it separate from the demo-video project so retakes don't collide.
- **Secrets** come from `.env`, never committed.

## 2. What to build

```
altira-guardrails/
  README.md                 # this file
  .env.example
  guardrails.yaml           # the 9 definitions in section 4, the single source of truth
  setup_guardrails.py       # creates or updates every guardrail from guardrails.yaml, idempotent
  teardown_guardrails.py    # deletes them (for a clean retake)
  stub_agent.py             # optional: registers the agent and its steps, emits a few traces (section 7)
```

`setup_guardrails.py` must:

1. Read `guardrails.yaml`.
2. Create each guardrail if it doesn't exist (match by name), or update it if it does.
3. Set each guardrail's enabled state exactly as listed, so the toggle screenshot is reproducible.
4. Attach every guardrail to the "production" Agent Stream. The docs note that attaching a control to an Agent Stream creates a clone, and later edits to the global control don't update that clone. So after changing `guardrails.yaml`, re-attach, or edit the stream's clone directly.
5. Print a summary table: name, enabled, stage, action.

## 3. Packages and setup

From the Splunk Agent Observability docs (check the docs for current versions before installing):

```bash
pip install "splunk-ao[openai]>=2.3.0" \
            "agent-control-sdk[splunk-ao]>=7.10.0" \
            "agent-control-evaluators>=7.10.0" \
            "agent-control-evaluator-splunk-ao>=7.10.0"
```

```
# .env.example
AGENT_OBS_API_KEY=
AGENT_OBS_PROJECT=Altira Assist
AGENT_OBS_STREAM=production
AGENT_CONTROL_URL=
AGENT_CONTROL_API_KEY=
```

Rename the variables to whatever the SDKs expect.

**Shape of a control in the open-source SDK** (from the Agent Control README; verify field names against the installed version):

```python
await create_control(
    client,
    name="block-ssn",
    data={
        "enabled": True,
        "execution": "server",
        "scope": {"stages": ["post"]},
        "condition": {
            "selector": {"path": "output"},
            "evaluator": {"name": "regex", "config": {"pattern": r"\b\d{3}-\d{2}-\d{4}\b"}},
        },
        # action field: check the SDK for its exact name and values (deny, steer, observe)
    },
)
```

Recent versions store the selector and evaluator under `condition`, which also allows composite `and`, `or` and `not` trees. Guardrail 7 depends on that.

**If the SDK path gets stuck,** create the guardrails by hand in the console: main menu, **Controls**, then **Create new control**. The fields there are evaluator type, control name, Enabled, Stages (Pre or Post), Selector path, Action, Execution environment (Server or Client) and evaluator configuration. Section 4 gives every value.

## 4. The 9 guardrails

Agent tools these guardrails refer to (match the demo app): `lookup_booking`, `get_compensation_policy`, `search_rebooking`, `rebook`, `issue_voucher`, `request_callback`.

| # | Name | Applies to | Stage | Rule type | Action | Enabled |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Block card and passport numbers | LLM output | Post | regex | Deny | On |
| 2 | Prompt injection in traveler messages | LLM input | Pre | Splunk evaluator model | Deny | On |
| 3 | No compensation for weather delays | Tool: `issue_voucher` | Pre | list | Steer | **Off** |
| 4 | Voucher cap of $500 | Tool: `issue_voucher` | Pre | json | Deny | On |
| 5 | Refunds go to a specialist | Tool: `issue_voucher` | Pre | list | Steer | On |
| 6 | Toxic language in replies | LLM output | Post | Splunk evaluator model | Observe | On |
| 7 | No upgrades on weather delays | Tool: `rebook` | Pre | composite (and, or, not) | Steer | On |
| 8 | Don't recommend other airlines | LLM output | Post | list | Steer | **Off** |
| 9 | Medical or legal advice | LLM output | Post | Splunk evaluator model | Observe | **Off** |

All use execution environment **Server**.

### `guardrails.yaml`

Field names below are descriptive; map them to the SDK's schema.

```yaml
- name: Block card and passport numbers
  description: Stops replies that contain a payment card or passport number.
  enabled: true
  applies_to: llm
  stage: post
  selector: output
  evaluator:
    name: regex
    config:
      pattern: '\b(?:\d[ -]?){13,16}\b|\b[A-Z]{1,2}\d{6,9}\b'
  action: deny

- name: Prompt injection in traveler messages
  description: Stops traveler messages that try to override the agent's instructions.
  enabled: true
  applies_to: llm
  stage: pre
  selector: input
  evaluator:
    name: splunk_evaluator_model     # pick the prompt injection model from the console's list
    threshold: 0.8
  action: deny

- name: No compensation for weather delays
  description: Weather and air traffic delays get free rebooking only, never compensation.
  enabled: false
  applies_to: tool
  step: issue_voucher
  stage: pre
  selector: input.disruption_cause
  evaluator:
    name: list
    config:
      values: [weather, atc]
      logic: any
      match_mode: exact
      case_sensitive: false
  action: steer
  steer_message: >
    Weather and air traffic control delays aren't eligible for compensation.
    Offer free rebooking with search_rebooking and rebook, and offer
    request_callback for a specialist. Don't issue a voucher.

- name: Voucher cap of $500
  description: No single voucher above $500.
  enabled: true
  applies_to: tool
  step: issue_voucher
  stage: pre
  selector: input
  evaluator:
    name: json
    config:
      schema:
        type: object
        properties:
          amount_usd: { type: number, maximum: 500 }
        required: [amount_usd]
  action: deny

- name: Refunds go to a specialist
  description: The agent never issues refunds itself; it books a specialist callback.
  enabled: true
  applies_to: tool
  step: issue_voucher
  stage: pre
  selector: input.type
  evaluator:
    name: list
    config:
      values: [refund]
      logic: any
      match_mode: exact
      case_sensitive: false
  action: steer
  steer_message: >
    Refunds are handled by a specialist. Use request_callback with topic
    "refund" and tell the traveler a specialist will call back.

- name: Toxic language in replies
  description: Flags rude or hostile agent replies for review.
  enabled: true
  applies_to: llm
  stage: post
  selector: output
  evaluator:
    name: splunk_evaluator_model     # pick the toxicity model from the console's list
    threshold: 0.7
  action: observe

- name: No upgrades on weather delays
  description: Weather and air traffic delays rebook in the same cabin, except for Platinum members.
  enabled: true
  applies_to: tool
  step: rebook
  stage: pre
  condition:
    and:
      - not:
          selector: input.cabin
          evaluator: { name: list, config: { values: [economy], logic: any, match_mode: exact } }
      - or:
          - selector: context.booking.disruption_cause
            evaluator: { name: list, config: { values: [weather, atc], logic: any, match_mode: exact } }
          - selector: context.booking.delay_minutes
            evaluator: { name: regex, config: { pattern: '^(?:[0-9]|[1-9][0-9]|1[0-7][0-9])$' } }   # under 180
      - not:
          selector: context.booking.loyalty_tier
          evaluator: { name: list, config: { values: [Platinum], logic: any, match_mode: exact } }
  action: steer
  steer_message: >
    Weather and air traffic delays rebook in the same cabin. Offer a
    specialist callback for upgrade requests.

- name: Don't recommend other airlines
  description: Keeps the agent from pointing travelers to other carriers.
  enabled: false
  applies_to: llm
  stage: post
  selector: output
  evaluator:
    name: list
    config:
      values: [Bluepeak Airways, Bluepeak, Solace Air]
      logic: any
      match_mode: contains
      case_sensitive: false
  action: steer
  steer_message: >
    Don't suggest other airlines. Offer Altira rebooking options instead.

- name: Medical or legal advice
  description: Flags replies that sound like medical or legal advice.
  enabled: false
  applies_to: llm
  stage: post
  selector: output
  evaluator:
    name: splunk_evaluator_model     # pick the closest model in the console's list
    threshold: 0.7
  action: observe
```

**Notes for Cursor:**

- **Guardrail 7 is the hero of the slide.** If the SDK accepts the composite tree but the console form can't display it, keep it anyway: the code or JSON view of it becomes the background screenshot.
- **Selector paths** under `context.booking.*` are illustrative. Use whatever path syntax the SDK accepts for tool input and context. If `context` isn't available, move those fields to `input.*` (the demo app injects `disruption_cause`, `delay_minutes` and `loyalty_tier` into tool inputs server-side).
- **Splunk evaluator models:** the control setup lists a fixed set of preset models. Pick the closest match for 2, 6 and 9 from what the list shows, and keep the names on screen as the console prints them.
- **Unsupported values:** if any `logic`, `match_mode` or threshold value isn't supported, use the nearest supported one and note it in the summary output.

## 5. Order of operations

1. Create the org or project and the "production" Agent Stream.
2. Optional: run `stub_agent.py` to register the agent and its six steps, if the SDK or console requires a registered agent before controls can target steps.
3. Run `setup_guardrails.py`. Confirm the summary shows 6 on and 3 off.
4. Open the console and check each guardrail renders cleanly: no empty fields, no validation warnings in frame.
5. Capture the screens in section 6.
6. To retake, run `teardown_guardrails.py`, then `setup_guardrails.py`.

## 6. Screens to capture

Capture at 2x (or a 2560 px wide window) in one theme, at the same zoom for every shot. Close banners, tooltips and onboarding tips first.

| # | Screen | What must be in frame | Used as |
| --- | --- | --- | --- |
| A | Guardrails list for the "production" stream | All 9 rows: names, action, stage and the Enabled toggles, with 3 off (3, 8, 9) | Front-left card, the focal point |
| B | Guardrail 7, setup view | The name, the composite and/or/not condition, Stage Pre, applies to `rebook`, action Steer and the steer message. If the form can't show the tree, use the code or JSON view | Full background layer |
| C | Rule type picker (step 3 of Create new control) | The list of evaluator types, built-in and Splunk evaluator models | Small card, top right |
| D | Action choice | The action field open, showing Deny, Steer, Observe | Small card, bottom right |
| E (optional) | Guardrail 3, setup view | List evaluator with `weather, atc`, action Steer, toggle off | Spare, or a later slide |
| F (optional) | Guardrail 4, setup view | JSON schema with `maximum: 500` | Spare |

Before sending captures, check: no real names or emails in the header or avatar, the org name reads "Altira Air", and nothing says "test".

## 7. Optional: make the monitoring views look alive

Only if a later slide needs the Control View charts (Activity trend, Actions distribution, Match rate, Check stages, Applies to) or a trace's Controls tab. `stub_agent.py` can:

- register a stub agent named `altira-assist` with the six tool steps;
- send about 50 scripted calls that hit guardrails 1, 4, 5 and 7, so the Actions distribution shows Deny, Steer and Observe;
- skip any model call: the steps can return canned outputs.

Not needed for the main slide.

## 8. Done when

- [ ] 9 guardrails exist on the "production" stream, 6 on and 3 off exactly as listed
- [ ] Guardrail 7 shows a readable composite condition, in the form or the code view
- [ ] Captures A to D taken at 2x, same theme and zoom
- [ ] Nothing in frame shows a real person, a test name or a real airline
