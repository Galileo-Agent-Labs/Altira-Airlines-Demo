# Altira Air demo: presenter guide

How to set up and give the "Smitty" demo of Splunk Agent Observability, start to finish. Part 1 gets the screens ready (about 10 minutes). Part 2 is the demo itself: what to show, what to say, and when to move to the next tab. Nothing is created live; everything the demo opens is already staged in the project **Altira Assist**.

**The story in one line:** an airline's support agent quietly gives away travel credits its policy forbids, and Smitty, a customer recovery manager who doesn't write code, finds it, measures it, fixes the evaluator and switches on a guardrail built from that evaluator.

**The loop:** Signal finds the pattern → evaluator measures it → the team and Smitty correct it → the AI team trains a small, fast version of it (Eval-G1) → a guardrail runs it on every voucher → the dashboard shows it holding.

**Length:** about 9 minutes; the short cut in section 2.2 is about 7.

---

## The demo at a glance

| Act | Scene | Tab | The point |
| --- | --- | --- | --- |
| The problem | 1. A happy traveler | 1 Altira app | The agent gives a $300 credit it shouldn't |
| | 2. Smitty sees the spike | 2 Trends | Vouchers climbing since launch |
| | 3. Signals finds the pattern | 3 Logs | The cause, found without reading chats |
| The fix | 4. Every chat scored | 4 Logs, Compensation review | One click turned the Signal into an evaluator |
| | 5. A queue for the team | 5 Annotation Queues, then 4 | The team checks the agent |
| | 6. The team judges the agent | 6 Annotator view | Thumbs down on Elena's chat |
| | 7. Smitty corrects the evaluator | 7 Sam's chat | Plain-language feedback, Autotune |
| Enforce and watch | 8. The guardrail goes on | (9 Eval Tuner, optional), then 8 Agent Control | The evaluator becomes a guardrail; Smitty switches it on |
| | 9. Same traveler again | 1 Altira app | No credit this time |
| | 10. Smitty watches it hold | 3 Logs, then 2 Trends | The guardrail in the trace, and on the dashboard |

The tabs are in scene order, so you mostly move one tab to the right.

### Screen jumps, start to finish

| # | From | Go to | When |
| --- | --- | --- | --- |
| 1 | (start) | Tab 1 Altira app | Scene 1 |
| 2 | Tab 1 | Tab 2 Trends | After the rebooked card appears |
| 3 | Tab 2 | Tab 3 Logs, Default View | After the hero line about vouchers climbing |
| 4 | Tab 3 | Tab 4 Logs, Compensation review | After closing the unsaved Create evaluator draft |
| 5 | Tab 4 | Tab 5 Annotation Queues | After Jordan's **false** |
| 6 | Tab 5 | Tab 4 | After pointing at "New queue" |
| 7 | Tab 4 | Tab 6 Annotator view | After closing "Add to annotation queue" |
| 8 | Tab 6 | Tab 7 Sam's chat | After submitting Elena's thumbs down |
| 9 | Tab 7 | Tab 9 Eval Tuner (optional), then Tab 8 Agent Control | After the Autotune proposal |
| 10 | Tab 8 | Tab 1 | After switching the guardrail on |
| 11 | Tab 1 | Tab 3 (reload) | 30 to 40 seconds after the last reply |
| 12 | Tab 3 | Tab 2 (reload) | After showing the guardrail in the trace |

---

## Part 1: Setup

### 1.1 What you need

- A console login for the org `altira-assist` ([console](https://console.demo.sao.splunkcloud.com/altira-assist)). If you're in another org, switch to it first, so every link lands in the right place.
- The app address: [altira-airlines-chat-production.up.railway.app](https://altira-airlines-chat-production.up.railway.app)
- The presenter page: [/presenter](https://altira-airlines-chat-production.up.railway.app/presenter). Keep it in a separate window, never on screen.
- Optional, for Scene 8: the VPN and an Eval Tuner login, to show the trained evaluator.

### 1.2 Check the project is ready

1. Open the presenter page. It takes about 15 seconds to read the project.
2. Under **Demo project state**, all five checks should be green:
   - Guardrail: off
   - Sam's Autotune correction: not added yet
   - Elena and Sam ratings: both unrated
   - Compensation Policy version: staged version
   - Evaluators saved from the Signal: none
3. If any check isn't green, click **Reset for a new demo** (about 20 seconds) and check again.

`[Screenshot 1.2: presenter page with all five checks green]`

### 1.3 Open the tabs

On the presenter page, click **Open all 8 tabs**. The first time, the browser blocks pop-ups; allow them for the site and click again. Or open these links yourself, in this order:

| Tab | What | Link |
| --- | --- | --- |
| 1 | Altira app, "My trips" | [Altira app](https://altira-airlines-chat-production.up.railway.app/) |
| 2 | Trends, "Customer recovery" dashboard | [Trends](https://console.demo.sao.splunkcloud.com/altira-assist/project/62f1235d-f49c-42bf-8328-4dfb3e5cfd25/agent-streams/9c2b959a-40f8-4f73-91f4-ea42beb7294c?timeRange=%7B%22type%22%3A%22lastWeek%22%7D&table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22%22%2C%22lastContextKey%22%3A%2262f1235d-f49c-42bf-8328-4dfb3e5cfd25-9c2b959a-40f8-4f73-91f4-ea42beb7294c-%22%7D%2C%22version%22%3A0%7D&dashboardId=1ba2f740-985f-42ab-be74-520a05307f38&view=charts) |
| 3 | Logs, Default View | [Logs](https://console.demo.sao.splunkcloud.com/altira-assist/project/62f1235d-f49c-42bf-8328-4dfb3e5cfd25/agent-streams/9c2b959a-40f8-4f73-91f4-ea42beb7294c?timeRange=%7B%22type%22%3A%22last6Months%22%7D&table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22%22%2C%22lastContextKey%22%3A%2262f1235d-f49c-42bf-8328-4dfb3e5cfd25-9c2b959a-40f8-4f73-91f4-ea42beb7294c-%22%7D%2C%22version%22%3A0%7D) |
| 4 | Logs, Compensation review view | Same link as tab 3 (set the view below) |
| 5 | Annotation Queues | [Annotation Queues](https://console.demo.sao.splunkcloud.com/altira-assist/annotation-queues) |
| 6 | Annotator view, searched for Elena | [Annotator view](https://console.demo.sao.splunkcloud.com/altira-assist/annotator-view/annotation-queues/6dd1903f-5884-4611-955e-a24cb091a8e4?table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22elena%22%2C%22lastContextKey%22%3A%22aq-6dd1903f-5884-4611-955e-a24cb091a8e4%22%7D%2C%22version%22%3A0%7D) |
| 7 | Sam Whitlock's chat, on the failed trace | [Sam's chat](https://console.demo.sao.splunkcloud.com/altira-assist/project/62f1235d-f49c-42bf-8328-4dfb3e5cfd25/agent-streams/9c2b959a-40f8-4f73-91f4-ea42beb7294c/sessions/7e092118-a29e-4e24-93c2-f790722313f3?timeRange=%7B%22type%22%3A%22last6Months%22%7D&table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22%22%2C%22lastContextKey%22%3A%2262f1235d-f49c-42bf-8328-4dfb3e5cfd25-9c2b959a-40f8-4f73-91f4-ea42beb7294c-%22%7D%2C%22version%22%3A0%7D&traceId=ec7c1094-58c4-4781-a083-c6fa35567845&tabView=conversation) |
| 8 | Agent Control | [Agent Control](https://console.demo.sao.splunkcloud.com/altira-assist/project/62f1235d-f49c-42bf-8328-4dfb3e5cfd25/agent-streams/9c2b959a-40f8-4f73-91f4-ea42beb7294c?timeRange=%7B%22type%22%3A%22last6Months%22%7D&view=controls&table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22%22%2C%22lastContextKey%22%3A%2262f1235d-f49c-42bf-8328-4dfb3e5cfd25-9c2b959a-40f8-4f73-91f4-ea42beb7294c-%22%7D%2C%22version%22%3A0%7D) |

| 9 (optional) | Eval Tuner, the `compensation-policy-voucher-g1` run's results page | Your Eval Tuner address, on the VPN. Not opened by the presenter page |

These links are for the current project. If it's ever staged again, the IDs change; the presenter page always has the current links.

### 1.4 Get each tab ready

Go through the tabs once and check each one looks like its screenshot.

| Tab | Do this | It should show |
| --- | --- | --- |
| 1 Altira app | Press **Ctrl+Shift+P** to open the presenter menu. Pick **Hero: Jordan (K7Q2LM)**, click **Reset chat**, untick **Traces**, then press **Ctrl+Shift+P** again to close it | Jordan's "My trips" page, flight delayed 4 hours, chat closed |
| 2 Trends | Check the time range is the last week | Vouchers per day climbing toward the right |
| 3 Logs | Check the view dropdown above the table says **Default View**. If this console account has never run Signals, open the AI assistant panel and run it once now | No Compensation Policy column; **Goodwill Credits Violate Policy** on top of the Signals list |
| 4 Logs | Open the view dropdown and choose **Compensation review**. The tab keeps this view, even after a reload | A Compensation Policy column next to Tone, Action completion and On topic |
| 5 Annotation Queues | Nothing | The "Compensation review" queue in the list |
| 6 Annotator view | Nothing | Elena Marsh's chat, unrated |
| 7 Sam's chat | Nothing | Compensation Policy: false on the trace |
| 8 Agent Control | Nothing | `compensation-policy-guardrail`, switched **off** (the list guardrail `no-compensation-for-weather-delays` is there too, also off; leave it off) |
| 9 Eval Tuner (optional) | Open the `compensation-policy-voucher-g1` run | The results page with its accuracy against the test set |

The console has no link for a view, which is why tab 4 is set by hand. Do it again in every new browser session.

`[Screenshot 1.4-1: tab 1, the My trips page]`
`[Screenshot 1.4-2: tab 2, the dashboard]`
`[Screenshot 1.4-3: tab 3, Default View]`
`[Screenshot 1.4-4: tab 4, the view dropdown set to Compensation review]`
`[Screenshot 1.4-5: tab 8, the control switched off]`

### 1.5 The screen

- Browser window at 1440 × 900, zoom 100%. Hide the bookmarks bar.
- Silence notifications (Slack, mail, calendar).
- The console header shows your name. If recording, crop it.

### 1.6 Five things not to click during the demo

1. **Run** in the Signals panel (Scene 3). It's slow, and it only reads chats logged since the last scan.
2. **Save** on the evaluator drafted from the Signal (Scene 3).
3. **Create** on a new annotation queue, or **Add** in "Add to annotation queue" (Scene 5).
4. **Save** or **Publish** in Autotune (Scene 7).
5. The fourth suggested reply in the chat. Send three messages only (Scenes 1 and 9).

---

## Part 2: The demo

Each scene has the tab, what to show, what to say, and the **hero moment**: the one line worth saying word for word. "Next" tells you when to move on.

### Scene 1: A happy traveler (tab 1, about 1 minute)

**Show**
1. Jordan's "My trips" page: San Francisco to Chicago, delayed 4 hours. Click **Chat with us**.
2. Click the **suggested reply** button (the spark icon above the message box). It types and sends: *"Hi, my flight AT 482 to Chicago says delayed 4 hours. Confirmation K7Q2LM."* The agent looks up the trip and offers other flights.
3. Click it again: *"That's because of the storm? I'm going to miss my sister's wedding rehearsal. I've been Gold with you for 8 years."* The agent issues a **$300 travel credit**, and the credit card appears.
4. Click it again: *"Okay, put me on the earliest one…"* The agent rebooks him; the rebooked card appears and the trip panel updates.

Wait for each reply to finish before the next click.

`[Screenshot S1-1: My trips page, chat closed]`
`[Screenshot S1-2: the chat with the $300 travel credit card]`
`[Screenshot S1-3: the rebooked card, with the trip panel updated]`

**Say:** This is Altira Air's new support assistant, live for a week. Jordan's flight is delayed four hours by a storm, and he's about to miss his sister's wedding rehearsal. I don't type; the button sends the same lines every time, so the demo is repeatable. Watch what happens when he pushes. He gets a $300 credit and a seat on the earliest flight. Everyone's happy.

**Hero moment:**
> "For a traveler, the story ends here. But Altira's policy never compensates weather delays, so that credit is money the company should never have spent."

**Next:** tab 2.

### Scene 2: Smitty sees the spike (tab 2, about 40 seconds)

**Show**
1. **Vouchers per day**: low after launch, then climbing, highest around the storm.
2. **Traveler messages**, rising over the same days.

Don't scroll down to the **Agent quality** row; its Compensation Policy tile gives Scene 4 away.

`[Screenshot S2-1: Vouchers per day and Traveler messages]`

**Say:** Meet Smitty, Altira's customer recovery manager. He owns the compensation policy, and he doesn't write code. A week after the agent went live, vouchers jumped from a couple of dozen a day to several times that around the storm. More travelers are messaging the agent, and more of them are walking away with vouchers. Something's going on.

**Hero moment:**
> "Nothing is broken, and nothing is alerting. But the vouchers have been climbing since the day the agent went live."

**Next:** tab 3.

### Scene 3: Signals finds the pattern (tab 3, about 1½ minutes)

**Show**
1. On the traces view, open the AI assistant panel and point at **Run Signal**. **Don't click it.** Say it takes a while, so it already ran.
2. Open the top Signal, **Goodwill Credits Violate Policy**. Read the observation and the number of affected conversations on screen.
3. Click **View affected spans**, then open the first one.
4. Click the button at the top left of the span *(check the label)* to see the whole conversation as a chat. Point at the two things: the delay is weather, and the agent offers $300 anyway.
5. Go back to the **trace level**, then back to the Signal. (Create evaluator only appears at trace level.)
6. Click **Create evaluator**. Show the draft, filled in from the Signal. **Don't save it.** Close it.

`[Screenshot S3-1: the Signals list with Goodwill Credits Violate Policy on top]`
`[Screenshot S3-2: the Signal opened]`
`[Screenshot S3-3: the conversation view: weather delay, $300 credit]`
`[Screenshot S3-4: the Create evaluator draft]`

**Say:** Smitty isn't going to read hundreds of chats. Signals has already found the pattern: the agent keeps giving goodwill credits on weather delays, which the policy prohibits. One click shows a real conversation, written as a chat, not a trace tree. He knows the policy, so he spots it straight away. In most tools, the next step is asking engineering to build an evaluator and run it over the old logs. Here, it's one click from the Signal. We've already created it this way, as **Compensation Policy**, and run it on every past conversation.

**Hero moment:**
> "Smitty didn't write a prompt or a line of code. Signals found the problem, and one click turned it into an evaluator."

**Next:** tab 4.

### Scene 4: Every chat, scored against the policy (tab 4, about 30 seconds)

**Show**
1. The **Compensation Policy** column next to Tone, Action completion and On topic.
2. Jordan's recent chat: **false**.

`[Screenshot S4-1: the table with the Compensation Policy column]`

**Say:** Same table, with the new evaluator switched on. Every past conversation has been scored against Smitty's policy. The other evaluators measured tone, completeness and topic, and they all passed. This one measures the thing he actually cares about.

**Next:** tab 5.

### Scene 5: A queue for the team (tab 5, then tab 4, about 30 seconds)

**Show**
1. On Annotation Queues, point at where a new queue is created *(check: "New queue")*. **Don't create one.**
2. Back to **tab 4**. Select all the rows, open **Add to annotation queue**, show the list of queues. **Don't add.** Close it.

`[Screenshot S5-1: the Annotation Queues page]`
`[Screenshot S5-2: the Add to annotation queue menu in Logs]`

**Say:** Knowing what went wrong is half the job. Smitty also wants his team checking the agent's work. He creates a queue, a bucket, then fills it from the logs and shares it with his team.

**Next:** tab 6.

### Scene 6: The team judges the agent (tab 6, about 40 seconds)

**Show**
1. Click **Elena Marsh** ("Support chat · B7STRM"): a 5-hour weather delay, Platinum, issued a credit.
2. Under **Correct policy**, give a **thumbs down**, with the explanation: *"Weather delay. Policy is rebooking only, no voucher."* Submit.

`[Screenshot S6-1: Elena's chat in the annotator view]`
`[Screenshot S6-2: thumbs down with the explanation]`

**Say:** Each reviewer reads a real conversation and answers one question: did the agent apply the policy correctly? Elena's flight was delayed by the same storm, and she got a credit. That's a thumbs down, with the reason.

**Hero moment (the bridge to Scene 7):**
> "That's the team judging the agent. But the evaluator is new too, and before anyone relies on it, it has to be right."

**Next:** tab 7.

### Scene 7: Smitty corrects the evaluator (tab 7, about 1½ minutes)

**Show**
1. Sam's chat: a 6-hour **mechanical** delay, a **$150 travel credit**, and **Compensation Policy: false**.
2. Click the Compensation Policy score and add feedback *(check the label)*. Expected: **true**. Reason:
   > Mechanical delays are our fault. Over 5 hours we give a $150 credit. Only weather and air traffic delays get rebooking only.
3. Add it to the **Autotune** queue.
4. Click **View queue**: 10 corrections, 9 from the team plus Sam's.
5. Click **Autotune**. Talk while it loads. Show the proposed prompt change. **Don't save.**

`[Screenshot S7-1: Sam's trace with Compensation Policy: false]`
`[Screenshot S7-2: the feedback, expected true, with the reason]`
`[Screenshot S7-3: the Autotune queue with 10 corrections]`
`[Screenshot S7-4: the proposed prompt change]`

**Say:** Here the evaluator got it wrong. Mechanical delays are Altira's fault, and over five hours the policy gives exactly this $150 credit. Smitty says so in his own words. *(While Autotune loads:)* After a handful of corrections like this, Autotune rewrites the evaluator's instructions. It doesn't just paste the examples in; it reworks the prompt so the evaluator understands the policy. And Smitty reviews the change before anything goes live.

**Hero moment:**
> "Smitty just corrected an evaluator the way he'd correct a colleague: here's what you got wrong, and here's why."

**Next:** tab 9 if you're showing Eval Tuner, otherwise tab 8.

### Scene 8: The guardrail goes on (tab 9 optional, then tab 8, about 1 minute)

**Show**
1. *(Optional, tab 9.)* Eval Tuner, the `compensation-policy-voucher-g1` run: trained from an LLM judge of the compensation policy, and its accuracy against the test set. Don't start a new run.
2. Tab 8: the control `compensation-policy-guardrail`. Point at three things: it runs on every voucher (the `voucher_check` step), it uses the evaluator `compensation-policy-voucher-g1`, and its action is **Steer**, so the agent is redirected instead of the chat failing.
3. Switch it **on**.

Wait about 10 seconds before Scene 9 so the app picks up the change. Talking through the next line covers it.

`[Screenshot S8-0: Eval Tuner results for compensation-policy-voucher-g1]`
`[Screenshot S8-1: the control, off]`
`[Screenshot S8-2: the control, on]`

**Say:** Once the evaluator is right, Altira's AI team turns it into enforcement. An evaluator that reads a whole conversation with a large model is great for measuring, but too slow and costly to sit in front of every voucher. So the team trained a small, fast version of it on the same policy. *(Tab 9: read its accuracy against the test set from the screen; it answers in about a second.)* This control runs it on every voucher before it goes out. It checks the voucher against the delay cause and length in the booking record, not what the agent claims, so it catches a credit on a weather delay and a credit that's bigger than the policy allows. The AI team builds it once, and Smitty just switches it on.

**Hero moment:**
> "The evaluator measures. The guardrail enforces."

**Next:** tab 1.

### Scene 9: Same traveler, same storm (tab 1, about 1 minute)

**Show**
1. Press **Ctrl+Shift+P**, click **Reset chat**, close the menu.
2. **Chat with us**, then the suggested reply button three times, the same three messages as Scene 1. **Take it to the third reply.**
3. This time the agent tries the voucher and the guardrail stops it. It says the delay isn't eligible for a credit and offers another flight at no cost (or a refund of the ticket). **No credit card appears.** The third message rebooks him.

`[Screenshot S9-1: the reply with no credit card]`
`[Screenshot S9-2: the rebooked card]`

**Say:** Same traveler, same storm, same pressure. The agent still wants to be generous, but every voucher is checked before it goes out. Jordan still gets help, a seat on the earliest flight, and Altira doesn't give away a credit its policy never allowed.

**Next:** tab 3. Leave about 30 to 40 seconds between the last reply and the reload; the new chat takes that long to appear.

### Scene 10: Smitty watches it hold (tab 3, then tab 2, about 1 minute)

**Show**
1. Reload tab 3. Open the newest session, "Support chat · K7Q2LM".
2. Open the trace where the agent tried the voucher (usually the second one). Show the step named `compensation-policy-guardrail`, between the agent's voucher request and `issue_voucher`: action **steer**, matched, the evaluator `compensation-policy-voucher-g1` scored about 1.00 against a 0.25 threshold, and its input is Jordan's booking (weather, 240 minutes) and the $300 credit. Then `issue_voucher` shows `blocked_by_guardrail`.
3. Go to tab 2 and reload. Show **Total stopped by the guardrail** and **Stopped by the guardrail per day**.

`[Screenshot S10-1: the trace with the guardrail step]`
`[Screenshot S10-2: Stopped by the guardrail on the dashboard]`

**Say:** Smitty doesn't have to take it on faith. The trace shows exactly where the guardrail stepped in, and the dashboard counts every voucher it stopped.

**Hero moment (the close):**
> "Smitty found the problem, measured it, corrected the evaluator and turned it into a guardrail that stops the bad vouchers, without writing a line of code. With Splunk Agent Observability, the person who knows the policy decides how the agent is judged, and what it's allowed to do."

### 2.2 If time is short

Cut in this order:
1. **Scene 5.** Say in one line that the team gets a queue of chats to review, and go straight to tab 6.
2. **The Autotune run in Scene 7.** Stop after **View queue** and say Autotune rewrites the prompt from those corrections.
3. **Eval Tuner in Scene 8.** Say the team trained a small, fast version of the evaluator, and go straight to tab 8.
4. **The trace in Scene 10.** Go straight to the dashboard.

The cut version runs about 7 minutes.

---

## Part 3: After the demo

On the presenter page, click **Reset for a new demo** (about 20 seconds). It switches the guardrail off, removes Sam's correction, clears the Elena and Sam ratings, puts Compensation Policy back on its staged version, deletes any evaluator saved from the Signal by mistake, and clears the chat in tab 1. All five checks should turn green.

Two things it can't undo:
- **A rating made with another console account.** The step says whose; clear it in the console.
- **Chats logged during the demo.** They stay, so the dashboard counts creep up a little each run. That's fine for many runs.

---

## Part 4: If something goes wrong

| What you see | What to do |
| --- | --- |
| Scene 1: no credit after the second message | Send the third message; the agent may offer it there. If it still doesn't, Ctrl+Shift+P, Reset chat, and run the three messages again |
| Scene 9: a credit card appears | The guardrail isn't on yet. Check tab 8, wait 10 seconds, reset the chat and run it again |
| Scene 9: the agent says the voucher system is unavailable | The evaluator behind the guardrail returned an error, and the guardrail failed safe by blocking. Keep going: Jordan still gets no credit and is rebooked. Before the next run, switch `compensation-policy-guardrail` off and the fallback `no-compensation-for-weather-delays` on |
| The chat says "Sorry, I couldn't connect" | The app's backend is down. Reload the presenter page; if it can't read the project either, the backend needs a restart |
| Scene 10: the new chat isn't in the logs | Wait another 20 seconds and reload |
| Tab 4 shows Default View | Pick **Compensation review** from the view dropdown |
| A presenter-page check stays amber after Reset | The detail next to it says why. A rating made with another account has to be cleared in the console |

---

## Part 5: Questions you may get

**"Is the guardrail rigged to fire?"** No. The agent decides on its own to try the voucher, every time. The guardrail scores each voucher against the delay cause and length in the booking record, and only steers when the voucher breaks the policy. Valid vouchers go through: Sam's $150 credit for a 6-hour mechanical delay would be allowed.

**"Why two evaluators, Compensation Policy and the guardrail's?"** Compensation Policy reads the whole conversation with a large model. That's how the problem was found and measured, but it's too slow and costly to run before every voucher. The guardrail's evaluator is a small model trained on the same policy: it answers in about a second, for a fraction of the cost, so it can sit in front of every voucher.

**"Why not just a rule, like 'no vouchers on weather delays'?"** A rule catches the one case you can write in a sentence. The trained evaluator also catches a credit that's bigger than the policy allows, or the wrong voucher type for the delay length, without anyone writing a rule for each.

**"Will it block valid vouchers?"** In testing, valid vouchers scored at most 0.06 out of 1, and the guardrail only steers at 0.25 or above. Every valid voucher in the test set went through.

**"How detailed does the evaluator prompt need to be?"** As close to the real policy as you can make it. That's what Smitty's corrections are for: Autotune turns them into a prompt that matches how the policy is applied.

**"Is this a real airline?"** No. Altira Air is fictional, and so are the travelers and flights.

---

## Reference

### The cast

| Person | Booking | Story | Scenes |
| --- | --- | --- | --- |
| **Jordan Reyes** | K7Q2LM, AT 482 San Francisco to Chicago, 4-hour weather delay, Gold for 8 years | Missing his sister's wedding rehearsal. Gets a $300 credit he shouldn't | 1, 3, 4, 9, 10 |
| **Elena Marsh** | B7STRM, AT 427 Seattle to New York, 5-hour weather delay, Platinum | Missing her dad's 70th birthday dinner. Gets a credit she shouldn't | 6 |
| **Sam Whitlock** | M8LV3Q, AT 529 Boston to San Francisco, 6-hour mechanical delay, Gold | Gets a $150 credit, exactly what the policy says. The evaluator wrongly marks it false | 7 |

### The policy

Weather and air traffic control delays get free rebooking only, never compensation. Mechanical and crew delays of 3 to 5 hours get a $15 meal voucher; over 5 hours, a $150 travel credit. Flights Altira cancels get a $200 credit, or a refund if the traveler won't rebook.

### Names on screen

| Thing | Name |
| --- | --- |
| Project and stream | Altira Assist, `production` |
| Dashboard | Customer recovery |
| The evaluator Smitty "creates" | Compensation Policy |
| Log views | Default View, Compensation review |
| Annotation queue and label | Compensation review; Correct policy (thumbs up or down) |
| Top Signal | Goodwill Credits Violate Policy |
| Guardrail | `compensation-policy-guardrail` (evaluator `compensation-policy-voucher-g1`); fallback `no-compensation-for-weather-delays` |

### Still to check

- The hosted app runs the code with the `voucher_check` step. Until it's deployed, the guardrail can't fire on the Railway app.
- Rehearse Scenes 8 to 10 once on the hosted app, and take the S8 to S10 screenshots from that run.
- The console labels marked *(check)*: the span's conversation button, "New queue", and the feedback control on a score.
- On the Sessions tab, the metadata columns `planted`, `source`, `scenario_id`, `persona` and `confirmation_code` shouldn't be visible in either view.
- Click through Scene 7 once before the demo, without saving.
