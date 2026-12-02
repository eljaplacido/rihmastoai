# Governance and delivery: now against what it should be, per project

Seven parts of Rihmasto govern how a project is built and delivered: its **Assessment**, its **IT checks**, its
**Gnomon safety**, **Enforcement** (how strict each stage is), **Releases and destinations** (from a report to where
it runs), the **Ledger and evidence** (the record of events), and the **Catalogue** (in use, in a pilot or
proposed). Each answers for every project in the same way: how it is now, how it should be, the record it rests on,
and what to do (FR-GOV1).

## The Governance page

Open **Governance and delivery** in the side bar (`#/govern`). It shows:

- **For all projects: audit or enforce**: one tile per area with how many projects it leaves to act on and the
  platform's choice for every project that has not made its own (see below);
- **Every project, now and what it should be**: one row per project, one column per area, worst first. A cell
  says the area's worst state (failing, needs a look, not measured, missing, suggested, ok) with its words, and
  opens a drawer with the area's items, the area's mode and Rihma's fix for each item;
- **Rihma suggests**: the governance fixes, each applied to every project it fits on one signed confirmation.

## On each project's views

At the top of the **Assessment**, **IT checks**, **Gnomon safety**, **Enforcement**, **Ledger** and **Evidence**
views, a **Now vs should** panel lists the area's items: what it is, how it is now, how it should be, and a button:
Rihma's fix where Rihma can do it, Ask Rihma where it takes a question. Every row opens the drill drawer with the
reason, the file it is kept in, the record it rests on (an assessment version, a ledger record, a card) and every
ledger step that names that record.

What each area measures:

| Area | Now against should |
|---|---|
| Assessment | assessed within 14 days and at the revision the code is at; the record still matches the ledger; every critical or high finding filed as a change or marked not relevant |
| IT checks | the checks its kind of solution needs are on, have run and pass |
| Gnomon safety | a `.gnomon` folder is set up; the posture scores 70 of 100 or more; every high setting is filed as a change for the team |
| Enforcement | a project used in production reviews or holds security and governance changes there; reviews are decided |
| Releases and destinations | the change's commit is in Rihmasto's copy, a CI run on it passed, a release or tag carries it, its deploy target is known and it is running and healthy |
| Ledger and evidence | the chain is intact; it is anchored within 50 records; anchors are signed or copied to a witness |
| Catalogue | where it stands and why; an in-use or pilot capability carries its proof (its assessment, or a valid capability pack) |

When something cannot be known here (no repository, no working copy, nothing delivered), the item says so in words,
never as a zero, and says what would make it known.

## Audit and trace, or enforce and apply

Each area has a choice, per project or for all projects:

- **Audit and trace** (the default): Rihma shows, traces and suggests; nothing is held.
- **Enforce and apply**: what is not as it should be in that area becomes a finding of its check family when a
  change enters an environment (the gate, a deploy, an automation that changes something), so the family's
  enforcement level notes it, asks for a review or holds the work until a person decides; and Rihma's fixes for
  the area come first (P1).

For the Enforcement area the choice is its levels: audit is "advise everywhere", enforce is "free in development,
reviewed in testing, enforced in production". A business owner, IT, compliance or a developer makes the choice; it
is signed and recorded, and every mode says whether it is the project's own, all projects' or Rihmasto's default.
Ask Rihma: "enforce the ledger on Loans", "only audit the IT checks".

## From report to running

The **Releases** and **Destinations** views, and **Your feedback** for Rihmasto's own feedback, follow a change in
six steps: the report, its fix commit, the CI run Health read on that commit, the release or tag that carries it,
where it deploys, and whether it runs there. Choose a report to follow it, or follow the latest change. The first
step that cannot be known is marked, with its fix (Health reads CI from GitHub, Rihma checks where something was
delivered) or the question that takes it further. Ask Rihma: "trace FB-0011 to production".

## The record of events

The **Ledger** view lists every record, newest first, filterable by kind, by who acted and by words. Each record
opens its file and trail, and names what it signed (the card it decided, the decision, the commit, the run), each
of those opening in turn. **Anchors** says how the chain, the anchors and any witness agree and what that
protects; **Anchor now** records who anchors and then anchors the head. With `RIHMASTO_ANCHOR_KEY` or
`RIHMASTO_ANCHOR_WITNESS` set where the cockpit runs, anchors are signed and copied off this machine. Ask Rihma:
"is the ledger anchored?".

## The API

- `GET /api/govern`: every project by area, the platform's modes;
- `GET /api/projects/<pid>/govern?area=<area>`: one project's areas with their items and fixes;
- `GET /api/projects/<pid>/govern/trace?ref=<FB-n or commit>`: the delivery trace;
- `GET /api/projects/<pid>/govern/ledger?kind=&who=&q=&limit=&before=`: the record of events and its anchors;
- `POST /api/govern/mode {area, mode, project?}` and `POST /api/projects/<pid>/ledger/anchor`: signed.
