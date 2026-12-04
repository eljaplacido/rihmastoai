# Agent reviews and audits

Sometimes you do not want an agent to build anything: you want an independent look. "Audit the payment flow for
injection", "review the API for missing checks", "have codex on build-server look at how refunds handle errors". A
review breaks no requirement, so it is not a defect, and filing it as one only makes Rihmasto ask "Which requirement
does this defect break?". An **agent review** is its own kind of work (FR-ARV1): you say what to review and which
agent does it, the agent reads and reports, and its findings come back ranked, each with its evidence checked against
the code. You choose which findings become changes (FR-ARV2).

## Start a review

A project's **Agent reviews** view (in the Agents group) has **Start a review**:

- **What to review**, in your words;
- **Which agent** (Claude Code, Codex, OpenCode, Cursor, or any coding agent) and **on which machine** (this one or
  one from Settings › Machines);
- optionally the **requirements** it looks at (FR-2, FR-4): their criteria go into its brief.

**Hand it to the agent** signs it with your name and persona. It becomes `RW-0001` and an ask to that agent in the
project's agent channel (see [Machines, asks between agents, and Test connection](machines-and-asks.md)). Nothing
else changes: no change card, no question, the spec and the contract as they were.

```
rihmasto agent-review start <pid> --to codex --machine build-server --text "Audit the payment flow" \
  --requirement FR-2 --person "Ida Example" --persona business_owner
```

Ask Rihma: "have codex on build-server audit the payment flow", "hand the security audit of the API to codex",
"start an independent review of the API". Rihma proposes it; nothing happens until you Confirm.

## Hand it off

**Hand off** opens the usual hand-off dialog with the review's brief. Its section "The review RW-0001" says what to
review, that the review is **read-only** (read and run, change nothing), the findings format, and how to deliver the
report: the MCP tool `rihma_review_report`, an answer to its ask in the channel, or text you paste. Its "How to run the
tests" gives the project's own test command (below). Copy it, download it, or run it live in Console; a review is
never given to the builder cell, so there is no "Run it with a runner". Copying records the hand-off and marks the ask
delivered. For an agent on another machine, **Reply link** on the review makes a link to its ask, shown once: the
agent answers through it once, and that answer is filed as the report in one click.

```
rihmasto agent-review brief <pid> RW-0001             # read only
rihmasto agent-review copy <pid> RW-0001 --to codex --plain --person "Ida Example" --persona business_owner
```

Where a review stands is read from the records: **asked** (not handed yet), **handed**, **working** (the agent
picked it up), **answered** (an answer came back on its ask, not filed as the report yet), **reported** (findings to
decide), **settled** (every finding decided), **withdrawn** or **expired**. The hand-off strip on the review follows
it the same way, and "Copy the brief again" brings you back to the review.

## The findings report

The brief asks for JSON or Markdown:

```
- [high] Refund swallows payment errors
  Evidence: api/pay/refund.py:4
  Requirement: FR-2
  Suggested change: re-raise the error after logging it
```

When it comes back, **File the findings report** (paste it, or one click to file the answer on its ask). An agent
with Rihma's MCP tools files it itself with `rihma_review_report`. The report is:

- **read by rule** into findings, each with a severity (critical, high, medium, low, info; one the agent did not
  state is "not stated", never guessed), ranked critical first;
- **checked once**: each `path:line` evidence is looked up read-only at the commit the report names, or the
  repository's head: **found**, **not found** (with the commit or the line count) or **not measured** with why (no
  copy of the repository here, git could not read it, a link, which Rihmasto never opens, free text, too many, or
  the time for checks ran out). A path is never handed to git as an argument; existence is a lookup in one listing;
- **kept masked** with its sha256: secrets in it are masked before it is stored, and its words never go to the
  ledger, which records the sha, how it came and the counts by severity.

A report no finding could be read from says so, with two buttons: **Ask for the findings format** puts a new ask to
the same agent with the format the brief gives (paste its answer as the report when it comes back), and **Accept it
whole as one change** files the report as one card.

## Decide the findings

Each finding shows its evidence verdicts and what it would become, by rule: a fault on a live requirement it names
is a **defect** on it; hosting or deployment an **infrastructure change**; a question a **question**; another named
requirement a **change request**; anything else a **new requirement**. You can change both per finding: the class,
and for a defect or a change request the requirement it is on (the live requirements; "no requirement" leaves the
question open). Another class sends no requirement.

- **Accept selected** (or **Choose critical and high**, then Accept) files each chosen finding as a change card, in
  one signed act. Every card follows the usual decisions: a defect on the requirement you named has its "Which
  requirement?" answered by you in the same act; one naming none asks it; a change request or a new requirement
  waits on its business decision. A finding whose card is still open is skipped and says so.
- **Dismiss selected** needs a reason, kept with the review (not in the ledger). A critical or high finding is
  dismissed only by a business owner, product owner, developer, IT or compliance.

When every finding of the latest report is decided, the review is settled. A newer report starts again; the older one
keeps its decisions.

```
rihmasto agent-review show <pid> RW-0001
rihmasto agent-review accept <pid> RW-0001 F1 F3 --as F1=defect:FR-2 --person "Ida Example" --persona business_owner
rihmasto agent-review dismiss <pid> RW-0001 F2 --reason "covered by the gateway" --person "Ida Example" \
  --persona business_owner
```

Ask Rihma: "what did RW-0001 find?", "accept F1 and F3 of RW-0001", "dismiss F2 of RW-0001 because …", "file
AK-0001's answer as the report of RW-0001", "withdraw RW-0001".

## Filed as a defect by mistake?

An open change card that reads like a review is offered **File as a review instead** at the top of the view (or
`rihmasto agent-review from-change <pid> C-0012`, or "C-0012 is an audit, not a defect"). Its words carry over; the
card is withdrawn with why, and its "Which requirement does this defect break?" question goes with it. Its submitter,
a business owner or a product owner may do it.

## The brief's test command

Every hand-off brief, not only a review's, says how to run the project's tests from its test-runner record (FR-BTC1):
a person's mapping first; else the command the project's CI workflow runs, in its folder, with the workflow file and
line and the setup lines that workflow runs there (`pip install -r requirements.txt` in `api`); for an adopted
project, with the adoption baseline's verdict when it ran the same command. A project with neither keeps what the
brief gave before, and a command is never invented. Ask Rihma "which test command does the brief give?", or
`rihmasto agent-review tests <pid>`.

## Where it applies

Agent reviews live in each project (What applies where lists "Agent reviews and audits" as the project's); the
findings format is shipped. The cockpit's routes are listed in [The cockpit](../cockpit.md), the MCP tools in
[MCP](../mcp.md).
