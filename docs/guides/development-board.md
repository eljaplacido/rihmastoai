# Development board, trace and briefing: advancing a project as a developer

When you open a project as a developer, Rihmasto shows where the building work is, who worked on it, and
what to do next. Everything is read from the project's own records (its contract, tasks, ledger, agent
channel and repository); nothing here asks a model, and reading changes nothing.

The owner (2026-11-25): "when I click in that [developer] role that I want to advance the project, I want
insights about the latest sessions, whether inside Rihmasto with Gnomon or in Claude Code ... and it would
tell me, this would be the next step in development".

## The Board (Build)

A developer's project opens on **Build, Board**. On top is the **developer briefing**:

- **Next development step**, with why and a button that does it. It is chosen in a fixed order: a decision
  that blocks a task, an outside session still open or work in progress, a gate round that failed, the
  first task ready to start, then what is left when every task is merged.
- **Only the decisions that block that step.** Nothing else nudges you (solo by default). When the step
  waits on a decision another persona makes (a change only a business owner or product owner decides), the
  step says so: **Nudge them** copies a message with the card's link to send, and, working alone, **Switch to
  <persona>** opens the card in that persona's Inbox.
- **Latest sessions in any harness** since your last look: builder cells (Gnomon or another runner),
  zero-config local Claude Code, Cursor and Codex sessions read from this machine (`kernel/local_agents.py`),
  sessions recorded by hooks, agents posting in the channel, and MCP writes.
- **Mapped native tasks and open findings**: for adopted repositories with mapped native sources,
  open tasks and findings appear directly in the board lanes beside Rihmasto tasks, with revisioned
  JSONL issue rows deduplicated to their latest revision.
- **What changed**: gate rounds passed and failed, tasks merged, the newest round's tests, and whether the
  requirements were compiled again.

**Got it** records your look (signed, in the ledger as `dev_looked`); the next briefing counts from there.

Below, the lanes: **Planned** (not started, or a change waiting for its decision), **In progress** (a cell
running it, an open workspace, a hand-off, an outside session), **In review** (gate rounds without a
merge), **Blocked** (waits on a person: which card, who may decide it) and **Done** (on main). Each task
card lists its requirements, its criteria with given, when and then, the tests that name them, its commits
(read from the project's repository, marked whether main holds them), its gate rounds and the agents and
harnesses that worked on it. Filter by lane, harness, requirement, epic, words, or only what waits on you;
the filters are the project's own, and the board says how many cards they hide, with **Clear the filters**.
A hand-off is the agent's card: Claude Code, Codex, Cursor or OpenCode in progress, or Gnomon's builder cell
waiting in Planned until its change is accepted.

## Epics

Above the lanes, **Epics** holds the customer's wishes: each with a named owner, a criterion in the owner's
words, the requirements (stories and features) under it and the blocking questions it depends on. An epic
**qualifies** with all three (a named owner, a criterion, every open blocking question linked to an epic);
otherwise it says what is missing. Each requirement lists its tasks with their lane, commits and tests, and the
requirements under no epic are listed too. A business owner or product owner presses **New epic** or **Link
requirements**; each is signed and recorded (`epic_created`, `epic_linked`).

**The project's own epics.** When Scan this project finds epics in the project's own files (a planning file,
a work list), they are in the same tree, marked *The project's own*, each with its file and line, its items,
the requirements, tasks and commits those items name, and the epic it is linked to. **Link** links one to an
epic of the canon, or brings it in as a new epic carrying its file and line; it is signed and recorded as
`epic_linked`, and nothing is written to the project's own files. A project never scanned says so, with how.

**Accept an epic.** Each epic shows its criteria: verified, held out, claimed, failing, or *not measured* when
nothing under it has a criterion yet (never a 0). A product owner or business owner presses **Accept**: with
every criterion verified it is accepted with its counts; with a gap, Accept with gaps asks why and records the
reason (`epic_accepted`). **Reopen** takes it back and keeps the acceptance in the epic's history
(`epic_reopened`). Nobody else accepts: not an agent, not another persona.

**Work belongs to an epic.** Rihmasto's structure (Align) has the convention `epic_links`, *Work belongs to an
epic*, with its level (Off, Advise or Enforce) set platform-wide (per kind of project) or for this project. It
starts at **Advise** on every project, so nothing opens a card or stops the repo gate until a person raises it to
Enforce, signed with a reason. The Epics card shows the level and where it comes from; its findings list requirements and the project's own items under no epic,
own epics linked to none, and merged tasks under an epic not accepted yet.

## The Trace (Agents)

Every interaction as one timeline, newest first: people's decisions, Rihma's roles asking a model, builder
cells, gate rounds and merges, workspaces, MCP writes, the agent channel and hand-offs, outside sessions.
Each line says who (a person with their persona, Rihma in a role, an agent with its harness and operator,
an automation with the person whose rights it ran with: its runs, what they recorded and a check's scheduled
runs), what, and the task; **Details** opens the record itself (a ledger record without holdout details). Filter
by 24 hours, 7 or 30 days, who, harness or role, and task.

## Commits outside a session

The developer briefing lists the **commits outside a session**: the commits made since your last look that no
hooked coding-agent session recorded, read from the repository itself (a commit inside a recorded session's
range, a gate's or a merge's head is covered, and so is a commit Rihmasto made itself, such as the scaffold of a
project it builds). Each shows its task code, author, branch and whether main holds
it, and they are counted as *outside a session*. With no repository on this machine it says *not measured*,
with why and how. The next step is to install the session hooks below, so the next ones are recorded.

## Session hooks for Claude Code and Cursor

Below the timeline, the Trace gives three files to copy or download into the repository you work in:

| File | For | What it does |
|---|---|---|
| `.rihmasto/session_hook.py` | both | records a session's start and end in this project |
| `.claude/settings.json` | Claude Code | `SessionStart` and `SessionEnd` run the script (merge into an existing file) |
| `.cursor/hooks.json` | Cursor | `beforeSubmitPrompt` (the first prompt starts the session) and `stop` run it |

The hook records **metadata only**: the session id, the tool, the branch, the head commit and, at the end,
the commits and changed files since the start and the task ids the commits name. Never a prompt, a file's
content or the transcript. Each record is signed by the named person who operates the agent and is in the
ledger as `dev_session_recorded`. A hook that fails says so on its error output and never stops the agent.
Add `.rihmasto/` to the repository's `.gitignore`: the script names this computer's Rihmasto folder.
Rihmasto writes nothing into your repository itself.

## Ask Rihma and the command line

Ask Rihma answers, by rule, on a project's page:

- "What's next in development?": the next step and why, what blocks it, the latest sessions; Take me there
  opens the Board.
- "What did the agents do since yesterday?" (or today, this week, since my last look): the trace of that
  window counted by harness, with the newest; Take me there opens the Trace.
- "Show the epics", "create an epic ... with R-1, owned by ..., done when ...", "put R-3 under E-1": the
  tree, or a proposal you confirm, signed.
- "Accept E-1" (or "accept E-2 with gaps because ..."), "reopen E-1", "link the own epic CHECKOUT to E-1",
  "how strict are epic links?": the gaps first, then a proposal you confirm, signed.
- "Hand off T-002 to Claude Code": Hand off to an agent opens with both chosen. "Where do I see hand-offs?":
  the Agents view.

In a terminal: `rihmasto dev board <pid>`, `rihmasto dev brief <pid> --for "<your name>"`,
`rihmasto dev trace <pid> --window 24h --who agent`, `rihmasto dev hooks <pid> --operator "<your name>"`,
`rihmasto dev seen <pid> --person ... --persona developer`, and `rihmasto dev session` (what a hook records);
`rihmasto epics list <pid>`, `rihmasto epics add <pid> --title ...` and `rihmasto epics link <pid> E-1 ...`;
`rihmasto epics accept <pid> E-1 [--reason R]`, `rihmasto epics reopen <pid> E-1 --reason R` and
`rihmasto epics own-link <pid> <code> [--epic E-1]` (signed as a product owner or business owner, refused with why
as the routes refuse).
