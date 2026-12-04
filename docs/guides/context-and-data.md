# Context and data: what Rihmasto knows, and what each agent reads

Rihmasto's agents (the intake panel, the analyst who writes the spec, the holdout author, the builder, the
verifier, Ask Rihma) each read a prompt the kernel builds from the project's records. This guide shows where to
see that: what Rihmasto knows about a project, what every agent is given right now, how large it is, what was
compressed or left out and why, and what the factory keeps on disk (FR-CTX1, decision D-0024 item 2).

Nothing on these pages asks a model or writes a record, except a clean-up a person proposes and applies.

## The Context view of a project

At the top, **Where its knowledge comes from** lists the project's sources, each with what it holds, when it was
read and how fresh it is; a row opens the drill drawer. In **Records** every count is a button: it opens the
records behind it (questions by state, decisions, cards, requirements, tasks), and each of those opens the
record with its file and every ledger step that names it. A link `#/p/<project>/context?source=<source>` or
`?trace=<id>` opens that drawer directly.

Open a project and choose **Context** (`#/p/<project>/context`). It has three parts.

**What Rihmasto knows**, the context map (`kernel/context_map.py`):

- **Sources**: the request (its kind, its length, whether it was cut), the folder's material map (how many files
  were read, summarised, listed or skipped, and how many may hold secrets and were never read), the adopted or
  attached repository and its main revision, the project's own conventions for its AI tools (CLAUDE.md,
  AGENTS.md, Cursor rules, skills), and the alignment with the repository's own specs and tests. Each says when
  it was last updated, from the ledger.
- **Records**: the questions and assumptions by status, overdue assumptions, decisions and stale decisions, open
  cards, the ledger's records and bytes with its hash chain verified now, the knowledge graph's nodes, edges and
  contradictions, the spec with its superseded versions, the contract's revision and tasks, and the model runs per
  role.
- **Freshness**: a record written before something it rests on changed is **stale**, with why. The spec is
  stale when a question or assumption was settled after it; the contract when the spec changed after it was
  compiled; a folder's material or conventions when they were not read again for 30 days.
- **Kept on disk**: the project's stores in bytes, and the holdout custody's size (never its content).

**What each agent is given**: one row per context pack, with its size in estimated tokens against its budget,
and how much of each call a prompt cache can reuse. **Open** shows the pack part by part:

| Pack | Who reads it | Built by |
|---|---|---|
| Intake panel | the analyst, as one perspective (`--target business` and so on) | `kernel/intake.py perspective_prompt` |
| Spec | the analyst | `kernel/spec.py spec_prompt` |
| Holdout author | the holdout author | `kernel/compile.py holdout_prompt` |
| Builder envelope | the builder, for one task (`--target T-002`) | `kernel/dispatch.py envelope` |
| Verifier | the verifier, for one task | `kernel/gate.py verifier_prompt` |
| Ask Rihma | the assistant, for your persona and a question | `kernel/assistant.py prompt` |
| Goal help | the assistant, for a goal | `kernel/copilot.py prompt` |
| Agent channel answer | a Rihma agent answering a coding agent | `kernel/channel_rihma.py` |
| Hand-off brief | a coding agent you hand the project to | `kernel/agent_bridge.py render` |
| MCP tools | a coding agent connected over MCP: the tool list and each tool's answer | `mcp/server.py` |

Each pack is the prompt the real code path sends next, built by the same function: the tests capture what the
code sends with a scripted model and compare (tests/test_context.py). Each part names its source, its size in
characters and estimated tokens (characters / 4), and how stable it is: **static** (the same in every call of
the role), **project** (the same for this project until its records change) or **call** (different each call).
The lane's system prompt is shown first, as the model reads it.

Every pack lists what it **leaves out, and why**: the holdout scenarios (in their custody), secret values (a
prompt names a secret's setting, never its value), other projects' cards, decision reasons, and what each role
does not need. What was **compressed** is named too: a request cut at the panel's budget, a folder's files
summarised, a snapshot fitted to its budget by whole items.

**Who sees the content.** Every persona sees a pack's parts, sources and sizes. The content of the holdout
author's pack (the criteria a holdout checks, judged out of the builder's sight) is shown to compliance and IT
only. Anything of the holdout custody is replaced wherever content is shown.

**Compression findings**: what the audit below found in this project's packs, grouped by kind and pack, each with a
proposed compression and **File as a change on Rihmasto** (see below).

## What the team told agents (FR-CTX1-AC-9)

Sometimes an agent did not know something a person knows: a term held in the project's records but in no agent's
pack (a material note, an answer), or in no record at all. The Context view's card **What the team told agents**
(`kernel/context_knowledge.py`, this project only) closes the gap:

- **Do the agents know this term?** says which packs carry it and which records hold it, and drafts a note from the
  sentences around it in the record that holds it. **Give it to the agents** fills the note in.
- A note is a term and what it means (at most 1,000 characters), with the surfaces that carry it: the hand-off
  brief and the MCP tools by default, Ask Rihma when ticked. The preview shows the brief's section **What the team
  told agents** as the agent will read it.
- Giving a note is signed by a developer, product owner, business owner or IT and recorded as
  `context_knowledge_added`; **Retire** stops giving it (`context_knowledge_retired`) and keeps it in the records,
  said retired. A note holding a credential (the secret scan's patterns) is refused and never kept.

The hand-off brief carries the section (`kernel/agent_bridge.py`), so the hand-off pack, the hand-off dialog and the
MCP hand-off tool carry it too; a note given to the MCP tools only comes in full beside the brief.

Ask Rihma does the same by rule: "Why didn't Rihma know about the pier crew?" says where the term is and proposes
**Give the agents** with the drafted note and the surfaces, to confirm; "Tell the agents that the night shift means
the 22-06 crew", "Stop telling the agents about the night shift" and "What did we tell the agents?" propose or list
the notes. Another persona is told whose act it is.

## What Rihmasto captured (FR-CAP1)

The card **What was captured** (`kernel/capture_checklist.py`, `GET /api/projects/<project>/capture`) lists every
area of the project's context: description, specs and requirements, criteria and tests, tasks, decisions, API
contracts, CI/CD, infrastructure, IDE and AI tools, team channels, user signals, where it runs, parts and machines,
and docs. Each says **captured**, **proposed** (items wait in the Alignment), **missing** (nothing found: what would
appear and how to add it) or **not measured** (no scan yet, or no repository: why), with its source, the roles it
matters to (yours first) and one next step: Read the repository, accept the proposed context items, Connect the
IDE or add a channel link. The areas and their rules are the platform's defaults; the checklist is this project's.

Reading the repository proposes the context a person accepts in the Alignment's group **Context (CI,
infrastructure, IDE, channels)** (`kernel/capture_context.py`): each CI file and its jobs and whether they run
tests, infrastructure components, the AI tools' instructions, skills, MCP servers and hooks by name only, quality
tools, architecture documents and the team's channels (`kernel/capture_channels.py`: Slack, Teams, Discord, Matrix,
Mattermost, Google Chat, Zulip, Gitter and Telegram links in the README, CONTRIBUTING, docs, issue templates and CI
notify steps). A channel Rihmasto has no connector for is said **linked, not read**; a webhook's address or a
secret's value is never kept. Accepted context feeds the context map. Ask Rihma: "What context have you captured?",
"What is missing?", "Did you capture the CI?" answer area by area with the next steps proposed.

## What each agent knows, how fresh and how deep (FR-CTX2)

Three cards on a project's Context view answer what the lists above leave open. Each reads only: names, sizes and
paths, never a part's content.

- **What each agent knows** (`kernel/context_reach.py`, `GET /api/projects/<project>/context/reach`), at the top:
  thirteen kinds of the project's knowledge (goal and request, code, rules for AI tools, own plans and
  requirements, spec and criteria, tasks, decisions, questions and assumptions, repository structure, assessment
  findings, checks and test results, integrations, incidents) against each agent's pack. A row says how many of the
  kind the records hold and where; a cell says **given** (the part that carries it, its source file and size),
  **given, cut to fit**, **held but not given** (a gap: the records hold it and the agent needs it), **not in the
  records**, **not needed** (never a gap), **on request** (the MCP tools answer it when a coding agent asks) or
  **not built yet** (the pack cannot be built yet, and why; never a gap). Which kinds each pack needs, and how a
  part's source is read as a kind, are tables in `kernel/context_reach_kinds.py`; a test fails on a part no rule
  names, so a new part is classified there. A cell opens the drawer; a held one offers **Ask Rihma how to give
  it**, answered by rule from that cell: where the kind is held, why the pack does not carry it, and the step that
  works now (open the pack; a coding agent asks the MCP tools for it). Giving a kind to a pack changes how the pack
  is built; a signed proposal for that is not offered yet. `?reach=<kind>` highlights that row. Under 600 pixels
  the grid is a list of kinds.
- **Freshness** (`kernel/context_lanes.py`, `GET .../context/lanes`): one lane per source over 30 days, each read a
  dot that opens its ledger record, a span from the last read to now, and a chip in words: **fresh**, **behind 20
  commits since read** or **stale: <what> settled after it**. The **Repository** lane has a tick per sync or merge
  (`+N commits`) and the local folder's note. The counts are `kernel/context_drift.py`: `git rev-list --count
  <read revision>..<copy's head>` in Rihmasto's own copy, and the adopted folder's commits not in the copy, counted
  only when the copy's head is an ancestor of the folder's (else: behind it, or on a branch of its own). A folder
  that is missing or an address on another machine is **not reachable here**. Only `rev-parse`, `rev-list` and
  `merge-base` run, nothing is fetched, and the answer is kept 10 minutes. A source's drawer shows the same line
  as **Since read**. The brief, the spec and the contract say below the lanes whether they are stale.
- **Reading depth** (`kernel/context_depth.py`, `GET .../context/depth` and `.../context/depth/files?action=`): the
  whole repository split into read in full, summarised (cut to fit, or by its kind), listed, skipped, never looked at (past the
  scan's limit, or not in the folder map) and may hold secrets (never read: a count, and in the list only a path
  and why), with each cut file's share given ("AGENTS.md given 71%"). A segment opens its files, 50 at a time. A
  project Rihmasto built says nothing was read from outside; one never read says so, with its step. The steps: the
  folder map's source, and a cut file given in full through Project settings, Add material.

## Knowledge coverage across projects (FR-CTX2-AC-4)

**What each project's agents know** comes first on the Data and context page (`kernel/context_coverage.py`,
`GET /api/context/coverage?archived=&persona=`): tiles (projects with gaps, with stale sources, ledgers intact,
disk kept) and a grid of one row per active project (archived ones with **Archived projects too**), the most gaps
first. Its columns are eight kinds (goal, code, rules for AI tools, own plans, spec and tasks, decisions and
questions, checks and findings, integrations), then **Fresh** and **Ledger**. A kind's cell is the worst over the
agents that need it: ok given, needs a look when cut, missing when held but not given, not measured when those
agents cannot be built yet, not applicable when no agent needs it or nothing is held. A cell opens the project's
row of what each agent knows. Each project's row is kept while its records stand, so a home of many projects loads
from what was kept, and one not measured yet says so and fills in. A confidential project's row names no agent
or record.

## Why each card matters for you (FR-DAT1-AC-9)

Every card of the Context view and of Data and context starts with three lines: what it tells, what to do (both
built from its own numbers by `kernel/context_explain.py`, "73 decisions, 4 stale: open Decisions to give the 4
stale ones again"; an empty card says so with a step), and **For you as <persona>**: why it matters for the
person reading it, from `kernel/context_why.json`, one plain sentence per card and persona. A persona the table
does not name reads its lens family's line. The routes take `?persona=`; switching the persona changes the line.

## The compression audit

`rihmasto context audit [<project>]`, and the findings in the Context view (`kernel/context_audit.py`), measure
every pack, every MCP tool's answer and the JSON of the commands an agent may read against the prompt economy:

- **over budget**: a pack over its role's budget, which is the prompt economy's for the role (for example 8,000
  tokens for Ask Rihma: the snapshot's 3,000 and the catalogue) or a quarter of the role's context window
  (`max_context_tokens` in the routing), whichever is smaller;
- **said twice**: a line of 80 characters or more carried twice in one pack;
- **stable prefix**: a part that changes more often placed before parts that change less, which defeats prompt
  caching for everything after it;
- **oversized output**: an MCP answer or command output over 2,000 tokens;
- **conventions sent where they are not needed**: the project's own conventions in a pack other than the
  panel's, the builder's or a coding agent's brief.

Each finding proposes a compression: a summary, a reference instead of the full text, or a shared prefix.

### Findings grouped, and filed on Rihmasto (FR-CTX1-AC-10)

The same finding on the same pack shows once per project; the code that builds a pack is Rihmasto's own, so the fix
belongs to Rihmasto, not to the project (`kernel/context_findings.py`). The project's Context view and the Data
page's Context health card list the findings **grouped by kind and pack**: how many, in which projects, the code
that builds the pack, three samples and the proposal. **File as a change on Rihmasto** files one group as one
change on Rihmasto's own project, signed and recorded as `context_finding_filed` (`POST /api/context/findings/file`);
it then says **Filed as C-xxxx**, and filing it again says the change it is. Ask Rihma: "What can be compressed?"
names the top groups and proposes filing them, platform-wide.

### What was compressed (FR-CTX1)

Measured on the same built project before and after; "shared" is the share of a call, with the lane's system
prompt, that is the same in every project, which a prompt cache reuses:

| What | Before | After |
|---|---:|---:|
| Ask Rihma's prompt (the catalogue names each control by id and label; the entries that match the question carry where they are and what they do) | 43,008 characters | 18,652 characters |
| MCP tools' read answers, all together (compact JSON, the hand-off brief once) | 25,798 characters | 15,569 characters |
| The hand-off tool's answer | 9,463 characters | 4,338 characters |
| The spec's prompt, shared (instructions first, the brief last) | 12% | 75% |
| The holdout author's prompt, shared | 20% | 62% |
| The verifier's prompt, shared | 80% | 92% |
| Goal help's prompt, shared (and its rule-based steps fitted by whole steps, never sliced) | 25% | 62% |

Since then the catalogue names the controls by id under the view or page they are on, one line per view, with a
label only where the id does not say what the person sees (`kernel/assistant_catalogue.py`). That keeps about
3,000 characters free under the ceiling the test pins (half the prompt before FR-CTX1), so new views and
controls fit; a control that matches the question still comes with its label, where it is and what it does.

Still open, and flagged by the audit: the builder's envelope starts with the task and its base revision, so the
static rules after them are not a shared prefix. The envelope's first line is read by other runners, so moving
it is a change for the owner's review.

## The Data and context page

**Data and context** in the sidebar (`#/data`, `rihmasto data`, `kernel/data_stores.py`) is factory-wide. Every
card starts with one sentence of what it tells and what to do, built from its own numbers, and every number and
row opens the drill drawer: what it is, the file it is kept in, who read or changed it and when (its ledger
steps, each a link to the ledger record), the record itself, and what to do (FR-DAT1).

- **Where each project's knowledge comes from** (`kernel/data_sources.py`, the scorecard's `data` area): one row
  per project, one column per source: where it came from, its code, what its code holds (the structure scan),
  its own plans and results, the code review (the assessment) and its record of events. A cell says how fresh
  the source is: **fresh** (read within a day), **recent** (within a week), **old** (more than a week ago) or
  **missing** (never read); **behind** when it was read before a sync that brought new code; **none mapped** when
  none of the project's own plans is mapped yet. Press a cell: the drawer shows the file, who read it and when,
  and the button that reads it again, signed (sync its code, read its structure, read its own plans, assess
  it). For own plans not mapped yet, the drawer reads the repository once and lists what Rihma finds to map, each
  with **Map it**. Under the grid, **Rihma suggests** lists the data area's fixes (`kernel/data_scorecard.py`):
  each old or missing source kind once, on every project it fits, applied with one signed confirmation.
- **What this home keeps**: every place of the home as a ranked bar, each named with how long it is kept (one
  not named yet is flagged). Press a bar for its largest entries (a project by its title) and what of it can be
  cleaned now. The incidents are counted where they are kept (`heal/incidents`), with a link to Incidents.
- **Each project's record of events**: every project's ledger, the archived ones too (flagged), each hash chain
  verified now and its records per day over the last two weeks. Press a row for its latest records. Ask Rihma
  "are the ledgers intact?" and Take me there points at this card.
- **Context health**: per agent role, the average and largest pack, the budget, how many are over it, and the
  share a prompt cache reuses; what was compressed; the findings across every project.
- **Stores**: every folder and file of the factory home, named, with bytes and files and how long it is kept,
  and the lanes folder outside the home.
- **Ledgers**: every project's ledger, Rihma's own and the relay's, each hash chain verified now; a broken one is
  named.
- **Clean-up**: what can go safely, by rule: job logs and snapshots of adopted folders no project names, older
  than 30 days. Ledgers, the canon, specs, contracts, releases and the holdout custody are never cleaned.

A clean-up is two signed steps, for the IT or operations persona:

```
rihmasto data cleanup --person "Ilkka" --persona it
rihmasto data apply CU-0001 --person "Ilkka" --persona it
```

The proposal lists each item with its size and time and is recorded in Rihma's own ledger
(`data_cleanup_proposed`). Applying it removes only the items unchanged since, keeps the rest with why, and
records what was removed (`data_cleanup_applied`). In the cockpit: **Propose a clean-up** and **Apply**.
In Ask Rihma: "what can be cleaned?", "propose a clean-up", "apply the clean-up" (or "apply CU-0001"), and "how
long are job logs kept?" (the store's retention line). As IT or operations, Rihma proposes the clean-up (scope:
platform, Rihmasto's own ledger), then applying the proposal by its id; anyone else is told that IT or operations
may, and gets Take me there only. With nothing to clean, Rihma says so and why (job logs are kept 30 days, every
snapshot is still used), with no write proposed (FR-DAT2-AC-2).

### Reading a source again, confirmed first (FR-DAT2-AC-1)

Every source that can be read again has its own signed re-read, the folder map (`reread_material`) and the AI
tool rules (`record_agent_rules`) too. **Read again** in a source's drawer first opens a confirmation that names
what is read, from where (the repository at the revision last fetched, the attached repository's branch, or the
folder), what is written in Rihmasto's records, and that nothing is sent to a model; **Confirm** sends it signed
with your name and persona, **Cancel** sends nothing. A folder that is not on this computer is said as not
measured, and no Confirm is offered. A source read once is offered as a fix in Rihma suggests only when its code
moved on since. Ask Rihma: "read the folder map again", "re-read the conventions", "refresh the AI tool rules".

### Every row opens, with what fixes it (FR-DAT2-AC-3)

Rows of the Context health, Kept on disk and Decisions tables open by click or Enter: a Context health row lists
that role's context size in every project, largest first, the ones over budget marked; a Kept on disk row shows
the store's size, files and how long it is kept; a decision opens its trail. Every record drawer starts with
**What fixes it**, by rule from the record's kind and state (`kernel/record_fix.py`): answer an open question or
let Rihma assume, decide an open card, give a stale decision again, confirm an assumption, try a task, read its
own plans again, open an assessment's findings; or that nothing needs fixing. Reading it writes nothing. "Trace
Q-0001" in Ask Rihma names the same next step and proposes it.

### Stores against their budgets (FR-DAT2-AC-4..6)

The **Stores against their budgets** card lists every store of this home and every project's folder against
its budget, worst first: within, near (80% or more), over, or **no budget set**, which is never counted as over.
Each row says where its budget is kept: **platform-wide** (a store's budget, or every project's folder, kept in
this home's `_data/budgets.json`) or **this project only** (one project's own budget, kept in its records, which
wins over the platform-wide one). The largest over budget links to its store and what of it can be cleaned. IT or
operations set a budget (**Set**, a dialog naming the scope), signed and recorded as `store_budget_set` in the
ledger of where it is kept; a size that is not positive is refused. Ask Rihma: "how big are the stores against
their budget?", "is any project over its store budget?", "set the jobs budget to 500 MB", "set the store budget
to 2 GB for every project", "set the store budget for Shop to 1 GB".

```
rihmasto data budgets
rihmasto data budget --size 500MB --store jobs --person "Ilkka" --persona it
rihmasto data budget --size 1GB --project <pid> --person "Ilkka" --persona operations
rihmasto data reread <pid> --person "Aino" --persona developer
```

## Ask Rihma

Anywhere, in your words (`kernel/data_chat.py`, FR-DAT1):

- "How fresh is the data?", "How fresh is the data of Home office?", "What is old in Loans?", "Which projects does
  Rihma understand least?": each source with when it was read, the old or missing ones first, and Rihma's fixes
  proposed to confirm;
- "Trace C-0060", "Where did D-0012 come from?": the record, the file it is kept in and its last steps with who
  took them, and Take me there to its drawer (a confidential project's record text is not quoted);
- "What takes the most disk?", "What can be cleaned?": the largest places and what can go safely now;
- "What did automations do in Loans yesterday?", "Who changed the spec of Loans?", "What did people do this
  week?" (`kernel/data_ledger_chat.py`, FR-DAT1-AC-10): the project's ledger, filtered by who acted (automations,
  coding agents, people, Rihma), a window (today, yesterday as that calendar day, this week from Monday, last week,
  this month, ever; the last 7 days when none is said) and a record word (spec, contract, decision, requirement,
  release, sync). The answer counts the records and names the newest five, each `L-<seq>` with who and when (a
  confidential project's by kind only); Take me there opens **Who acted** on that window. With no project named or
  open, the answer counts the records in every project, the busiest first, and says how many ledgers are intact.
  "What did the agents do since yesterday?" stays the development trace's;
- "Are the ledgers intact?": each ledger's hash chain verified now, the broken ones named with where they break;
- "What are the context gaps?", "Where is Rihma's knowledge thinnest?", "What does Rihma not know about Loans?":
  every source that is missing, old, behind or not measured, for the project or the three projects with the most
  gaps, each gap named, with Rihma's fixes proposed to confirm. Not measured (nothing mapped yet) is said as such,
  never as a failure.

In a project, also:

- "What does the verifier get for T-003?", "What is the builder given?", "What context does Ask Rihma have?":
  the pack's size against its budget, its largest parts, what was compressed and left out, and Take me there to
  the Context view;
- "Why didn't Rihma know about the night shift?": whether those words are in an agent's pack, only in the
  project's records (and what was cut), or nowhere in the records, so no agent could know them.
- "What does each agent know about Loans?", "Which agents know the requirements?", "What is the builder
  missing?": the kinds held but not given, where they are held and which agents lack them, with Take me there to
  the row (`kernel/knowledge_chat.py`);
- "Has the code moved since Rihma read it?", "Is its context behind the code?": commits since each read and the
  local folder's note, with Rihma's re-read fixes and the signed sync proposed when they apply;
- "How much of Loans did Rihma read?", "Was AGENTS.md cut?": the reading depth's numbers, the cut files and the
  next step.

Across projects: "Which projects do Rihma's agents know least?", "What are the context gaps across projects?": the
three with the most gaps, each named, and the first step. On a page: "What does this page tell me?", "Why does the
Data page matter for me as IT?": each card's three lines for that persona, with Take me there.

## On the command line

```
rihmasto context map <project>
rihmasto context packs <project> [--persona developer]
rihmasto context pack <project> verifier --target T-002 [--persona compliance]
rihmasto context pack <project> assistant --question "What waits on me?"
rihmasto context audit [<project>] [--no-commands]
rihmasto context reach <project> [--persona P] [--json]
rihmasto context lanes <project> [--days N] [--json]
rihmasto context depth <project> [--action A --offset N] [--json]
rihmasto context coverage [--persona P] [--archived] [--json]
rihmasto data
```

`reach`, `lanes`, `depth` and `coverage` print the same read models as the Context view's cards (FR-CTX2-AC-6,
`kernel/context_cli_more.py`): as lines, a value nobody measured says Not measured and why, never 0; with `--json`,
the model itself. They write nothing.

Each prints JSON from the same kernel functions the cockpit reads.
