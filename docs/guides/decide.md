# Decide what matters: what waits on you, why, and for how long

Every project's open decisions in one place, by cause and by how long each has waited, with what holds work up
first. Rihma proposes how to settle the routine ones by its rules, you untick any you want to keep and confirm
once, and the batch runs item by item on **Jobs**, each item linked to its record.

The owner (2026-11-30, FB-0014): every tab populated per project, its current state, what is missing, and where
and how to fix it. And earlier: "I got 50 decisions. Can you prioritize those that block work? And assume me the
answers."

## Where it is

- **Decide what matters** across every project (`#/decide`, in the side bar), and for one project (a project's
  Decide what matters view, `#/p/<project>/triage`);
- the top of the **Inbox**, all projects and each project's: the same chart, compact, above the cards;
- **Jobs**: the batches across projects, item by item.

## What waits

Rihmasto reads, by rule and writing nothing:

- every open **card** (a stuck task, a plan or release to accept, a go-ahead, a question, a change, an update ...);
- every **agent action** a coding agent asked about before acting (People in the loop, Agent actions);
- every **ask** put to a person in People in the loop;
- every **assumption** that grew in importance until the next step rests on it;
- for a project adopted or attached from its own repository: what its alignment proposes to accept, defer or
  reject (its own plans, tests and Rihmasto's conventions), one row per action of the alignment's triage.

Each row says its **cause** (why it waits, in plain words), whether it **holds work up**, how long it has waited
against the **4 h** target (within it, past it, past a day: a word and a tone, never colour alone), who decides it,
and either **Rihma's proposal** or why it stays with a person. The rows are grouped by cause, the causes that hold
work up first.

The numbers above the chart (waiting on a person, holding work up, past the target, the oldest wait, from the
projects' own plans, Rihma can settle) are buttons: each shows only the rows behind it.

## Every row opens its record

A row opens the drill drawer: why it waits, when it was raised, how long against the target, who decides it and
the role you would sign with, Rihma's proposal or why it stays with you, the file it is kept in (for a card
`canon/inbox/C-0001.json`, for an agent action `action_approvals.json`, for an ask `hitl.json`, for a repository
proposal `alignment/scan.json`), every ledger step that names it with who acted, the record itself, and its
actions: **Settle just this one**, decide it where it lives (the Inbox, People in the loop, Assumptions, the
Alignment tab) and **Ask Rihma why it waits**. Each row also has its own link to decide it.

## Rihma settles the routine ones

By rule, never by a model:

- an open question that does not hold work up goes on with the answer its perspective suggested (an assumption
  you can still answer properly later);
- a change or an update is deferred until it matters;
- a **low-risk** agent action is approved (the risk is judged from the action's own words as well as from what the
  agent declared; a medium or high one waits for a person, and a critical one is never in a batch);
- a repository's proposals follow its alignment's own advice: Rihmasto's convention items set aside, items from an
  old plan turned down, items the project's current files state accepted.

What holds work up is never in the proposal. Each proposed row is ticked; untick any to keep it, then **Settle**.
One signature: each item is decided through its own module and recorded where it lives, signed with the role it
needs among those you hold on its project; one `decisions_applied` record goes on each project's ledger and one on
Rihmasto's own. An item no longer proposed when you confirm (decided meanwhile) is left and said, never applied.
The projects' own files are never written.

## Standing rules: only audit and trace, or apply by a rule

Per project the page says how decisions are taken there:

- **Audit and trace**: every decision waits for a person and each one is recorded;
- **Apply by a rule**: a standing rule approves low-risk agent actions at once in your name (balanced), or a kind
  of card is delegated to the factory's rules for up to a week. A critical action is never approved by a rule.

**Approve low-risk agent actions by rule** and **Back to audit only** change it, signed. Where agent actions pile
up past the target while every one waits, Rihma suggests the balanced rule.

## Each project, now against what it should be

The page's grid has one row per project (the scorecard's **Decisions** area): Blocking work, Waiting (with the
oldest wait), Rihma can settle, From its own plans and Standing rules. A repository never read for alignment is
**not measured**, and the page says so above the chart with **Read it now**: Rihma reads it (nothing is written
there) on one confirmation, for every project that needs it. **Rihma suggests** lists this area's fixes.

## Batches on Jobs

**Jobs** lists every batch the cockpit runs, as well as the background processes: Rihma's fixes applied to
several projects, Rihma's proposed decisions, a scan, an assessment. Each batch shows how many items are done of
all, what runs now, and every item with its state (waiting, running, done, failed, not started), what it did in
its own words and the link to its record. **Stop the batch** stops a running one after the item that runs now;
what is done stays done and recorded. Below, the earlier batches from Rihmasto's own ledger, each opening its
record.

## Producer, judges and decider (FR-JDG1)

Every decision card says, in one line, **who produced it** (the agent run or cell that filed it, or the person),
**who judged it** (each viewpoint that endorsed it: the person, the viewpoint and the verdict) and **which
viewpoints it still misses**, and **who decides** (the person and persona who did, or "waiting on" the persona it
needs). **Ask a viewpoint** endorses it from a viewpoint you hold (customer, business, data, security, legal,
operations, architecture), signed; for a viewpoint you do not hold it says whose it is, so you can ask them or switch
persona. In a solo home it says no approval is needed and asks for none. The same line is served on
`GET /api/projects/<pid>/judgement/pjd?card=C-n` (no card: every open card).

Whether decisions are judged or rubber-stamped heads Insights for the business owner, the product owner and
compliance (see [Insights](insights.md)).

## Ask Rihma

- "Which decisions wait on me, and for how long?": what waits, the longest waits, and Rihma's proposal to confirm;
- "Settle what you can" or "apply your proposals": the same proposal, for the open project or every project;
- "Which standing rules are in force?": per project, audit only or apply by a rule, and where a rule would help;
- "What is the running batch doing?", "stop the batch": the batches item by item, and a stop to confirm;
- "Are we rubber-stamping?", "which viewpoints are missing on C-12?", "who produced, judged and decided C-12?":
  answered from the records, with the next step: endorse it as a viewpoint you hold (signed, on your confirmation),
  or open Decide; "invite security to C-12" proposes the endorsement only to a persona that judges from it.

"Triage", "assume the rest" and "what blocks work" are answered by the decision triage (see
[never lost](never-lost.md)).

## The same by API

- `GET /api/decide?project=&persona=`: the queue (`*` or no persona: every role you hold);
- `GET /api/decide/item?project=&ref=`: one row in depth;
- `POST /api/decide/apply {project?, keys?, skip?, person, persona}`: settle Rihma's proposals, signed;
- `GET /api/jobs/batches`, `POST /api/jobs/batches/cancel {batch, person, persona}`.
