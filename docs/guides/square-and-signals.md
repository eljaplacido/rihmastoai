# The Square: where your users talk, and what they say

A **signal** is anything someone outside the build, or the running system, says about a product: a player's report,
a tester's playtest note, an issue someone filed, an incident where it runs, a report about Rihmasto itself. Most
projects already keep these somewhere. The Square finds those places, collects them on your confirmation, groups
what people say into themes you can turn into changes, and follows each report until its fix runs.

You do not type signals in. Rihma asks where to collect them, people's own words first, and does it. Adding a need
by hand is still there, folded under **Add one by hand**, for what arrives in a meeting or a call.

The code is [kernel/signal_detect.py](../../kernel/signal_detect.py) (what is found),
[kernel/signal_found.py](../../kernel/signal_found.py), [kernel/signal_sources.py](../../kernel/signal_sources.py)
(what is collected), [kernel/signal_adapters.py](../../kernel/signal_adapters.py),
[kernel/signal_themes.py](../../kernel/signal_themes.py), [kernel/signal_view.py](../../kernel/signal_view.py),
[kernel/signal_loop.py](../../kernel/signal_loop.py) and [kernel/signal_try.py](../../kernel/signal_try.py);
the page is [cockpit/static/square_signals.js](../../cockpit/static/square_signals.js).

## Where your users are heard

Each project is read for the places its users already talk, by rule and without a model, in six families:

| Family | What Rihma looks for |
|---|---|
| People using it | a feedback form on its website, a Rihmasto feedback chat (Settings, Embeds), store pages |
| Testers and playtests | a file of reports that says who found each (a player, a tester, a user), playtest notes, the reports testers file on Try it |
| Issue trackers | the GitHub repository it comes from, a tracker kept in the repository |
| Chat and community | a Telegram group or a Discord server its documents link to |
| Errors and monitoring | Rihmasto's incidents on it that are real failures; an error tracker its code uses |
| Rihmasto feedback | on Rihmasto's own project: everything reported about Rihmasto (Your feedback) |

The grid at the top shows every project against these: **ok** (collected, with how many are open), **suggested**
(found, not collected yet), **unavailable** (found, but IT must set a secret or an address first, or Rihmasto has no
reader for it yet: the cell says which and the steps), **failing** (its last read failed, and why), **paused**
(stopped by a person), **missing** (it should hear from these users and nothing is found: the cell says how to
start) and **not applicable**. A file of reports where the build's own agents found most records counts only what
people found; the rest belongs to Health and Findings. An incident that is a set-up gap (Health's causes) is not a
signal. Reading the project is read-only: its committed code, from git's objects, never a checkout or a write.

## Collect, on one confirmation

**Rihma suggests** on the Square lists what was found, end-user feedback first, and **Apply to all** collects it on
every project it fits with one signature. A found cell's drawer has **Collect it** for one. Collecting:

1. records the source on the project (`signal_sources.json`, signed, `signal_source_connected` in its ledger);
2. sets an automation that reads it every morning with your rights (action `collect`): it shows in Automations as
   what runs where, and can be paused there;
3. reads it once, now (`signals_read.json`, `signal_source_read`).

**Read now** and **Stop** sit on each collected source. Ask Rihma does the same: "where do my users tell me things
about Lakeside Village?", "set up signals", "collect feedback for the booking site". Rihma never sets a secret: for a
form host's webhook or a Telegram group it gives IT the exact steps.

## What it is about

Collected signals are grouped into **themes**: by the area their source names (a report's `area`, an issue's first
label, an incident's kind), else by the words they share. Each theme says how many are open and how many have no
status (a play-test note keeps none): both are left to act on, so such a theme is never shown as All fixed, it ranks
with the open ones and a change can be made from it. Open means one rule everywhere (the Board's), so the headline,
the weekly chart and the themes agree; the no-status records are counted apart. Each theme also shows its kinds, a
12-week trend and the change made from it. **Make a change** makes
one change card that names every signal it covers; when people said them, the change is the end user's, so the End
users test lane counts it. Ask Rihma: "what are people saying about X?". A signal can be marked noise (a test, a
duplicate) with why: it leaves every count, and the mark is kept with your name.

## How much arrives, and what became of it

**How much arrives** draws signals per week by family over 12 weeks; a column filters the list below to its week.
Undated signals are counted apart, never drawn as zero. **From what was said to what changed** counts arrived, in a
theme, in a change, fixed and said back, each with how it was counted: a fix the source's own record says is done
counts as fixed outside Rihmasto, so the gap stays visible. The five count-only lanes the Square used to open with are
gone: this strip is the one flow.

Said back names its basis: a person marked it told, a Try it report (or a website chat's card) decided, a report
about Rihmasto fixed **and live** in this cockpit (one fixed but not running yet is not told), an issue closed on its
tracker (GitHub notifies whoever opened it), or a need logged on the Square whose change was decided. Under the strip:
how many were said back, **fixed but not said back yet** (a link that shows exactly those), how many were **fixed
outside Rihmasto** (by their own record, with no Rihmasto change covering them) and the **median days from arrived to
fixed**, over the signals that say both dates; with none it reads "not measured", never 0. The stream's filters
`state=told` and `state=untold` show the same records ([kernel/signal_flow_more.py](../../kernel/signal_flow_more.py)).
Ask Rihma: "show the signal flow", "who was said back to?".

## Every signal, traced

Every signal opens its drawer: where it is kept (the file and line, or its address), how it was collected (the
source, its automation, its last read), its theme and why, and the loop from report to running:

| Step | Said from |
|---|---|
| Reported | the source's own record |
| Fix commit | the commit its record or the feedback loop names, with its words |
| CI | the CI runs Health read: the newest on a commit that holds the fix, or why CI is not measured |
| Shipped | whether its main line holds the fix |
| Running | for Rihmasto, whether this cockpit runs it; for a product, not measured until something records which version runs |

Ask Rihma: "what happened to FB-0012?", "trace SS-1:r2b.x". Your feedback shows the same steps under each report.

## Try it, per build

A project's **Try it** starts with what to test in the build you try: what people reported that was fixed in it
(the main line's last two weeks, or since the release before), grouped by theme, then what is known and open (so
nobody reports it twice), then your own reports, each with its loop. Below it, the checklist and **Report what you
saw** as before.

## Acting on signals and themes

Everything here is signed with your name and persona and kept in the project's ledger. Each act has a button on the
Square or Try it, and Ask Rihma proposes the same act for you to confirm.

**Told (Said back).** The loop of every signal ends in **Told**, read from the records and never assumed:

| Told reads | When |
|---|---|
| ok, told by a person | someone pressed **Mark as told** on the signal's drawer and said how ("replied in the issue") |
| ok, the reporter's own verdict | the person who filed a Try it report said Works now or Still broken on it; a verdict by anyone else tells the reporter nothing |
| ok, closed on GitHub | the issue was closed where they wrote it, which notifies its author |
| look | a fixed report about Rihmasto shows on Your feedback, a decided Try it report in the tester's own reports: shown, not confirmed read |
| waiting | it is not fixed yet |
| not measured | nothing records that they were told: Mark as told says who told them and how |

The flow strip's **Said back** counts the same way. Ask Rihma: "SS-1:r2 was told: replied in the issue",
"I told the reporter of tryit:C-0004", "was SS-1:r2 told?" (a question only reads).

**Reopen and not noise.** A fixed or closed signal that still happens: **Reopen: it still happens** on its drawer,
with what still happens. It reads open again until its source names a newer fixing commit. A signal marked noise that
is real: **Not noise after all**, with why; it counts again and the old mark stays in the ledger. Ask Rihma:
"reopen SS-1:r1: the boat still sinks when loaded", "SS-1:r3 is not noise after all: a real bug".

**Theme edits.** On a theme's drawer: **Rename** it in your own words, **Merge into** another theme (its signals
count there and join that theme's open change), or **Not a theme (noise)** with why: the theme and its signals leave
every count. A theme marked noise is listed under **Marked noise** in What it is about, with who marked it and why,
and **Count it again** undoes the mark. A theme whose own change is still open is decided first. An edit whose theme
is no longer found (word groups shift as signals arrive) is said, never dropped. Ask Rihma: "rename the theme boats
to Sailing", "merge boats into map", "fishing is not a theme: a test run", "fishing is a theme after all",
"count the fishing theme again".

**Every open theme a change.** **Make changes from all open themes** (What it is about) makes one change per open
theme that has none, in one signed batch; a theme that cannot be made a change is skipped with why. Ask Rihma: "make
changes from all the themes of Lakeside Village".

**Signals that join a change.** When a source is read again, new signals of a theme whose change is still open join
that change: the change names them, and the theme's row says "+N joined since". A decided change takes no new
signals; they show on the theme as left to act on.

**How much arrives.** Ask Rihma: "how much feedback arrives each week?", "is feedback growing?": this week by
family, the last four weeks, and whether it is growing, steady or fading. With nothing collected it says not measured.

**A tester's verdict, per build.** On Try it, each item fixed in the build you try has **Works now** and **Still
broken**. Still broken files a new change in your words, naming the report and the build. Only an item fixed in that
build takes a verdict. Ask Rihma: "tryit:C-0004 works now", "tryit:C-0004 is still broken in main: the boat still
sinks", and "what happened to my report?" lists your own Try it reports with their loops.

**Not fixed on Your feedback.** A feedback item read as fixed from a commit message has **Confirm fix** and **Not
fixed**. Not fixed asks what still happens first, then moves the item back to being fixed with your note. Ask Rihma:
"FB-0001 is fixed", "FB-0001 is not fixed: Start here still recaps the status".

## Where a change came from (FR-SIG1-AC-17)

A change made from a theme keeps the theme, its label and its signals. Its card in Changes says **From the Square
theme "<label>" (N signals)**, linking to the Square (`cockpit/static/change_origin.js`), and Ask Rihma answers
"Where did C-0012 come from?" with the theme and its signals and Take me there (`kernel/change_origin.py`). A change
from no theme says who filed it.
**Your verdict on each item, and many at once (FR-FBL2).** Every row on Your feedback ends with your verdict:

| The item is | You can | What happens |
|---|---|---|
| fixed | **It works, close it** | closed, the fix confirmed by you; a Done mark names who confirmed it |
| received or being fixed | **Close**, with why | closed without a fix (a duplicate, no longer relevant); a reason is required |
| closed or won't fix | **Reopen**, with what still happens | back to received with your note; the earlier fix is kept beside it and no longer read from its old commit |

Tick **Select** on open items, say why once and press **Close selected…**: one signature closes them all, each move
is in the item's history and one batch record is in the factory's ledger. An item that cannot move (fixed, or not
found) is left, with why. Ask Rihma: "FB-0012 works", "close FB-0012, duplicate", "reopen FB-0012: still empty",
"close FB-0003, FB-0004 and FB-0005: duplicates", "close the received ones that mention the map: duplicates", "confirm
the fixed ones" and "which feedback waits for my confirmation?" (the fixed items, those running here first). Each is
proposed and moves only when you confirm it. "What happened to my feedback?" ends with the next step from the list.

An agent connected over MCP files feedback with `rihma_feedback_report` (words, where, the agent and its harness): it
lands as received, signed for the agent's operator. An agent cannot confirm, close or reopen for a person.

## Who may do what

Any persona you hold on a project collects, reads, stops, makes a change from a theme and marks a signal: these write
Rihmasto's own records only. Every write is signed and in the project's ledger (or the factory's, for a need logged
by hand). The routes are listed in [cockpit/signal_routes.py](../../cockpit/signal_routes.py).

## Collected by itself: Telegram and doorbells per project

What users say where they talk is collected; **Add one by hand** stays only for what came in some other way. Two
places push to a project instead of being read every morning ([kernel/signal_held.py](../../kernel/signal_held.py),
[kernel/signal_inbox.py](../../kernel/signal_inbox.py)):

- **A Telegram feedback chat.** The bot's token and its webhook secret are **platform-wide** (Settings, Telegram, each
  by the name of the variable that holds it). Which group is a project's feedback chat is **this project's**: a
  detected Telegram group's drawer has **Read this Telegram group** for IT (its numeric chat id). From then on every
  message in that chat is kept, masked (e-mail addresses, phone numbers and secrets taken out), in the project's
  signal inbox and collected on its Square at once; a message from any other chat only reaches the agent channel, as
  before. One chat feeds one project. `GET /api/projects/{pid}/feedback-chat` says what is set and what is still
  missing, by variable name; `PUT` with `{chat_id}` (IT) sets it, an empty one stops it.
- **A doorbell for the website form.** A detected form's drawer has **Add the doorbell** for IT: its id and the
  variable its secret is in. The doorbell is bound to the project ([kernel/hooks.py](../../kernel/hooks.py), what a
  ring becomes is `project_signal`); each verified ring is kept in the project's inbox (its ids only, never the body's
  text) and collected. The reply gives the doorbell's address and the exact variable IT sets; Rihma never sets or
  stores a secret. A bad signature is refused 401 and a replayed delivery stores nothing.

Anyone else sees IT's steps and **Ask Rihma** prefilled. Once one is collected, the detected cell turns ok. Ask Rihma:
"read our Telegram group as feedback for Lakeside Village (-1001234567890)", "connect the website form of the booking
site": IT gets the operation to confirm, anyone else IT's steps.

A need logged on the Square, a doorbell, a website chat, a failing check or an automation now say the project they
are about when they know it (the signal record, [kernel/signal_record.py](../../kernel/signal_record.py)): such a
need counts on that project's Square at once (`held:S-<n>`), its kind (feedback, bug, need, question, praise,
incident, error, anomaly, review) and voice (a person, a tester, a customer, the business, a machine) kept, and its
triage routes there without matching words. Text end users type freely (an embed, a form, an e-mail, a chat, a
webhook) is masked when it arrives. An archived project takes no signals; an old `signals.json` reads the same.

## Webhook sources

**Connections, Webhook sources** lists every doorbell other systems ring (platform-wide, each bound to projects),
with its scheme, what a ring becomes and the variable its secret is in. IT adds one, binds it to a project or removes
it there, signed; anyone else reads the list. A source that becomes `project_signal` is collected on each bound
project's Square (its find reads "the doorbell <id>"). Removing one stops the Square sources that collected it; their
signals stay. The routes: `GET /api/hooks/sources`, `POST /api/hooks/sources`, `POST /api/hooks/sources/{id}/bind`,
`POST /api/hooks/sources/{id}/remove` ([cockpit/hook_source_routes.py](../../cockpit/hook_source_routes.py)); the
command line `rihmasto hooks add|bind|remove` does the same. Ask Rihma: "which webhook sources are there?", "add a
webhook source tracker with secret TRACKER_SECRET for Lakeside Village", "remove webhook source tracker".

## Look again, and Not here

What is found is kept per revision for a while, so a page's several reads read once. **Look again** (Where its users
are heard, one project) reads the project afresh, from its last synced revision, and says what is new and what is
gone since the last look; it writes nothing (`GET /api/projects/{pid}/signal-sources?fresh=1`). Ask Rihma: "look
again where users of Lakeside Village talk" proposes collecting each new place.

A find that is not where users talk (an old export, a sample) has **Not here** with why: it reads dismissed, is never
proposed again and Start here stops asking about it; collecting it later undoes the mark
([kernel/signal_find_dismiss.py](../../kernel/signal_find_dismiss.py)). Ask Rihma: "the playtest notes are not where
our players talk: an old export".

**Rihma asks first.** A project whose users or testers should be heard, that hears from none yet, and where Rihma
found a place they talk, gets a Start here step: **Hear from its users**, naming the place and carrying the fix that
collects it every morning, for that project only. It stops by itself once the project hears from its users, or once
each such place is said Not here ([kernel/start_here_listen.py](../../kernel/start_here_listen.py)).

## Move a signal to its project

A shared tracker or one chat for two games sometimes carries a report about another project. **Move** on a signal's
drawer (and **About another project?** on a need logged by hand) takes the project it is about and why, signed: a
collected signal leaves this project's counts and counts on the other's Square, its trace there says "moved from"
with who and why, and both ledgers keep `signal_moved`. A need logged by hand that waits for its triage is said about
that project; one routed already is refused with its change (decide it there, or mark it noise). Rihmasto's own
feedback stays on Rihmasto's project. Ask Rihma: "move SS-1:r2 to the ferry timetable", "S-004 is the wrong project,
it is about Lakeside Village" ([kernel/signal_move.py](../../kernel/signal_move.py)).
