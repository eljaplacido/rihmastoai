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
label, an incident's kind), else by the words they share. Each theme says how many are open (a source that keeps no
status counts as open, and says so), its kinds, a 12-week trend and the change made from it. **Make a change** makes
one change card that names every signal it covers; when people said them, the change is the end user's, so the End
users test lane counts it. Ask Rihma: "what are people saying about X?". A signal can be marked noise (a test, a
duplicate) with why: it leaves every count, and the mark is kept with your name.

## How much arrives, and what became of it

**How much arrives** draws signals per week by family over 12 weeks; a column filters the list below to its week.
Undated signals are counted apart, never drawn as zero. **From what was said to what changed** counts arrived, in a
theme, in a change, fixed and said back, each with how it was counted: a fix the source's own record says is done
counts as fixed outside Rihmasto, so the gap stays visible.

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

## Who may do what

Any persona you hold on a project collects, reads, stops, makes a change from a theme and marks a signal: these write
Rihmasto's own records only. Every write is signed and in the project's ledger (or the factory's, for a need logged
by hand). The routes are listed in [cockpit/signal_routes.py](../../cockpit/signal_routes.py).
