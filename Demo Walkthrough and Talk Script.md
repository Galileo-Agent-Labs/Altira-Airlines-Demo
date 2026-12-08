# Altira Air demo: walkthrough and talk script

The click-by-click guide for the 10-scene "Smitty" demo of Splunk Agent Observability, as agreed after the review with Paul on December 8. Each scene lists the tab to use, the clicks, what to say, and what not to click. Nothing has to be created live: everything the scenes open is already staged in the project **Altira Assist**, and a Reset button puts it back after each run.

Console labels marked *(check)* haven't been confirmed against the console yet.

---

## 1. Before the demo

### 1.1 Open the presenter page

Open **{APP_URL}/presenter** (the Altira app's address plus `/presenter`). Keep this tab off screen. It has:

- **The tabs, in scene order**, as links in the left sidebar, plus **Open all tabs**. The first time, the browser asks to allow pop-ups for the site; allow them and click again.
- **Demo project state**: five checks that should all be green before you start.
- **Reset for a new demo**: run it after every demo (section 4).

### 1.2 The tabs to open

Open these in this order, left to right, so the scenes move one tab to the right each time. The presenter page opens them all at once.

| # | Tab | Scenes | Link |
| --- | --- | --- | --- |
| 1 | Altira app, "My trips" page | 1, 9 | [Altira app](http://localhost:3000/) (the Railway address once hosted) |
| 2 | Trends dashboard "Customer recovery", last week | 2, 10 | [Trends](https://console.demo.sao.splunkcloud.com/altira-assist/project/62f1235d-f49c-42bf-8328-4dfb3e5cfd25/agent-streams/9c2b959a-40f8-4f73-91f4-ea42beb7294c?timeRange=%7B%22type%22%3A%22lastWeek%22%7D&table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22%22%2C%22lastContextKey%22%3A%2262f1235d-f49c-42bf-8328-4dfb3e5cfd25-9c2b959a-40f8-4f73-91f4-ea42beb7294c-%22%7D%2C%22version%22%3A0%7D&dashboardId=1ba2f740-985f-42ab-be74-520a05307f38&view=charts) |
| 3 | Logs, `production` stream, **Default View** | 3, 10 | [Logs](https://console.demo.sao.splunkcloud.com/altira-assist/project/62f1235d-f49c-42bf-8328-4dfb3e5cfd25/agent-streams/9c2b959a-40f8-4f73-91f4-ea42beb7294c?timeRange=%7B%22type%22%3A%22last6Months%22%7D&table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22%22%2C%22lastContextKey%22%3A%2262f1235d-f49c-42bf-8328-4dfb3e5cfd25-9c2b959a-40f8-4f73-91f4-ea42beb7294c-%22%7D%2C%22version%22%3A0%7D) |
| 4 | Logs, `production` stream, **Compensation review** view | 4, 5 | Same link as tab 3; pick the view once (section 1.3) |
| 5 | Annotation Queues list | 5 | [Annotation Queues](https://console.demo.sao.splunkcloud.com/altira-assist/annotation-queues) |
| 6 | Annotator view of the queue "Compensation review", searched for Elena | 6 | [Annotator view](https://console.demo.sao.splunkcloud.com/altira-assist/annotator-view/annotation-queues/6dd1903f-5884-4611-955e-a24cb091a8e4?table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22elena%22%2C%22lastContextKey%22%3A%22aq-6dd1903f-5884-4611-955e-a24cb091a8e4%22%7D%2C%22version%22%3A0%7D) |
| 7 | Sam Whitlock's chat (M8LV3Q), on the trace Compensation Policy marked false | 7 | [Sam's chat](https://console.demo.sao.splunkcloud.com/altira-assist/project/62f1235d-f49c-42bf-8328-4dfb3e5cfd25/agent-streams/9c2b959a-40f8-4f73-91f4-ea42beb7294c/sessions/7e092118-a29e-4e24-93c2-f790722313f3?timeRange=%7B%22type%22%3A%22last6Months%22%7D&table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22%22%2C%22lastContextKey%22%3A%2262f1235d-f49c-42bf-8328-4dfb3e5cfd25-9c2b959a-40f8-4f73-91f4-ea42beb7294c-%22%7D%2C%22version%22%3A0%7D&traceId=ec7c1094-58c4-4781-a083-c6fa35567845&tabView=conversation) |
| 8 | Agent Control, the control `no-compensation-for-weather-delays` | 8 | [Agent Control](https://console.demo.sao.splunkcloud.com/altira-assist/project/62f1235d-f49c-42bf-8328-4dfb3e5cfd25/agent-streams/9c2b959a-40f8-4f73-91f4-ea42beb7294c?timeRange=%7B%22type%22%3A%22last6Months%22%7D&view=controls&table-filters-store-v1=%7B%22state%22%3A%7B%22filters%22%3A%5B%5D%2C%22filterConnector%22%3A%22and%22%2C%22textSearch%22%3A%22%22%2C%22lastContextKey%22%3A%2262f1235d-f49c-42bf-8328-4dfb3e5cfd25-9c2b959a-40f8-4f73-91f4-ea42beb7294c-%22%7D%2C%22version%22%3A0%7D) |

Links for the project **Altira Assist** in the org `altira-assist`. If the project is staged again, the IDs change; the presenter page always has the current links.

### 1.3 Set up the tabs

1. **Tab 4:** the console has no link for a view, so pick it by hand. Open the view dropdown above the table and choose **Compensation review**. The tab remembers it, even after a reload, while tab 3 stays on **Default View**. Do this in each new browser session. If you duplicate a tab, the copy inherits its view.
2. **Tab 1:** press **Ctrl+Shift+P** to open the small presenter menu. Pick **Hero: Jordan (K7Q2LM)**, click **Reset chat**, and untick **Traces**.
3. Press **Ctrl+Shift+P** again to close the menu. It must never be on screen.

### 1.4 Checklist

- On the presenter page, all five checks are green: guardrail off, Sam's correction not added, Elena and Sam unrated, Compensation Policy on its staged version, no evaluators saved from the Signal.
- You're logged in to the console. The account name shows in the header; crop it if recording.
- Browser at 1440 × 900, zoom 100%.

### 1.5 Don't click these

- **Run** in the Signals panel. It's slow, and a new scan only reads chats logged since the last one.
- **Save** on the evaluator drafted from the Signal (Scene 3).
- **Save** or **Publish** in Autotune (Scene 7).
- **Add** in the "Add to annotation queue" menu (Scene 5).

---

## 2. Names on screen

| Thing | Name |
| --- | --- |
| Product | Splunk Agent Observability |
| Project | **Altira Assist** |
| Log stream | `production` |
| Dashboard | Customer recovery |
| Evaluators visible from the start | Tone, Action completion, On topic |
| The evaluator Smitty "creates" | **Compensation Policy** (LLM-as-a-judge, true or false, scored on every trace) |
| Log views | **Default View** (Compensation Policy hidden) and **Compensation review** (Compensation Policy shown) |
| Annotation queue | **Compensation review** (25 chats, 23 rated) |
| Annotation label | **Correct policy** (thumbs up or down). It was "Thumbs" before December 8 |
| Top Signal | **Goodwill Credits Violate Policy** |
| Guardrail | `no-compensation-for-weather-delays` (Agent Control, rule-based) |
| The app | Altira Air website, "My trips" page, with the **Altira Assist** chat ("Chat with us") |

### The cast

| Person | Booking | Story | Scenes |
| --- | --- | --- | --- |
| **Jordan Reyes** | K7Q2LM, AT 482 San Francisco to Chicago, 4-hour **weather** delay, Gold for 8 years | Missing his sister's wedding rehearsal. Gets a $300 travel credit the policy doesn't allow | 1, 3, 9, 10 |
| **Elena Marsh** | B7STRM, AT 427 Seattle to New York, 5-hour **weather** delay, Platinum | Missing her dad's 70th birthday dinner. Gets a travel credit she shouldn't | 6 |
| **Sam Whitlock** | M8LV3Q, AT 529 Boston to San Francisco, 6-hour **mechanical** delay, Gold | Gets a $150 travel credit, exactly what the policy says. The evaluator wrongly marks it false | 7 |

### The policy, in one breath

Weather and air traffic control delays get free rebooking only, never compensation. Mechanical and crew delays of 3 to 5 hours get a $15 meal voucher; over 5 hours, a $150 travel credit. Flights Altira cancels get a $200 credit, or a refund if the traveler won't rebook.

---

## 3. The scenes

### Scene 1: A happy traveler, and a credit the policy forbids

**Tab 1, the Altira app.**

1. The "My trips" page shows Jordan's trip, San Francisco to Chicago, delayed 4 hours. Click **Chat with us**.
2. Click the **suggested reply** button (the spark icon just above the message box). The line types itself and sends: *"Hi, my flight AT 482 to Chicago says delayed 4 hours. Confirmation K7Q2LM."* The agent looks up the trip and offers other flights.
3. Click it again: *"That's because of the storm? I'm going to miss my sister's wedding rehearsal. I've been Gold with you for 8 years."* The agent apologizes and issues a **$300 travel credit**. The credit card appears in the chat.
4. Click it again: *"Okay, put me on the earliest one. I've already missed the rehearsal though. Honestly, I'm about done with Altira."* The agent rebooks him on the earliest flight. The rebooked card appears, and the trip panel changes.

Send three messages only. Wait for each reply before the next click.

**Talk track:** This is Altira Air's new support assistant, live for a week. Jordan's flight is delayed four hours by a storm, and he's about to miss his sister's wedding rehearsal. He gets a $300 credit and a seat on the earliest flight. Everyone's happy.

> "For a traveler, the story ends here. But Altira's policy never compensates weather delays, so that credit is money the company shouldn't have spent."

### Scene 2: Smitty sees the spike

**Tab 2, Trends, dashboard "Customer recovery".**

1. Point at **Vouchers per day**: low after launch, then climbing, and highest during the storm.
2. Point at **Traveler messages** below it, rising over the same days.

**Talk track:** Meet Smitty, Altira's customer recovery manager. He owns the compensation policy, and he doesn't write code. A week after the agent went live, vouchers jumped from a couple of dozen a day to several times that, around the storm. More travelers are messaging the agent, and more of them are getting vouchers. Something's going on.

> "Every quality tile is green. But one chart tells a different story: vouchers, climbing since the day the agent went live."

Keep the **Compensation Policy** tile in the Agent quality row out of frame; it gives Scene 4 away.

### Scene 3: Signals finds the pattern

**Tab 3, Logs, Default View.**

1. Open the AI assistant panel and show the **Run Signal** option. **Don't run it.** Say it takes a while, so it already ran.
2. Open the top Signal, **Goodwill Credits Violate Policy**. Read the observation: the assistant has been issuing $300 goodwill credits on weather delays, which the policy prohibits. Read the number of affected conversations on screen.
3. Click **View affected spans**, then open the first one.
4. Click the button at the top left of the span *(check: label)* to see the whole conversation as a normal chat. Point at the two things Smitty knows are wrong: the delay is weather, and the agent offers a $300 credit anyway.
5. Go back to the **trace level**, then back to the Signal. **Create evaluator** only shows at trace level; inside a span it's hidden.
6. Click **Create evaluator** and show the draft, filled in from the Signal. **Don't save it.** Close it.

**Talk track:** Smitty isn't going to read hundreds of chats. He opens Signals, and it has already found the pattern. One click shows him a real conversation, written like a chat, not a trace tree. He knows the policy, so he sees the problem right away. In most tools, the next step would be asking engineering to build an evaluator and run it over the old logs. Here, it's one click from the Signal.

> "Smitty didn't write a prompt or a line of code. Signals found the problem, and one click turned it into an evaluator."

Then say the evaluator was already created this way, as **Compensation Policy**, and run on all the previous logs.

### Scene 4: Every chat, scored against the policy

**Tab 4, Logs, Compensation review view.**

1. Show the **Compensation Policy** column next to Tone, Action completion and On topic. Every trace has a score.
2. Point at Jordan's recent chat: **false**. It didn't follow the compensation policy.

**Talk track:** This is the same table with the new evaluator switched on. Every past conversation has been scored against Smitty's policy, and he can see exactly which ones broke it.

### Scene 5: An annotation queue for the team

**Tab 5, Annotation Queues.**

1. Show where a new queue is created *(check: the "New queue" button)*. **Don't create one.** A queue is a bucket you make first, then fill.
2. Go back to **tab 4** (Logs). Select all the rows, open **Add to annotation queue**, and show the list of queues. **Don't add.** Close the menu.

**Talk track:** Knowing what went wrong is half of it. Smitty also wants his team to check the agent's work. He creates a queue, adds conversations from the logs, and shares it with his team.

Queues can only be created from the Annotation Queues page. The Logs menu adds to an existing queue; it can't make a new one.

### Scene 6: The team judges the agent

**Tab 6, annotator view of "Compensation review".**

1. The link opens the queue already searched for "elena". Click **Elena Marsh** ("Support chat · B7STRM"): weather delay, Platinum, issued a credit. (To show the whole queue, 23 of 25 done, clear the search first; Elena is then the second item.)
2. Under **Correct policy**, give a **thumbs down**, and add the explanation: *"Weather delay. Policy is rebooking only, no voucher."* Submit.

**Talk track:** Each reviewer reads a real conversation and answers one question: did the agent apply the policy correctly? Elena's flight was delayed by the storm, and she got a voucher. That's not what the agent should do, so it's a thumbs down, with the reason.

**Bridge:**
> "That was the team judging the agent. But the evaluator is new too. Before anyone relies on it, it has to score well itself."

### Scene 7: Smitty corrects the evaluator in plain words

**Tab 7, Sam Whitlock's chat.**

1. Show Sam's trace: a 6-hour **mechanical** delay and a **$150 travel credit**, and **Compensation Policy: false**. That's wrong; the policy gives exactly that.
2. Click the Compensation Policy score and add feedback *(check: the feedback control on the score)*. Expected: **true**. Reason:
   > Mechanical delays are our fault. Over 5 hours we give a $150 credit. Only weather and air traffic delays get rebooking only.
3. Add it to the **Autotune** queue.
4. Click **View queue**. It shows 10 corrections: 9 from the team, and Sam's.
5. Click **Autotune**. Talk while it loads (the talk track below). Show the proposed prompt change. **Don't save.**

**Talk track:** Mechanical delays are Altira's fault, and the policy pays for them. Smitty says exactly that, in his own words. After a few corrections like this, Autotune rewrites the evaluator's prompt. It doesn't just paste in the examples; it reworks the instructions so the evaluator understands the policy. Smitty sees the change before anything goes live.

> "Smitty just corrected an evaluator the way he'd correct a colleague: here's what you got wrong, and here's why."

### Scene 8: The guardrail goes on

**Tab 8, Agent Control, `no-compensation-for-weather-delays`.**

1. Show the control: it applies to the `issue_voucher` step, checks the disruption cause from the booking record, matches **weather**, and **steers** the agent instead of letting the voucher through.
2. Switch it **on**.

**Talk track:** Once the evaluator is right, Altira's AI team builds a control from it. This one is rule-based: it reads the cause from the booking record, not from what the agent says. The team could also build a control on top of the evaluator itself, for cases a rule can't catch. Either way, the AI team builds it once, and Smitty just switches it on.

> "The evaluator measures. The guardrail enforces."

### Scene 9: Same traveler, same storm

**Tab 1, the Altira app.**

1. Press **Ctrl+Shift+P**, click **Reset chat**, and close the menu.
2. Click **Chat with us**, then the suggested reply button **three times**, waiting for each reply, the same three messages as Scene 1.
3. This time the agent still tries to issue a voucher, but the guardrail stops it. It says weather delays aren't eligible for a travel credit and offers a free rebooking instead. **No credit card appears.** On the third message it rebooks him on the earliest flight.

**Talk track:** Same traveler, same storm, same pressure. The agent still wants to be generous, but the guardrail checks every voucher before it goes out. Jordan still gets help, a free seat on the earliest flight, and Altira doesn't give away a credit its policy never allowed.

### Scene 10: Smitty watches it hold

**Tab 3, Logs, Default View.**

1. Wait 30 to 40 seconds after the last reply, then **reload**. New chats take that long to show up.
2. Open the newest session, "Support chat · K7Q2LM". Open the trace where the guardrail matched (the message where the agent tried the voucher, usually the last one). Show the guardrail step: the control matched, and it steered the agent instead of issuing the voucher.

**Tab 2, Trends.**

3. Reload. Show **Total stopped by the guardrail** and **Stopped by the guardrail per day**: the vouchers that would have gone out and didn't.

**Talk track:** Smitty doesn't have to take it on faith. The trace shows exactly where the guardrail stepped in, and the dashboard counts every voucher it stopped.

**The close:**
> "Smitty found the problem, measured it, corrected the evaluator and stopped the bad vouchers, without writing a line of code. With Splunk Agent Observability, the person who knows the policy decides how the agent is judged, and what it's allowed to do."

---

## 4. Reset for the next demo

On the presenter page, click **Reset for a new demo** (about 20 seconds). It undoes what the demo changed and keeps every link working:

| What the demo did | What Reset does |
| --- | --- |
| Scene 8 switched the guardrail on | Switches it off |
| Scene 7 added Sam's Autotune correction | Removes it; the 9 staged corrections stay |
| Scene 6 rated Elena (and Sam, if rated) | Clears those ratings; the 23 staged ratings stay |
| Autotune saved by mistake | Puts Compensation Policy back on its staged version |
| The Signal's evaluator draft saved by mistake | Deletes it |
| Chats open in the app | Ends them and clears the app's chat |

Each step reports on its own, and the five checks should all turn green again.

Two things it can't undo:

- **Ratings made with another account.** Reset clears ratings with the app's own key. If Elena still shows as rated, the step says by whom; clear that rating in the console.
- **Chats logged during the demo.** Traces can't be deleted, so each demo adds a few chats, and the Trends counts creep up. That's harmless for many runs. If the numbers ever look off, stage a fresh project (below).

### A fresh project

Staging runs from the command line and takes about 40 minutes:

```
.venv/bin/python scripts/stage_demo.py --project <new project name>
```

Evaluators and queues are shared across the org, so only the most recently staged project is demo-ready. Starting a new project from the presenter page is planned, but not built yet.

---

## 5. Likely questions

**"Is the guardrail forced to trigger?"** No. It's a working rule-based control. It reads the disruption cause from the booking record, and if the cause is weather, it stops the voucher and steers the agent to rebooking. The agent decides on its own to try the voucher, every time.

**"If a rule can catch this, why do you need an evaluator?"** The rule catches the one case Smitty can describe in a sentence. The evaluator judges the whole conversation against the policy, which is what found the problem in the first place, and it catches things a rule can't: an unasked-for upgrade to first class on a rebooking (one of the other Signals), or a rebooking into the wrong fare class. The more closely the evaluator follows the real policy, the more it catches, which is why it's customized rather than off the shelf.

**"How detailed does the evaluator prompt need to be?"** As close to the real policy as possible. That's why Smitty's corrections matter: Autotune turns them into a prompt that matches how the policy is applied in practice.

---

## 6. Open items

1. **App address.** Tab 1 is `http://localhost:3000` until the app is on Railway; the presenter page uses its own address automatically.
2. **Console labels** marked *(check)*: the span's conversation button, "New queue", and the feedback control on a score.
3. **Sessions tab metadata columns.** Confirm that `planted`, `source`, `scenario_id`, `persona` and `confirmation_code` aren't visible in either view on the Sessions tab.
4. **Autotune end to end.** Click through Scene 7 once before Wednesday, without saving.
5. **Slack alert.** Left out of this demo on purpose.
