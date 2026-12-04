# Readiness, understanding per role, and where a project lives

What a project has now against what it should have, read in the words of your role, with the next step from the
project's real state. Every part below is in the cockpit and in Ask Rihma, and the reads write nothing. A change is
signed by a person and persona and recorded in the ledger; nothing here gates or blocks work.

## Readiness: now vs should

A project's **Overview** has the **Readiness: now vs should** card. It has six rows: tests, CI, deploy, docs,
security and structure. Each row shows:

- **Now**: the level read from the project's own records (Health's checks, the latest assessment, what adoption
  found, the CI and deploy files where its code lives), each with links to its evidence. An area that nothing has
  read says **not measured** and why. It is never shown as "none" or 0.
- **Should**: none, basic, solid or strict, with what that level means for the area. The shipped default depends on
  the project's kind of work (a service others reach, code others use, or local work, from its work profile) and its
  maturity (explore, demo, pilot, production).
- **Set where**: the shipped default, **all projects** (platform-wide) or **this project**. A project's own level
  wins over the level for all projects. **Inherit** gives an area back to the wider scope.
- **Next step**: the one action that raises the area, as a button that takes you to the place where you do it.

**Change what this project should have** lets you pick the scope (this project, or every project), the area and the
level. You must give a reason. **Preview** shows each project whose cell would change, and records nothing. **Set it**
signs the change and records it as `readiness_expectation_set`. **Undo** puts back the last change in that scope.
A developer, product owner, business owner or IT may change it. The same six columns appear on the scorecard as the
area **Readiness**.

Ask Rihma: "is this project ready?", "now vs should for tests", "why does it need CI?", "set docs to basic for this
project", "set tests to strict for all projects", "undo the last readiness change". The command line:
`rihmasto readiness show <pid>`, `rihmasto readiness all`,
`rihmasto readiness expect <area> <level> [--project PID] --reason R --person P --persona X`, `rihmasto readiness undo`.
MCP: `rihma_readiness`.

## Every record tab against what it should be

Questions, Assumptions, Spec & contract, Tasks, Inbox, Changes, Alignment, Track, Swarm and Knowledge graph each start
with a strip that compares the tab's records with an explicit target. For example, an open question should wait at
most a week, and every acceptance criterion should be named by a test. The strip names the target and where it comes
from. Each cell opens a drawer with why, a link to its records, the fix and Ask Rihma. A tab whose own view already
says how it stands (Overview, Health, Assessment, Evidence and others) shows no strip. A project with no contract yet
shows its spec as not applicable, never as "0 of 0".

Ask Rihma: "how do the questions stand against what they should be?", "is the spec where it should be?".
Command line: `rihmasto readiness compare <pid> <view>`.

## What Rihmasto understood, for your role

On an adopted project's Overview, **What Rihmasto understood** has a **Read it as** switch. It opens on your role's
view:

- **Developer** (also AI architect): what is being built and the next actions.
- **Security, compliance and privacy** (IT, operations, compliance): the findings. Before an assessment it says
  **not assessed yet** and offers to run one. It never says "0 findings".
- **Goal and business** (business owner, product owner, stakeholder): the goal, what is agreed, the serious risks and
  the **goal's impact**. The impact is measured from Track: progress, cards that hold the run and their age, time
  and cost against the budget, and severe findings. Each figure has its basis. The verdict is on course, at risk or
  off course, with the one thing that would move it. With no goal or no baseline it says not measured and how to
  set one.

The **Projects** page has **What Rihmasto understood** for every project in your role's view. Each project shows its
biggest gap and an Open button that takes you where you can close it.

Ask Rihma: "what have you captured?", "what do you know about this project?", "summarise this for me". In a project,
it answers in your role's view and proposes next steps. With no project open, it gives one line per project.

## Ask Rihma is never clueless

When nothing matches a question and no project is open, or when the model gives nothing usable, Rihma still answers.
It says what it can answer across projects, gives the nearest real next step from the records (what waits on you, a
project that needs something, Start here) and suggests up to three questions that fit what is really there. Take me
there always goes somewhere.

## What proves an evidence control

On a project's **Evidence**, each control (for example `ai-act:art14`) is a button. It opens a drawer with:

- the control's status: evidenced, partly evidenced or not evidenced (never "compliant", because a reviewer judges
  conformity);
- **What proves it**: the decisions, signed answers, ledger records, Gnomon runs, gates, scans and accepted risks
  behind it, each with a link;
- **What is missing**, with the one step that raises it.

Ask Rihma: "what proves ai-act art14?", "why is art15 partial?", "which controls are not evidenced?".

## Detected in the code

On a project's **Integrations and data**, one line comes before **What the code connects to**. It counts what the
code connects to, what the plan declares, how many are not declared, and how many are declared but not seen in the
code. **Show the rows** moves to the rows below. When no file could be read, the line says not measured and why.

## Where it lives

An adopted or attached project's Overview has a **Where it lives** card. It sits beside **What this project is made
of**. The card shows each folder (on this computer, or the machine it is on), the origin, the default, adopted and
current branches, CI and the machines its runners are on, the deploy files, the agent sessions (with a link to the
Swarm) and what Rihmasto cannot see. Each item names its source. The fixes are links: register the machine, label a
runner's machine, or add a folder as a part. The card only reads; it never writes.

Ask Rihma: "where does this project live?", "which machines run its CI?", "which project is C:/work/orders/src?".
The folder index looks for the most specific folder first. Command line: `rihmasto where show <pid>`,
`rihmasto where which <folder>`. MCP: `rihma_which_project {folder}`, so an agent started in any folder can find its
project id first. The MCP tool `rihma_where` shows the same panel.

## What kind of problem (Cynefin, advice only)

The Overview has a line that proposes the project's kind of problem: clear, complicated, complex, chaotic or disorder.
A rule decides it from open incidents, open questions and assumptions, how new the work is, whether a contract
exists, and the words of the idea. The line gives the reasons and the posture that fits. It is advice only: it never
routes, gates or blocks. A person can keep or change it (**Confirm**). The confirmation is signed and recorded as
`cynefin_confirmed` with the proposal. No card asks for it. The shadow measure is how often people kept the proposal.
It says not measured until five confirmations exist.

Ask Rihma: "what kind of problem is this?", "confirm it as complex". Command line: `rihmasto cynefin show <pid>`,
`rihmasto cynefin confirm <pid> <domain> --person P --persona X`.

## Runs and records as figures

- **Cell**: the Gnomon runs as lanes, one per role and model. Each run is a mark coloured by its verdict. When the AI
  tool itself fails, that run goes in a lane of its own and is counted apart. Each lane shows its cost as a
  sparkline.
- **Audits & evals** (Health): one tile per audit, with its last result and its trend over runs.
- **Who acted**: a lane per agent. Each mark shows whether Rihmasto's rules applied, were switched off, or the run was
  checked another way.
- **Ledger**: the chain's verdict on top, records per day stacked by kind, and decisions as lanes per accountable
  person. Records without a time are counted apart.

Each figure has a **Table** toggle that shows the same data as a table, and a mark opens its record in the drawer.

## Start here: folders no project claims

When you worked in a folder that no project claims (a clone, a repository next to a project's folder), Start here
shows one extra line. It uses the same words as Ask Rihma and has a **Take me there** button to **Projects, Folders
no project claims**. When there are no such folders, the line does not appear.

## Routes

| Route | What it does |
|---|---|
| `GET /api/projects/{pid}/readiness` | the six rows, with why, where each expectation is set, and the next step |
| `GET /api/readiness` | every project's rows, the projects furthest below first, and the levels set for all projects |
| `GET /api/readiness/preview?area=&level=&project=` | what a change would move; records nothing |
| `PUT /api/readiness/expectations` | `{area, level, reason, project?}`: set for every project or one, signed |
| `PUT /api/projects/{pid}/readiness/expectations` | the same for the project in the path |
| `POST /api/readiness/expectations/undo` | `{project?}`: undoes the last change in that scope, signed |
| `GET /api/projects/{pid}/compare?view=` | a tab's records against its target |
| `GET /api/understood?persona=` | every project in the persona's view, with its biggest gap |
| `GET /api/projects/{pid}/where`, `GET /api/where?folder=` | where it lives; which project a folder belongs to |
| `GET /api/projects/{pid}/attestation/control?id=` | what proves one control |
| `GET /api/projects/{pid}/integrations/summary` | the detected line |
| `GET /api/projects/{pid}/activity` | the ledger's records per day by kind, and its decisions |
| `GET /api/projects/{pid}/cynefin`, `POST /api/projects/{pid}/cynefin/confirm` | the proposal; `{domain, note}`, signed |
