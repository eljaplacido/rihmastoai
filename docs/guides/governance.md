# Governance and delivery: now against what it should be, per project

Eight parts of Rihmasto govern how a project is built and delivered: its **Assessment**, its **IT checks**, its
**Gnomon safety**, **Enforcement** (how strict each stage is), **Releases and destinations** (from a report to where
it runs), the **Ledger and evidence** (the record of events), the **Catalogue** (in use, in a pilot or proposed) and
**People in the loop** (who must answer, and whether they answer in time). Each answers for every project in the same way: how it is now, how it should be, the record it rests on,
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
| People in the loop | a check family a stage reviews or holds is required, not only advised (Rihma's fix requires that family, one fix per family); a required family's asks are answered within a day (late after a day, failing after three); nothing set up is not measured |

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

<!-- >>> agent-connect-hooks -->
## Held decisions, the path guard and the signed decision record

**Quorum (FR-QRM1).** A project's quorum holds a decision, not only reports it: approving a change, enforcement,
road or deploy-gate card needs the approvals the project asks (endorsements from a viewpoint plus the person who
decides), never by the person who opened it when separation of duties is on, and every touched viewpoint when that
is asked. Reject and defer are never held. A held card says *Held: needs 1 more approval* in the Inbox with
**Endorse**; a batch says each held card and goes on. Working alone the quorum steps aside (solo has no approvals)
until a second person joins. The quorum is per project, set on Releases, *Decision Evidence Object* (business
owner, product owner, IT or compliance). Ask Rihma: "why is C-0012 held?", "endorse C-0012 from security", "set the
quorum to 2".

**Path guard (FR-PTH1).** A project's forbidden and allowed path globs act at the agent and at the gate. A connected
Claude Code session's edit (Edit, Write, MultiEdit, NotebookEdit) of a forbidden path is denied before it runs ("ask
a person for an escalation in the agent channel"); one outside the allowed paths is asked of the person; the ledger
keeps `path_guard_blocked` with the glob and the session, never the content. A hook that cannot read the guard lets
the edit run. Rihmasto's gate fails a change that touches a forbidden path, unless an approved enforcement card names
its commit. The DEO's path guard line says per folder whether it is enforced, or "Reconnect to enforce" (Connect it
again: the next session is guarded). Ask Rihma: "is the path guard enforced?".

**Signed decision record (FR-DEO1).** IT names an Ed25519 private key file with `RIHMA_DEO_KEY_FILE` where the
cockpit runs (platform-wide; the key itself is never stored or shown; `rihmasto deo keygen <path>` makes a pair, its
public half beside it as `<name>.pub`). Every DEO export is then signed; without a key or openssl it says *not signed*
and how. Commit `.rihmasto/deo.json`, `.rihmasto/deo.pub` and **Copy the verifier** (`.rihmasto/verify_deo.py`,
standard library and openssl only); the pull-request workflow runs `python3 .rihmasto/verify_deo.py --project <pid>
--base <base> --head <head>`, which checks the digest, the signature, the project, that the record's commit is the
head or an ancestor, every decision's quorum and the forbidden paths, and says each failure. Ask Rihma: "is the DEO
signed?", "export the signed decision record".
<!-- <<< agent-connect-hooks -->
### Seven more areas (FR-GVA1)

Health, Data and context, the Square, Insights, the Knowledge graph, the Board and the agents' rules take the same
choice. Each reads its own scorecard (the cells Home and the area's view already show) into now-vs-should items with
their evidence link and fix; a column that does not apply is left out, and a cell not measured stays not measured: it
is never a finding, enforced or not. Each view carries the area's panel at its foot:

| Area | Shown on | Family when enforced | Now against should |
|---|---|---|---|
| Health | Checks | quality | the checks its kind needs are on, have run and pass |
| Data and context | Context | governance | what agents read is fresh, whole and where it should be |
| Where users are heard | the Square | quality | every place users talk is heard, and what they say is acted on |
| Runs and play-tests | Insights | governance | what should run on it runs, and it is play-tested |
| Knowledge | Knowledge graph | governance | requirements, decisions and their links are captured |
| Board and status | Board | governance | the board shows the work as it is, nothing stuck or missing |
| Agents' rules | AI tools | governance | its coding agents read the rules they should, and the rules are current |

Ask Rihma: "enforce health on Loans", "only audit the board on Loans", "enforce the knowledge graph", "enforce agents'
rules on Loans" (also in Finnish: terveys, konteksti, tori, taulu). Each is proposed and changes only when you
confirm it, signed and in the ledger.

## From report to running

The **Releases** and **Destinations** views, and **Your feedback** for Rihmasto's own feedback, follow a change in
six steps: the report, its fix commit, the CI run Health read on that commit, the release or tag that carries it,
where it deploys, and whether it runs there. Choose a report to follow it, or follow the latest change. The first
step that cannot be known is marked, with its fix (Health reads CI from GitHub, Rihma checks where something was
delivered) or the question that takes it further. Ask Rihma: "trace FB-0011 to production".

## The record of events

The **Ledger** view lists every record, newest first, filterable by kind, by who acted and by words. Above them,
its activity shows the records per day (the undated ones counted apart) and a filter by kind of actor (a person, an
agent, the system). A link `#/p/<pid>/ledger?seq=N` or `#/p/<pid>/ledger/L-N` pages back to that record and lands
on it, however many records are newer; the ledger's governance items link to the record they rest on. Each record
opens its file and trail, and names what it signed (the card it decided, the decision, the commit, the run), each
of those opening in turn. **Anchors** says how the chain, the anchors and any witness agree and what that
protects; **Anchor now** records who anchors and then anchors the head. With `RIHMASTO_ANCHOR_KEY` or
`RIHMASTO_ANCHOR_WITNESS` set where the cockpit runs, anchors are signed and copied off this machine. Ask Rihma:
"is the ledger anchored?".

## The API

- `GET /api/govern`: every project by area, the platform's modes;
- `GET /api/projects/<pid>/govern?area=<area>`: one project's areas with their items and fixes;
- `GET /api/projects/<pid>/govern/trace?ref=<FB-n or commit>`: the delivery trace;
- `GET /api/projects/<pid>/govern/ledger?kind=&who=&q=&actor=&limit=&before=&seq=`: the record of events, its
  activity per day and by kind of actor, and its anchors;
- `POST /api/govern/mode {area, mode, project?}` and `POST /api/projects/<pid>/ledger/anchor`: signed.
