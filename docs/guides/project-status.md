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
  stage and owner, a board kept outside git that a skill or a document names (Rihmasto links it; it cannot read it
  itself), CODEOWNERS and per-person team folders, decision ids (`D-0012`, `ADR-7`) and hand-over notes, contract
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

## Ask Rihma

- "scan softwarefactory", "scan this project"
- "what's the status of this project?", "is softwarefactory up to date?"
- "what is in progress on the board?"
- "did my hand-off work?"
- "use OpenRouter for every role", "switch the models to the GPU machine"

## Routes

| Route | What it does |
|---|---|
| `GET /api/projects/{pid}/status` | the latest scan without its cards, the Board's counts by part, the hand-offs and the status scorecard row |
| `POST /api/projects/{pid}/scan` | scans the project, signed; its progress is live under the project's scan job |
| `GET /api/projects/{pid}/board/organic?by=part\|owner\|epic\|source\|none` | the organic board |
| `POST /api/projects/{pid}/handoffs/link` | `{handoff, message}`: which reply answered a hand-off, signed |
| `GET /api/models/list?preset=<id>` | the preset endpoint's models (no preset: the presets) |
| `PUT /api/models/presets/use` | `{preset, roles?, models?}`: every role on the preset, signed |
