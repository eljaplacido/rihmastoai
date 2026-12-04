# Insights: health to token usage, from the records

Insights shows how the projects and their agentic work are doing, in seven dimensions: **health,
compliance, governance, security, context drift, QA and usage**. Open **Insights** in the sidebar for the
whole factory or one project, or a project's **Insights** tab. The same figures are on the command line
(`rihmasto insights`) and can be exported to your own observability tools. The page, the tab and the
Insight widget come with the **Build and gate** module ([use only what you need](use-only-what-you-need.md));
the command works whatever modules are on.

Three rules hold everywhere:

- **Every number is counted from the records** (the project ledgers, the canons, the projects' own files and
  Gnomon's own audit trails). Nothing is estimated, sampled or modelled.
- **"Not measured" is never zero.** A figure with no record behind it says *not measured*, why, and how to get
  it measured. An export leaves its value empty and gives it no data point.
- **Every tile and chart has one plain line**, computed by a rule from its own figures: a change against the
  window before ("Builder prompt tokens doubled against the week before (24,000 against 12,000): 3 tasks
  needed 5 or more rounds"), the largest item of a list with its share, the oldest card waiting. No model
  writes these lines (`kernel/insights/lines.py`).

## Your lens: the questions your persona asks (FR-INS2)

Insights opens on **your lens**: the questions your persona asks, each answered from the records in one plain
sentence, with its **impact** and **the one action that moves the needle most**. Switch the lens with the row at
the top (business owner, product owner, developer, IT and admin, operations, compliance, tester, AI architect; a
stakeholder or concept evaluator reads the business owner's). A project's **Insights** tab asks the same questions
about that project only.

| Lens | Its questions |
|---|---|
| Business owner | Which projects are at risk, and why? What waits on me? What does the AI cost (a floor when some runs have no price)? What changed since last time? What one thing moves the needle most? |
| Developer | What really fails in the build and tests? Which code areas change most, and which carry findings? What infrastructure does the code depend on? What changed since last time? |
| IT and admin | What runs where, and is it checked? Which checks cannot measure, and why? Are the security findings real? What changed since last time? |
| Product owner | How much of what is stated has a test, and how much is proven? What changed, and was it validated since (a play-test, a Try it or a test run)? Which open decisions miss a viewpoint? What is still open from earlier tests and players? What one thing moves the needle most? |
| Operations | What runs live, and is any of it down? Which incidents are open, by cause, and how fast are they resolved? Which automations failed or did nothing? Which checks cannot measure, and why? |
| Compliance | Are the compliance basics in place (licence, personal-data note, security policy)? Which criteria are proven, which only claimed, which not measured? Is the record intact, and were the approvals real judgement? Which open decisions miss a viewpoint? |
| Tester | What should I play-test (a game) or try today? What is still open from earlier tests and players? Which build am I testing, and is it green? |
| AI architect | Where do the tokens go, and how much runs locally? Do agent runs converge, or keep going round? Can every coding agent hear a nudge? What does it cost? |

Every row under an answer opens its records, or the drill drawer with the record, where it is and what to do.
The action is a fix Rihma applies on one signed confirmation, the place where it is done, or the play-test record.
A question whose records are missing says so and offers the fix; nothing is shown as zero. An answer that shows a
problem always offers a way to act: Rihma's fix when it has one, else the page where it is done.

**Do agent runs converge?** (FR-INS2-AC-8, the AI architect's) reads the gate's rounds in the last 30 days: how
many tasks passed the gate in the first round, how many needed three or more (the worst named, with its project and
rounds), how often the verifier disagreed with the tests and how many reruns were flaky. Each task with two or more
rounds is a row opening the task. With no build through Rihmasto's gate in 30 days it says not measured, and how to
measure it (an adopted project's own CI is not counted here); never 0. Every round after the first spends the
tokens again, so its action is Agent operations' retries fix when there is one.

**The product owner, operations and compliance** (FR-INS2-AC-9) read their own lens. The product owner's trace is
the funnel stated, has a test, proven; what changed is each area's last 7 days and whether it was validated since.
Operations reads the probes and destinations, the incidents grouped by cause with their median time to resolve and
each automation's runs (ran, did nothing, failed). Compliance reads the assessment's basics, the criteria proven
against claimed, the ledger's integrity and how decisions were judged. Anything not recorded says not measured with
its fix.

**Judgement quality** (FR-JDG1) heads the business owner's, the product owner's and compliance's lens: whether
decisions are judged or rubber-stamped (how many were revised or rejected, how many were approved in under a minute
without a note) and the open decisions that miss a viewpoint, each opening its card on Decide. With no decision
recorded it says not measured. For the other lenses it stays under All figures.

**Your fix queue** (FR-FIX1-AC-9) sits under the questions: every fix Rihma suggests, ranked by **impact** (its
priority, how many projects it reaches and how busy they were in the last 30 days), grouped **Set up measurement**
and **Fix in the project**. Your own come first with **Apply** (the same signed confirmation as Rihma suggests; a
critical fix goes to one project at a time); the others stay listed with who confirms them, never hidden. The same
is `GET /api/fixes/queue?persona=&project=`.

**What changed since last time?** (FR-INS2-AC-7) compares the project's latest assessment with the one before:
the findings **new**, **resolved**, **still open** and **no longer measured**, the ones whose **severity changed**
and the checks whose verdict moved, each with its title and severity and a link to the project's Assessment. Across
projects it lists the projects that changed, the one with the most new findings first. With one assessment, or
none, it says not measured and why, and offers to run the assessment: the next one is compared with this one. The
same is served on `GET /api/projects/<pid>/insights/since`.

**Now vs should** sits under the questions, **by perspective** (FR-INS2-AC-2): security, CI/CD, maintenance,
compliance and architecture (from the latest assessment), **own tests** (the tests check as Health's cause says it:
a run that could not start is not measured, never failing; else whether a test command is stated), **infra / IT**
(the project's IT check set: enabled of total, and failing) and **spec & trace** (the alignment's last read, the
contract's criteria proven and the stated requirements that name a test). Your lens's perspectives come first: a
business owner reads security and compliance, a developer own tests, CI/CD and maintenance, IT infra and CI/CD,
compliance compliance, security and trace, a tester own tests and trace, an AI architect architecture and trace.
Across projects the rows are the projects, worst first; on a project's Insights tab the rows are the whole project
and then its **code areas** (the twelve with most files, and any area a finding points into: a finding goes to the
area that is the longest prefix of its file). Own tests, infra and trace are given per area where they can be
(a test folder, the parts deployed from it, the requirements stated in it), else "not applicable" with why. Each
row has its commits of the last 30 days (the weeks before against the last 7 days) and its overall state. A
perspective never set up says **not set up**, with its fix; nothing is shown as zero. When no cell is measured
(projects with no code yet: every cell not applicable), the line says *nothing measured yet* with the first
cell's reason, never that all is as it should be. A cell opens its reason, its
records and its fix; **As a table** is its table twin, and **Set it up for me** applies the fixes for the gaps. The
same is served on `GET /api/insights/matrix?persona=&project=`.

**By area**, folded under it, is every area's own verdict (Health, the agent swarm, Data and context,
the Knowledge graph, Project status, and any area added later) for every project, your lens's columns first. It is
the scorecard's aggregate, never a second computation. Insights adds only two columns of its own: **What runs
where** (what a project's files say it runs, and whether a check watches each part) and, for a game, **Play-test**
(whether what changed was played since). A cell opens its reason, its records and its fix.

**What runs where** (developer and IT, on a project): one row per part its files say it runs: Terraform with its
cloud and environments, a database module, a multiplayer server (a container or Compose file that names a
multiplayer backend), a game's network code, a deploy workflow (a placeholder step is quoted with its line, any key
on it masked), deployment notes. A part is checked only when a check that watches it measures: a check turned on
that has not run, or cannot measure yet, is said as "on, not measuring yet". Files under example, demo, hand-over or output folders are left apart. "Build the IT checks
from what it really runs" and "Turn on the IT checks for what it runs" are Rihma's fixes for what nothing checks.

**Security** follows Health's judgement: the secret-scan hits Health kept, or the latest assessment's secret
findings judged by the same rule and your marks, so a test fixture is never counted as a leak; the other security
findings (a container that runs as root, SQL built from strings) are listed with their file and line.

**The play-test map** (tester, on a project): the parts of the game, grouped by the file that states their
behaviours, the ones changed since they were last played and with open issues first, then those that failed in
play (until a later play-test passes); the build under test and whether its tests are green (a run Health judges
failed for a setup cause, such as tests started from the wrong folder, says its tests could not measure, not that
the build is red); the Try it checks not proven yet; and what players and users reported once the
Delivery square collects it. A part opens its behaviours to check in play and its open issues. **Record a
play-test** keeps your verdict (passed in play, failed in play, could not check) with notes in the project's own
record, signed; nothing is written into its folder. With no requirement source mapped, the map shows the code
areas that changed and how to map one.

**Set it up for me** (on a project's Insights tab, its Overview and each row of the Projects page) applies every
fix Rihma has for the project in one signed batch; untick any to leave it out; a critical fix stays apart. Home
shows, for your lens, how many projects stand where in each area, each linking to that area's own matrix.

Ask Rihma answers the same: each answer's own question (its Ask Rihma button), "which project is in the worst
shape?", "what does the tester see?", "what does the IT person see for <project>?", "how do my projects stand now against what they should
be?", "what should I play-test today?", "what infrastructure does <project> run?", "set it up for me", and "I
played <part>: it failed, ..." (proposed as a signed play-test record). "What changed since last time?" (or "since
the last assessment", "mikä muuttui") gives the counts, the first three new findings and what was resolved, and
offers to open the first new finding, or to run the assessment when there are fewer than two. "How does security
stand across my projects?", "now vs should for compliance" and "which areas of <project> need what?" name the worst
cells with their reasons and propose the first one's fix (signed once), the operation that sets it up (run the
assessment, read the repository for alignment) or take you to its records; with nothing measured, they say *not
measured* with the first cell's reason ("no code to assess yet: attach or adopt its repository first") and take
you there. "What changed since last run" stays the Board's answer about the code.

## Using the page

The seven dimensions are under **All figures**, below your lens. One row above everything it scopes:

- **Dimension**: health, compliance, governance, security, context drift, QA or usage.
- **Window**: the last 24 hours (hourly columns), 7 days or 30 days (daily), or all records. A tile compares
  with the window of the same length before it; "all" has nothing before it.
- **Scope**: the whole factory or one project (a project's own tab is fixed to it).

Then the stat tiles (value, the comparison, a status with its icon and word where the figure means good or
bad, the line, and **Open the records** where there is one place to look), the charts (each with a table
view: the button beside its title), and **Not measured here**: what this dimension cannot count in this
factory, why, and how to get it counted.

**Pin to Home** on any tile adds it to your Home layout for the lens you are in, as an *Insight* widget.
It is saved with your layout and can be resized, moved or removed like any widget.

## What each dimension counts, and where from

| Dimension | Figures | Records |
|---|---|---|
| Health | projects at risk or off track; the longest time without a recorded step; failures in the window; each enabled check's last result (failed, passed, not measured); probes of what runs | `kernel.status.health`; each ledger's last record; `apparatus_failure`, `release_failed`, `probe_failed`, `gnomon_run_not_ingested`, `security_scan_refused`, `upstream_sync_failed`, `embed_triage_failed`, `merge_rejected`; each enabled check's last `check_ran` (`kernel.checks.last_results`); `ops/tick.json` and `probed` |
| Compliance | posture kept; what a posture requires that is missing (a scan, a red-team layer, an evidence pack); criteria proven; required scans present; accepted risks in force and their days left; overdue assumptions | `kernel.posture.track_posture`, `kernel.posture_rules`; `kernel.status.evidence`; `security/*.json`, `security/acceptances.json`, `risk_acceptance_expired`; the canon's assumptions |
| Governance | decisions, by a person, by delegation (DL-n) or by an automation; share decided by delegation; time to decide (card created to decided, median); cards waiting and their age; autonomy holds; autonomy cap hits; delegations in force; ledgers whose hash chain verifies | `canon/decisions.json` and the cards; `go_ahead_asked`; `autonomy_capped`; `delegations.json`; `kernel.ledger.verify` against the cockpit's kept head |
| Security | open findings and those at error; gate blocks; open findings that name a secret, credential, password, key or token; red-team findings; confidential projects, refused hosted calls and roles worked by rule | each tool's latest SARIF scan per scope (`kernel.security.findings`); `security_gate`; `security_scan` counts over time; the red team's own tool name; `confidential_refused`, `confidential_by_rule` |
| Context drift | merges since the spec was written; requirements without a verified or held-out criterion; contract revisions since the last release; repository drift; canon contradictions; assumptions settled; runs that trimmed their context, and the largest prompt against the window | `spec_written`, `merged`; `kernel.status.evidence`; `contract_compiled` after `release_started`; the drift of each project's latest `alignment_scanned`, with `alignment_accepted` and `alignment_rejected`; `kernel.insight.alignment`; each `gnomon_run`'s context window and trims, and the `model_call` prompt sizes in its trail |
| QA | gate pass rate; rounds per task; first-round passes; fail-first held; verifier disagreements (the tests and the independent verifier differ); holdout pass rate; flaky reruns | `gate` verdicts and signals; `holdouts_run` and release holdout steps; `reflex_retry` |
| Usage | tokens (prompt and completion) and cloud cost, per project or task, role, model, endpoint and runner, local against hosted, over time; model runs; tool calls, and by tool; skills used; compactions; accepted skills; capability faces started | `gnomon_run` for builder cells, `model_run` for the analyst, holdout author, verifier and assistant (`kernel/model_usage.py`), and a `runner_run` another harness records; each run's own Gnomon trail `<lane>/.gnomon-audit/<session>.jsonl`; the audit kinds `tool_call`, `skill_use`, `context_mask`, `checkpoint`; `.gnomon/skills/*.md` on the product's main; `capability_served` |

Cost is priced from `kernel/prices.json` when the run is ingested. A local model costs no API money and its
tokens count as local. A run whose model has no price makes the cloud cost *not measured*, and the tile says
the priced part beside it.

## What is not measured, and how to measure it

| Not measured | Why | How |
|---|---|---|
| Tokens of a role with no run in the window | each role's run is recorded in the project's ledger when it happens (`gnomon_run` for builders, `model_run` for the others); a run outside a project (a factory-wide question to Ask Rihma) goes to the factory's own ledger | run the intake, the spec, the holdouts, a gate or Ask Rihma on the project |
| Which tools a run called | its trail is no longer in the lane (lanes keep trails across leases, not forever) | keep the lanes' `.gnomon-audit` folders, or export each trail with `gnomon audit show` |
| Proposed skills (`skills/proposed`) | a proposal waits in the lane that wrote it, and a lane names no project | review with `gnomon skill list` in the lane; an accepted skill is counted on the product's main |
| Calls to a running capability's MCP or API face | a face answers outside the ledger; the ledger records that it started, with its proof | your gateway's or the face's own metrics, in your observability tools; the capability gateway's audit counts what it routed |
| Test counts over time | the gate records each signal's verdict, not how many tests ran | your CI's own test reports |
| Which criteria changed since a release | a contract record names its revision and counts, not the criteria it changed | compare `rihmasto contract export` at each release |
| Checks, repository drift | not measured before a check enabled on Health ran, or before the repository was read on the Alignment tab | enable a check (`rihmasto checks enable`), or read the repository (`rihmasto align <pid> --scan`) |
| Background jobs started in the cockpit | they live in the cockpit's memory while it runs | the Jobs page |

## On the command line

```
rihmasto insights                              # every dimension, the whole factory, the last 7 days
rihmasto insights <pid> --dimension usage --window 30d
rihmasto insights --dimension qa --json        # the read model as JSON
rihmasto insights since <pid> [--json]         # what changed since the last assessment (not measured with one)
rihmasto insights matrix [<pid>] [--persona compliance] [--json]   # now vs should by perspective
rihmasto insights causes [<pid>] [--json]      # the open incidents grouped by cause, worst first
rihmasto insights causes-resolve <group> --note "fixed upstream" --person you --persona it   # signed
```

The reads record nothing. `causes-resolve` resolves a cause group through the same rule as Self-healing's
Resolve all (FR-HEAL1-AC-14): signed by the person and persona, and with `--anyway` (and a note) it closes those
whose check still fails too (FR-INS2-AC-12). A project whose id is one of these words is named with `--project`.

## Exporting to your own stack

Rihmasto is the system of record for decisions and evidence, not for telemetry (D-0017). It keeps the figures
it needs to keep its own promises and hands the rest to the tools your team already runs.

```
rihmasto insights export --format json      --out insights.json
rihmasto insights export --format csv       --out insights.csv   --window 30d
rihmasto insights export <pid> --format otlp-json --out insights.otlp.json
```

In the cockpit, **Export** beside the filter row saves the same file for what is on screen. Nothing is sent
anywhere: you send the file on with your own collector or tools.

- **json**: the read models as the cockpit reads them.
- **csv**: one row per figure (each tile, and each chart's rows and series) with its unit, basis and, when it
  is not measured, why. A figure not measured has an empty value.
- **otlp-json**: the OTLP/JSON encoding. `resourceMetrics` holds one gauge per measured tile, named
  `rihmasto.insights.<dimension>.<key>`, with the scope, project and window as attributes. `resourceSpans`
  holds one span per model run in the window, named and attributed by the OpenTelemetry GenAI semantic
  conventions: `gen_ai.operation.name` (`invoke_agent`), `gen_ai.agent.name` (the role),
  `gen_ai.request.model`, `gen_ai.usage.input_tokens` and `gen_ai.usage.output_tokens`, with the project,
  task, round, endpoint, runner and priced cost as `rihmasto.*` attributes. A run's record gives the time it
  was ingested, not its duration, so its span starts and ends there. A collector's `otlpjsonfile` receiver,
  or an HTTP POST of the file to your collector's `/v1/metrics` and `/v1/traces`, takes it from there.

## What a chart means (FR-VIZ2)

Every chart of the cockpit, here and on Agent operations, Where the work went, Health and the other pages, ends
in one **What it means** line. The charts whose API states its impact (the cost and the tokens of the AI helpers,
Where the work went, Insights' usage) carry the server's line (`kernel/chart_impact.py`): a threshold crossed, the
trend from the first measured point to the last with its share and whether that is the good direction, the
largest bar and its share, and the fix where a move goes the wrong way. Any other chart gets a neutral line from
its own numbers (`cockpit/static/chart_impact.js`), so no chart is silent. A point not measured is counted apart,
never as zero, and fewer than two measured points say "not enough data to say yet".

Ask Rihma "what does this chart mean?", "what does the cost chart tell me?", or use **Point & Ask** on a chart:
Rihma answers with the same line, Take me there to the chart's page and the fix proposed where there is one.

## Asking Rihma

Ask "where do I see token usage?" or "show me the context drift" and Rihma takes you to Insights. Its picture
of the factory carries a few key figures per dimension (figures only: no project title, no insight line and
no decision's reason; with a project open, only that project's).

## External research (FR-RSH1)

The **External research** card (Insights for Rihmasto itself, a project's Insights tab for that project) reads public
sources for a topic and says what is new since the last read, each recommendation with its address:

- **Sources** are platform-wide, for every project: Gnomon's releases, the MCP specification's releases, the OWASP
  Top 10 for LLM applications, the OpenTelemetry GenAI conventions and the Python packaging advisories, plus any IT or
  the AI architect add (signed). A project's declared Python dependencies are also asked of OSV. A confidential
  project does no research at all.
- Each source is read over https only, at most 512 KB in 15 seconds, with no redirect to another host and no cookies
  or keys. Its hash and entries are kept; a source that cannot be read is **not measured** with why. On a machine that
  must not reach out, IT sets `RIHMA_RESEARCH_FETCH=off` and every run says so.
- **Read the sources now** writes a report: its mode chip says **Read by rule** (each new entry a recommendation,
  ranked by what the project is made of), **Summarised by a model** (the cockpit's model; any reference outside the
  fetched addresses is dropped and counted) or **Not measured** (no source could be read). "Nothing new since <date>"
  is a real answer. Each report lists its sources: address, when read, changed, unchanged or not measured.
- **Schedule weekly** sets an automation you own (`run_research`, every Monday 06:00 UTC); the topics and the schedule
  are this project's.
- **Turn into proposal** files one recommendation as a signed change card; nothing is applied automatically. On
  Rihmasto itself, a new release of what it runs on recommends checking Rihmasto's pinned version.

Ask Rihma: "what's new upstream?", "what's new in MCP?", "run research on models", "schedule research weekly", "when
did research last run?", "what failed to fetch?" and "stop reading <source> in research" (IT or the AI architect).

## Clarity by view (FR-CLR1)

Every view of the cockpit is scored against seven criteria, read from the cockpit's own files: its purpose said in a
person's words (R1), something to do there (R2), an empty state in words (R3), platform-wide or this project's said
(R4), not measured never shown as 0 (R5), Ask Rihma doing or reading it by rule (R6) and a guide (R7). The
**Clarity by view** card on Insights (for the developer and the AI architect) lists the views that miss one, least
clear first, with the one next step. `python tools/view_rubric.py` prints the same table (`--json`, `--view <id>`).
Ask Rihma: "how clear is the Health view?", "which views are unclear?" or, from any view, "why is this view
confusing?"; it proposes filing the gaps as feedback, tracked to the commit that fixes them.
Each lens's questions are answered by rule too: "what does the product owner see?", "what does compliance see?",
"do my agent runs converge?", "are we rubber-stamping?", "which viewpoints are missing on C-12?", "what should I
fix first as IT?" or "my fix queue". Each answer carries its next step: the fix proposed for you to confirm, or Take
me there.

## Reporting an issue from a play-test (FR-INS2-AC-10)

On the play-test map, **Report an issue** (in its header, on a part's row, and offered right after a failed
play-test) files what went wrong as a **defect card for the developer**, tied to the part and the build under test,
signed with your name and persona. The part's row then shows it as **reported**, with the card's state now, and
the map lists every issue reported from play. Whoever records a play-test may report one; the text is kept to 2000
characters, an unknown part is refused, and nothing is written into the project's folder. Ask Rihma takes the same:
"report an issue in the ford: the followers get stuck at the bank" proposes it for you to confirm ("report a
play-test issue: ..." for the whole build; in a game "report an issue: ..." is one too, elsewhere it stays Report a
change). The route is
`POST /api/projects/<pid>/playtest/issue` `{subsystem, text, person, persona}`.

## For agents (MCP)

`rihma_insights` returns the project's figures and, with `persona` (or the bridge's own persona), that persona's
lens: each question with its answer, state, impact and next action (FR-INS2-AC-11).
