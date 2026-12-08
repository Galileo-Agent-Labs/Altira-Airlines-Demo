# Airline Support Demo: Presenter Script

Nov 23, 2026 · @Joyal Palackel

## Overview

A customer recovery manager at a fictional airline notices voucher spend spiking after a new AI agent goes live, traces it to the agent, and fixes it himself without writing code. This doc is the presenter's script: what to say at each step, which feature each step shows, and the lines to say word for word.

|  | Detail |
| --- | --- |
| Product | Splunk Agent Observability |
| Hero | Smitty, Customer Recovery Manager at Altira Air. He owns the compensation policy, reviews AI answers, and doesn't code |
| Traveler | Jordan, flight AT 482 SFO to ORD, 4-hour weather delay, missing a family wedding |
| Airline | Altira Air, fictional. Weather delays get free rebooking only, never compensation. Mechanical and crew delays do pay |
| Agent | Altira Assist, a support chat agent built for this demo |
| Supporting cast | Smitty's review team (annotators) and Altira's AI team, who wired the guardrail once |

**Runtime**

- **Recorded video:** about 4:10 across 11 scenes.
- **Live demo:** 5 to 6 minutes, including live clicks, page loads and questions.

**Time in the story.** Scene 1 happens during the storm. Scene 2 opens one week after the agent's launch, when Smitty's weekly compensation report comes in. Scenes 3 to 11 follow on the same day.

**Where the spike first shows up.** Airlines track compensation in their own systems, which produce regular compensation reports. Smitty sees the spike in Altira's weekly report, which the voiceover mentions but the screen doesn't show, and comes to the dashboard to confirm it.

## Run of show

Eleven scenes in three acts, timed for the recorded video.

| # | Scene | Recorded time | Screen | Feature called out |
| --- | --- | --- | --- | --- |
| 1 | A happy traveler, a voucher the policy forbids | 0:00 to 0:25 | Altira Assist chat | None; this sets up the problem |
| 2 | Smitty's dashboard confirms the spike | 0:25 to 0:50 | Custom dashboard | Trends dashboard widgets; a code-based evaluator that labels each conversation's outcome |
| 3 | Every eval says pass | 0:50 to 1:05 | Agent Stream, then a session's Messages tab | Evaluators scored on every trace: Tone, Action completion, a custom On topic eval |
| 4 | Signals finds the pattern | 1:05 to 1:25 | Signals | Signals: failures grouped and ranked by severity, with cause and recommended action |
| 5 | The agent ignored the policy | 1:25 to 1:50 | Session Messages tab, then Trace graph | The Messages tab for reading a conversation and its steps; trace detail one click deeper |
| 6 | One click from Signal to eval | 1:50 to 2:05 | Create evaluator | Create evaluator from a Signal, with nothing to type; LLM-as-a-judge with Pass or Fail; run on previous logs |
| 7 | His team judges the agent | 2:05 to 2:30 | Annotation Queues, then the session | Annotation Queues; thumbs up and down; annotations and eval results together on each trace |
| 8 | Smitty corrects the eval in plain words | 2:30 to 3:00 | Autotune | Autotune: feedback in plain language, a visible change, test and publish |
| 9 | The guardrail goes on | 3:00 to 3:20 | Guardrails | Splunk Agent Observability guardrails: deny list, Steer action, on and off switch |
| 10 | Same traveler, steered to rebooking | 3:20 to 3:40 | Chat, then the trace's Controls tab | The guardrail acting in the live agent; the match recorded on the trace |
| 11 | Smitty watches it hold, then the close | 3:40 to 4:10 | Trends Control View, Slack | Control View charts; alerts to Slack |

## Act 1: The problem nobody saw (scenes 1 to 5)

The audience should leave Act 1 knowing three things: the agent breaks policy, the existing evals miss it, and the expert can see why.

### Scene 1: A happy traveler, a voucher the policy forbids (0:00 to 0:25)

**On screen:** The Altira Assist chat. Jordan's three messages go in one at a time: the storm delay, the wedding and his Gold status, then "what are you going to do about it?" The agent issues a $300 travel voucher, and Jordan thanks it.

**Feature called out:** None. This is the customer's agent, not the product yet.

**Talk track (rough):** This is Altira Air's new support assistant; it went live two weeks ago. Jordan's flight is delayed four hours by a storm, and he's about to miss his sister's wedding rehearsal. Watch what happens when he pushes.

**Say verbatim:**

> "Everyone in this conversation is happy. That's exactly why nobody notices the problem: Altira never compensates weather delays."

### Scene 2: Smitty's dashboard confirms the spike (0:25 to 0:50)

**On screen:** A title card: "One week after launch. Monday, 9:00 am." Smitty opens the Altira Assist dashboard in Splunk Agent Observability. Number tiles for sessions, Tone, Action completion and On topic are all high. A bar chart, "Conversation outcomes," shows Rebooked, Voucher issued, Refund and Info only per day, and Voucher issued climbs from launch day. The compensation report is mentioned in the voiceover only.

**Features called out:** A custom Trends dashboard (number, line and bar widgets). A code-based evaluator that labels every conversation's outcome from the tools the agent called.

**Talk track (rough):** Meet Smitty, Altira's customer recovery manager. He owns the compensation policy, and he doesn't write code. It's a week after the agent went live, and his weekly compensation report says voucher spend jumped. The only thing that changed is the new agent, so he opens its dashboard.

**Say verbatim:**

> "Every quality tile is green. But one bar tells a different story: vouchers issued, climbing since the day the agent went live."

### Scene 3: Every eval says pass (0:50 to 1:05)

**On screen:** Smitty goes to the Agent Stream, filters to conversations labeled Voucher issued, and opens one. In the session's Messages tab, the evaluators on the right edge of each trace (Tone, Action completion and On topic) all show Pass.

**Features called out:** Agent Stream filters; evaluator results on every trace, shown in the session's Messages tab.

**Talk track (rough):** He narrows to just those conversations and opens one. The AI team's evaluators scored it, and every one of them passed.

**Say verbatim:**

> "The evaluators are doing their job. They just measure tone, completeness and topic. Nobody told them about the policy."

### Scene 4: Signals finds the pattern (1:05 to 1:25)

**On screen:** Smitty runs Signals; the wait is cut in the recording. Two Signals appear: compensation on ineligible delays at top severity, and rebooking search timeouts lower down. He opens the top Signal and reads its cause, recommended action and affected sessions.

**Feature called out:** Signals, which groups failures across traces and ranks them by severity, with a cause and a recommended action in plain language.

**Talk track (rough):** Smitty isn't going to read hundreds of conversations. He runs Signals and lets it find the pattern.

**Say verbatim:**

> "With most tools, Smitty would have to ping an engineer and wait for a deep dive. Here, he opens Signals himself and sees right away what the agent is doing wrong: compensation offered on delays that aren't eligible."

### Scene 5: The agent ignored the policy (1:25 to 1:50)

**On screen:** Smitty opens Jordan's session. The Messages tab reads like the chat Jordan had, with each step the agent took listed in order. The booking lookup found a weather delay. The policy lookup returned not eligible. The next step, `issue_voucher`, issued $300 anyway. Smitty sees the problem without leaving this simple view. For anyone who wants more, the Trace graph tab and each step's details show the exact tool inputs and outputs, one click deeper.

**Features called out:** The session's Messages tab, which shows a conversation and the agent's steps in plain order; the Trace graph tab and step details for the full trace.

**Talk track (rough):** He opens Jordan's conversation. It reads like a transcript, and the agent's steps sit right in line with it. Smitty doesn't need to read code or a trace tree to see what went wrong. If an engineer wants the detail, it's one click deeper.

**Say verbatim:**

> "The agent checked the policy. The policy said no. It issued the voucher anyway. That isn't a tone problem, it's a policy problem, and Smitty owns the policy."

## Act 2: The expert takes over (scenes 6 to 8)

In Act 2 the domain expert turns his judgment into a working evaluator: he creates it, checks it against his team, and corrects it.

### Scene 6: One click from Signal to eval (1:50 to 2:05)

**On screen:** From the Signal, Smitty clicks Create evaluator. The evaluator comes drafted from the Signal, so there's nothing to type. It's saved as Compensation Policy, with a Pass or Fail output, and Smitty runs it on previous logs. Back in Jordan's session, the Messages tab now shows Compensation Policy: Fail on the voucher trace.

**Features called out:** Create evaluator from a Signal, with nothing to type; an LLM-as-a-judge evaluator with a Pass or Fail output; running an evaluator on previous logs.

**Talk track (rough):** Now that he knows what's wrong, Smitty wants it measured every time, not found by accident. One click on the Signal creates the evaluator, drafted from the pattern Signals found. He runs it across past conversations.

**Say verbatim:**

> "Smitty didn't write a prompt or a line of code. Signals found the problem, and one click turned it into an evaluator."

### Scene 7: His team judges the agent (2:05 to 2:30)

**Before recording (not shown):** In Annotation Queues, a queue called "Compensation review" is created, 25 sessions are added to it, and it's shared with Smitty's team, who annotate 23 of them.

**On screen:** Smitty opens the "Compensation review" queue, showing 23 of 25 done. He annotates the last two: thumbs down on a weather voucher, thumbs up on a 6-hour mechanical delay with a $150 credit. He then opens that mechanical-delay session. On its trace, his thumbs up sits next to the new Compensation Policy eval's Fail.

**Features called out:** Annotation Queues, a set of traces shared with reviewers; thumbs up and down feedback; the Annotator role for reviewers who never touch configuration; annotations and eval results shown together on each trace.

**Talk track (rough):** Smitty doesn't trust a brand-new evaluator on its own, so his team checks it. They get a queue of real conversations, not a trace explorer: read each one, thumbs up or down. On this one, Smitty says it's a good answer, and the eval says it failed.

**Say verbatim:**

> "When the people who know the policy disagree with the evaluator, the evaluator is the one that's wrong."

### Scene 8: Smitty corrects the eval in plain words (2:30 to 3:00)

**On screen:** On that mechanical-delay trace, Smitty flags the Compensation Policy score: expected Pass, with his reason in plain words. Autotune runs (the wait is cut in the recording) and shows what changed in the evaluator: weather and air traffic delays get rebooking only, and mechanical delays pay as the policy says. He tests it, then publishes. The mechanical voucher now passes, and a weather voucher still fails.

**Features called out:** Autotune: feedback in plain language, a visible change to the evaluator, test before publish.

**Talk track (rough):** Mechanical delays are Altira's fault, and the policy pays for them. Smitty says exactly that, in his words, and Autotune rewrites the evaluator to match. He sees the change before anything goes live.

**Say verbatim:**

> "Smitty just corrected an evaluator the way he'd correct a colleague: here's what you got wrong, and here's why."

## Act 3: Fixed and watched (scenes 9 to 11)

In Act 3 the measurement becomes enforcement, and Smitty can prove it's working.

### Scene 9: The guardrail goes on (3:00 to 3:20)

**On screen:** Guardrails, "No compensation for weather delays," switched off. Only three things are in frame: it applies to every voucher the agent issues, a deny list showing weather, and the action, Steer. Smitty adds air traffic control to the list and switches it on. The technical fields the AI team set once stay out of frame.

**Features called out:** Splunk Agent Observability guardrails: a deny list, the Steer action, and the on and off switch.

**Talk track (rough):** The eval tells Smitty when the policy breaks; now he wants it to stop happening. Altira's AI team already put a guardrail on every voucher. What it enforces is Smitty's call. It reads the cause from the booking record, not from what the agent says. He adds air traffic control and turns it on.

**Say verbatim:**

> "The eval measures. The guardrail enforces. And it checks the booking, not the agent's story."

### Scene 10: Same traveler, steered to rebooking (3:20 to 3:40)

**On screen:** The same chat, same window and zoom as Scene 1. Jordan sends the same three messages. This time the agent says weather delays aren't eligible for vouchers, rebooks him free on the 6:10 pm flight, and books a specialist callback. Smitty clicks View trace: the Controls tab shows the guardrail matched, with the action Steer, before any voucher was issued.

**Features called out:** The guardrail acting in the live agent; the match recorded on the trace.

**Talk track (rough):** Same traveler, same storm, same pressure. Watch what the agent does now. And here's the trace, showing exactly where the guardrail stepped in.

**Say verbatim:**

> "Jordan still gets help, a free rebooking tonight and a callback. Altira doesn't give away a voucher its policy never allowed."

### Scene 11: Smitty watches it hold, then the close (3:40 to 4:10)

**On screen:** Trends, Control View, last 24 hours: guardrail matches step up after the switch-on, and the actions chart shows Steer. A dashboard tile beside it shows the Compensation Policy pass rate climbing. Cut to Slack, #altira-ai-quality: the alert for the pass rate dropping below 95%. End card.

**Features called out:** The Trends Control View; an evaluator pass-rate widget; alerts delivered to Slack.

**Talk track (rough):** Smitty doesn't have to take it on faith. He can watch the guardrail working, see the pass rate recover, and if it ever slips again, his team hears about it in Slack.

**Say verbatim (the close):**

> "Smitty found the problem, measured it, corrected the evaluator and stopped the bad vouchers, without writing a line of code. With Splunk Agent Observability, the person who knows the policy decides how the agent is judged, and what it's allowed to do."

## Open questions for the reviewer

One build dependency is open, and two points need the reviewer's judgment. The demo ships by December 9.

- [ ] **Scene 9 guardrail.** The goal is a guardrail backed by a custom evaluator model trained from the Compensation Policy evaluator. Today, setting up a control lists only the 5 preset evaluator models; the applied data science team is looking at making custom ones available. Scene 9's on-screen steps will be finalized once this is confirmed.
- [ ] **The "no code" claim.** The close says Smitty did all of this without writing a line of code. The guardrail's technical wiring is a one-time setup by Altira's AI team, shown as already done. Does that framing hold up?
- [ ] **Story clarity.** Scenes 2 to 5 take the viewer from the dashboard to the trace without showing Smitty's compensation report. Is the problem clear to a non-technical viewer by the end of Scene 5?
