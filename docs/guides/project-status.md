# Project status: scan a project, see its own work, follow every hand-off

One button, **Scan this project**, reads a project where it lives and tells you where it stands. Rihmasto reads
the main folder and every part (another repository, a deployment folder, a git-ignored build run) on this
computer, the project's own way of keeping its work, and what its coding agents are doing, and it writes
nothing into any of those folders. The result is an exact picture for each project, and the Board then shows
the work as it really happens there.

The owner (2026-11-30): "a simple button to scan the project, understand its status and feed the task board",
and "recognise a project's own work structure: board artifacts, epics, items and owners".

## Scan this project

On a project's **Overview**, the **Project status** card has the button. You can also ask Rihma "scan
softwarefactory" or "scan this project": Rihma names the folders it will read and you confirm. Rihma suggests
the scan by itself for every project never scanned or scanned over a week ago (**Rihma suggests**, Apply to
all, one signature).

A scan reads, by rule, never by a model (a confidential project is scanned the same way):

- **Where the work happens**, per folder: commits per day over 14 days for a git folder, files changed per day for
  a plain folder, the last change and what is not committed. Git runs with its optional locks off, so not even its
  index is refreshed.
- **The project's own work structures**: backlogs and task lists kept as JSON, JSON lines or Markdown (check-boxes,
  and tables whose rows carry an item code such as `S1-22`), task manifests and story catalogues, epics with their
  stage and owner, a board kept outside git that a skill or a document names (its data model read, its export
  imported and kept in step: [A board kept outside git](external-board.md)), CODEOWNERS and per-person team folders, decision ids (`D-0012`, `ADR-7`) and hand-over notes, contract
  registries, the agents' skills, hooks and rules, a run's checkpoint phases, delivery documents, and the item
  codes its branches carry.
- **The agents' own work**: the open to-dos of the Claude Code sessions that ran in the main folder or a part
  (matched by the folder each session records), and the next steps in their memory notes.
- **Where it is delivered**: the deploy targets and CI its files declare (AWS CDK, Terraform, CloudFormation,
  Bicep, compose files, deployment notes, workflows).

The scan is kept in Rihmasto's own records of the project (`scans/SCAN-n.json`, the last ten) and the ledger
records who scanned (`project_scanned`).

## The Project status card

After a scan the card shows:

- **Now against what it should be**: Scanned, Own work, Owners, Decisions, Deploy target, Agent sessions and
  Hand-offs. Each cell opens the drill drawer with its reason, the evidence and its fix.
- **Where the work happens**: one row per folder with its activity line over 14 days. A row opens the folder's
  details: its last commit or newest file, the run's phases (PASS, CONDITIONAL PASS, pending) and the work lists
  found in it.
- **Its own way of working** and **Where it is delivered**, each with the file it was read from.
- **What is missing**, each with how to add it and an Ask Rihma line. Rihmasto never writes into a project's
  folders: it says what to add, and the next scan sees it.
- **Freshness**: fresh under a day, this week under seven days, old beyond, never scanned.

## The Board: the project's own work

The Board opens on the project's own work, in four columns: **Backlog, In progress, Review, Done**. Each card is
in the column its own status word puts it in (doing is In progress, testing is Review, refine is Backlog), and
the card keeps that word, its owner, its epic, a blocked reason and the branches carrying its code. A card opens
the drill drawer with where it came from (file and line, a session, a memory note), its freshness and the scan
that found it. An approved or supported finding of a source Rihmasto reads is done, never open work.

Long boards stay readable: **Group by** part, owner, epic or where it came from; each group is a swimlane with its
counts per column that folds away; a cell shows six cards and **+N more**; Done folds to its count past ten; the
cards turn compact past thirty. Your grouping and folded lanes are kept in this browser for each project.

Rihmasto's own contract tasks, decisions and sessions stay below, as their own lane, never mixed in.

## Hand-offs you can follow

Every hand-off to a coding agent shows its steps: **Copied, Picked up, Working, Answered, Done**, with times.
Copies to the same agent for the same task within ten minutes are one hand-off. A reply that names the task is
the answer; the same agent's first reply within two hours is an inferred answer, drawn dashed, with **Link this
reply** to make it certain (it never moves the task by itself). When nothing comes back for thirty minutes (two
hours while working) it says so, with the next steps: copy the brief again, launch it in the Console, or ask the
agent in the channel. Ask Rihma "did my hand-off work?" gives the same steps.

## Model presets in one click

**Models setup, One-click presets**: OpenCode Go, OpenCode Zen, OpenRouter, Ollama, llama.cpp, LM Studio and a
GPU machine on your network. **Find models** lists the models the endpoint offers (the key is sent only to that host and never shown).
**Use for all roles** points every role at the preset in one signed step: the builder, the analyst and the
assistant on its main model, the verifier and the hidden-test writer on a model of another family (the verifier
must never be the builder's family; when the endpoint has only one family they keep what they have, and it says
so). Then **Test every role**. The GPU machine preset takes its address from your machines list (a machine named or aliased gpu).
Ask Rihma: "use OpenRouter for every role", "which models does OpenRouter have?".

## Needs attention first (FR-STA1-AC-15)

At the top of **Projects**, **Needs attention first** ranks the projects by real problems, in this order: a Health
check that really fails (or a refused run), an open incident, a decision that blocks work, a scorecard area that
fails or needs a look, a live sync alert, and a scan that is missing or over a week old. Each project shows up to
three reasons in plain words and **Next**, its first step, opening where it is done. A project whose picture is old
offers **Scan it**, and the strip **Scan the stale ones**: the status.scan fix, signed once by you and run as one
batch on Jobs. The projects with nothing wrong are counted ("3 look fine"), not listed. An area not measured is said
as not measured, never as failing. Reading writes nothing: `GET /api/attention?persona=&project=`.

## Ask Rihma

- "scan softwarefactory", "scan this project"
- "what's the status of this project?", "is softwarefactory up to date?"
- "what is in progress on the board?"
- "did my hand-off work?"
- "use OpenRouter for every role", "switch the models to the GPU machine"
- "which project needs attention?", "which project needs me most?", "what needs attention here?", "mikä projekti
  tarvitsee huomiota": the same ranking with each next step, and the first row's fix proposed for you to confirm
- "scan the stale projects", "scan every project": one signed status.scan batch over those projects, on Jobs
- "what should I fix first on Shop?": the suggestions of that project only (FR-STA1-AC-16)

## Routes

| Route | What it does |
|---|---|
| `GET /api/projects/{pid}/status` | the latest scan without its cards, the Board's counts by part, the hand-offs and the status scorecard row |
| `POST /api/projects/{pid}/scan` | scans the project, signed; its progress is live under the project's scan job |
| `GET /api/projects/{pid}/board/organic?by=part\|owner\|epic\|source\|none` | the organic board |
| `POST /api/projects/{pid}/handoffs/link` | `{handoff, message}`: which reply answered a hand-off, signed |
| `GET /api/models/list?preset=<id>` | the preset endpoint's models (no preset: the presets) |
| `PUT /api/models/presets/use` | `{preset, roles?, models?}`: every role on the preset, signed |

## The Board as the work happens (FR-OBD1)

Every item below is on the Board itself, in Ask Rihma and (for moves) on the command line. Reads need no approval;
every write is signed by a named person and persona and kept in the project's ledger, except a person's own lane
choices, which are a view, not a record.

- **More than the scan.** Recent commits are Done cards (a commit naming a card's code is attached to that card
  instead); open issues and pull requests on GitHub are Backlog/In progress and Review cards, read with the GitHub
  command line when it is signed in; Rihma's own ranked fixes are dashed "suggested by Rihma" cards with Apply (the
  fix's own confirmation first). What could not be read says why ("Not read: ..."), never 0.
- **Live sessions.** A coding-agent session working in the project's folder now, with no to-do list on the Board, is
  one In progress card read live (never kept in the scan); its drawer opens its lane in the Swarm. When the session
  ends, the card leaves.
- **Move a card.** One click moves a card to its next column, or the drawer's Move to any column; Undo takes it back.
  The move is Rihmasto's own record (`board_moves.json`): the project's files are never written, and when a later
  scan reads another word for the card, the move lapses and the card says so. Command line:
  `rihmasto board move <project> <card or code> <column> --person ... --persona ...` (and `board unmove`).
- **What the scan proposes.** After a scan, a sheet lists the cards nobody accepted or dismissed yet, grouped by the
  file or session they came from: Accept, Not this (with an optional reason), Not this source, Accept all; Restore
  brings a dismissed source back. A dismissed card stays off the Board on every later scan. Whether the project's
  own records show without acceptance is the platform default (on) or the project's own setting, said in the sheet.
- **Large projects.** The Board shows up to 3,000 cards and says "showing 3000 of N" beyond, N the cards the scan
  found before it kept 3,000 (a scan kept before that count was said shows "at least 3000"); cells show six cards
  with "+N more", a large Done cell folds to its count, cards turn compact above 30. Your group, folded lanes, "+N
  more" and compact choice are kept per person and project on the server (`/api/board/prefs`), so they follow you to
  any browser; with no name chosen they stay in this browser, and the Board says so.
- **One part.** The Part select narrows the Board to one part's cards ("showing part X: N card(s)"); the address
  keeps it (`#/p/<pid>/board?part=<label>`). Ask Rihma about a part answers its counts per column and takes you there.
- **Delivery documents.** The scan lists the project's README, DEPLOY, ARCHITECTURE, QA, RUNBOOK, RELEASE,
  OPERATIONS, CHANGELOG and like documents with their folder and path: a chip on the Project status card and rows
  under "Where it is delivered". A scan kept before they were read says "not read in this scan: scan again".
- **Session hooks.** With Rihmasto's live hooks connected in a folder, a starting Claude Code session reads the
  Board's open cards and the scan behind them, and a session that ends rescans the project in the background, signed
  by the person who connected the hooks (at most once every two minutes; never while a scan runs). Both are on by
  platform default; the Board's Session hooks chip turns either off for this project (its own setting).

Ask Rihma: "move S1-2 to review", "undo the move of S1-2", "what did the scan propose?", "accept all scan
proposals", "not this: <card title>", "not this source: TASKS.md", "bring back the dismissed cards", "show only
accepted cards", "group my board by owner", "fold the done lanes", "what does the run part
have?", "which delivery documents does it have?", "does the agent see my open tasks?", "turn off the rescan at
session end", "what does Rihma propose on the board?".

| Route | What it does |
|---|---|
| `POST /api/projects/{pid}/board/organic/move` | `{card, to}`: a card moved, signed |
| `POST /api/projects/{pid}/board/organic/unmove` | `{card}`: the move taken back, signed |
| `GET /api/projects/{pid}/board/organic?part=<label>` | the Board narrowed to one part |
| `GET`, `POST /api/projects/{pid}/scan/proposals` | the sheet; `{accept, dismiss, dismiss_source, reason, auto_own}`, signed |
| `POST /api/projects/{pid}/scan/proposals/restore` | `{ids, sources}`: dismissed cards or sources back, signed |
| `GET`, `PUT /api/projects/{pid}/board/hooks` | the session hooks' setting; `{inject_on_start, rescan_on_end}`, signed |
| `GET`, `PUT /api/board/prefs` | a person's lane choices for one project (`scope`), outside every ledger |

## Questions and updates (FR-STA1-AC-16, AC-22)

The scan reads a project's own questions log (`QUESTIONS.md`, `OPEN_QUESTIONS.md`, `questions/*.md`,
`docs/questions*.md`, `questions.jsonl`, or a `questions`/`open_questions`/`asks` key in JSON) and its updates feed
(`UPDATES.md`, `STATUS.md` `## Updates`, `updates/YYYY-MM-DD*.md`, or an `updates`/`feed`/`news`/`heartbeats` JSON
list). Nothing is written into the project's folders.

- **Questions waiting**: open questions are grouped by whom they wait on (resolved against people, personas and
  coding agents; unknown stays "not said", never guessed; answered questions are never counted open). On the Board,
  your own group appears first ("waits on you"), each row opens its source file and line in the drill drawer with
  **Copy the question**, **Nudge** (for coding agents, signed), and **Ask Rihma to draft an answer**.
- **Updates**: newest first with date, author, item references and source file:line. When no questions log or feed
  is found, the Board and Ask Rihma report not measured with how to add one, never 0.
- **Ask Rihma**: "which questions are waiting on me?", "whom do the open questions wait on?", "mitä kysymyksiä
  odottaa?", "what is the latest update on `<project>`?".

## Epics, priority, size and "since yesterday" (FR-STA1-AC-17, AC-19)

- **Priority, size and epics**: cards carry their priority (MoSCoW, P0–P3, critical/high/medium/low, or `(P1)` /
  `[must]` in Markdown) and size (`XS`–`XXL`, points, `size: M`, `#S`), sort by priority rank within every cell,
  and support **Group by Priority**. Epic swimlane headers display the epic's title, stage and owner from
  `structure.epics`. Ask Rihma: "what is the highest priority open work?", "which must-haves are open?", "how big is
  `S1-22`?".
- **Since yesterday**: every scan appends a capped digest to `scans/history.jsonl`, and pruning always retains the
  newest scan older than 24 hours. The Board header shows **+N new · N moved · N done** (toggleable between **Since
  yesterday** and **This week**), each opening its cards in the drill drawer, and badges changed cards. One scan
  alone is not measured (never zeros). Ask Rihma: "what changed on the board since yesterday?", "what's new on the
  board this week?".

## Ownership, decisions, contracts and agent workflow (FR-STA1-AC-20, AC-21)

- **Owners**: reads CODEOWNERS rules (flagging when generated from a registry), `OWNERS`/`MAINTAINERS`, owner files,
  contract registry reviewers and `docs/team/<person>/`. Ask Rihma: "who owns `src/api`?".
- **Decisions**: counts decision ids (`D-NN`, `ADR-N`), MADR/ADR files (`NNNN-*.md`, template excluded) with newest
  titles, and dated hand-over notes. Ask Rihma: "which decisions are logged?", "any ADRs?".
- **Contracts**: groups registries, schemas, fixtures, bindings, known-gaps, snapshots, OpenAPI/AsyncAPI, pact and
  proto files by kind, and notes whether a contract verify gate is run by `.claude/settings.json`'s Stop hook.
- **Agent workflow & linked PRs**: reads eval sets (`evals/`, `golden.yaml`, promptfoo), tools files, the PR
  template's checklist and branch naming conventions. Pull requests carrying an item code in their branch or title
  link onto Board cards as clickable chips (`#12 open`); when `gh` is missing or not signed in, it reports not
  measured with the sign-in step, never 0.

## Missing structures, live scan progress, readiness and proposals (FR-STA1-AC-15, AC-23..25, FR-LND1-AC-10)

- **Missing structures and starters**: flags open JSON/JSONL items when fewer than half carry acceptance criteria
  (Markdown-only work lists are not measured, never flagged) and declared deploy targets missing a `DEPLOY.md`. Each
  gap includes a rule-built starter (**Copy a starter**) and **File it as a change** (signed, then **Hand it to a
  coding agent**). Ask Rihma: "what is missing in `<project>`?", "add acceptance criteria".
- **Live scan progress**: `GET /api/projects/{pid}/scan/progress?since=` streams the running scan's plan and steps
  beside **Scan this project** and on Overview. Ask Rihma: "how far is the scan?".
- **Readiness (now vs should)**: six areas (Tests, CI, Deploy, Documents, Security, Structure) compare now against
  platform defaults by maturity or per-project overrides (`meta.expectations`), with hatched not-measured cells and
  fix buttons. Ask Rihma: "is `<project>` ready?", "what should be fixed first?".
- **Accept proposed sources & Start here**: `POST /api/projects/{pid}/scan/accept` maps detected native sources with
  one signature (`scan_accepted`). **Start here** offers **Scan this project** when never scanned or stale and
  **Accept N proposals** when native sources wait, never telling you to write files by hand.

| Route | What it does |
|---|---|
| `GET /api/projects/{pid}/board/since?hours=24\|168` | new, moved and closed cards since yesterday or this week (read only) |
| `GET /api/projects/{pid}/scan/progress?since=<seq>` | live scan plan and incremental steps (read only) |
| `POST /api/projects/{pid}/scan/accept` | `{keys: [...]}`: maps detected native sources with one signature (`scan_accepted`) |
A project that works in disciplines (a game studio's art, audio, design, engineering...) can switch its Board to
one board per discipline, with the needs between them, a heartbeat each and their handbooks: see
[Discipline boards](discipline-boards.md).
## Maintain and evolve (stage 8)

A project in service is at stage 8, **maintain and evolve** (FR-STG8). It gets there from stage 7 by rule, when the
first production probe round on its promoted release passes (a round that could not measure never counts), or when a
person presses **Move to maintain** on the **Maintain** view (Run capsule), signed with a reason; the record says
whether the release was measured yet. A project adopted to be maintained starts at stage 8.

The **Maintain** view reads, from the records only, what keeping it in service needs: incidents open (the product's
and Rihmasto's own), updates waiting (update cards and model versions waiting on a person), changes in flight, the
last release's age and whether its evidence still **holds**, **no longer holds** or is **not measured** (never 0 and
never failed), the maintenance automations with their state, and the next steps by rule, the most urgent first.
Reading needs no approval. These are platform-wide rules read for this project.

- **Did the last release help**: the paired effect of the newest release on each production probe check's failure
  rate against the release before, with its 95 % interval, and the decision ladder: *act*, *act with approval* (high
  risk: production or a regulated posture), *experiment* with a trial sized to see the effect, *refuse*, or
  *measure first* when fewer than three checks were measured under both (FR-CAU1).
- **Check a text against the records**: release notes, a postmortem or an agent's summary. Every number must be one
  the records hold, and every causal word (caused, improved, because of; aiheutti, paransi, johtui) must cite a
  measured effect. It records nothing (FR-G9).
- **State a cause (hypothesis)** on one of Rihmasto's incidents: kept signed, and only ever as a hypothesis, since
  one incident proves no cause (FR-CAU2).
- **Retire the project**: a business owner, product owner, IT or operations, with a reason and a confirm. It is
  recorded as `project_retired`, then archived: hidden from the lists, read-only, restorable, its records kept.

The **Destinations** tab shows each canary's decision with the **canary confidence** beside it: an anytime-valid
confidence sequence on the error-rate difference, read at every look. Its mode is **shadow**, the platform default:
it is recorded and decides nothing yet.

Ask Rihma: "how is it in service", "miten palvelu voi", "move it to maintain because ...", "retire this project
because ...", "did this change help", "auttoiko muutos", "check this claim: ...", "the cause of I-0003 is ...".
On the command line:

```
rihmasto maintain show <pid> [--json]
rihmasto maintain enter <pid> --reason "..." --person "<your name>" --persona operations
rihmasto maintain retire <pid> --reason "..." --person "<your name>" --persona business_owner
rihmasto maintain effect <pid> [--release N]
rihmasto claim-check <pid> --file notes.md
```

Routes: `GET /api/projects/<pid>/maintain`, `GET .../effect`, `GET .../canary`, `POST .../claim-check` (reads);
`POST .../maintain/enter`, `POST .../retire` and `POST /api/incidents/<iid>/cause` (signed).
