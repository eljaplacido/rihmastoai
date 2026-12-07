# Changelog

Every notable change to Rihmasto is recorded here, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[PEP 440](https://peps.python.org/pep-0440/): `1.0.0.dev0` is a development release before 1.0.0,
`1.0.0a1` the first alpha.

| Version | Date | In short | Tag |
|---|---|---|---|
| [Unreleased](#unreleased) | | what has merged since the last version | |
| [1.0.0a2](#100a2---2026-12-04) | 2026-12-04 | the second alpha: agent swarm, nudges and swarm across projects, Start here, Scan to the organic Board, Health by cause, the Square, Development now, Cloud agents, Following deployments, Insights from elsewhere, Agent reviews, Connect and Test connection everywhere, official copies on SSH machines, Stage 8 and model versions, teams and scope, proportional governance, tracked feedback and kept answers | `v1.0.0a2` |
| [1.0.0a1](#100a1---2026-11-25) | 2026-11-25 | the first alpha: working on existing projects day to day, solo and team, self-healing, the knowledge graph and context views, audits and evals, automations, checks, Review, Insights, models setup, your coding agent as the model, and the docs rewritten | `v1.0.0a1` |
| [1.0.0.dev0](#100dev0---2026-11-23) | 2026-11-23 | the first public snapshot: the chain from a need to a running service, the cockpit, the capability layer and Rihmasto's own red team | none: published before releases were tagged |

A version's tag and its GitHub Release (source archives, SBOM, `SHA256SUMS`, build provenance) are made
from the commit whose `pyproject.toml` declares it ([maintainers](docs/maintainers.md)).

## [Unreleased]

<!-- A change merged from now on goes under one of these headings, never under a dated version below. -->

### Added

### Changed

### Fixed

- **Red team: no leak reported by chance.** A canary's two halves counted as a leak anywhere in one text; in a
  long prompt with hex in it a fresh canary matched by chance about once in ten thousand, which failed a clean
  run (and CI) at random. The halves now count side by side or a few words apart.
- **Asking before an action.** Look-alike letters, full-width forms and zero-width characters no longer hide a
  force push, a delete or a deploy from the risk the kernel derives, so a standing rule cannot approve one
  written that way.
- **MCP.** `rihma_act` no longer posts in the channel as the server's operator (`ask_agent` is refused: an agent
  speaks as itself with `rihma_channel_post`); a project named in `args` gets the project's own checks and
  ledger; a non-finite request id is refused instead of answered with invalid JSON; `rihma_feedback` refuses a
  `since` that is no time instead of reading it as "nothing came back". Eleven served tools are now in
  [docs/mcp.md](docs/mcp.md).
- **Records.** An append after a ledger line cut short stands on its own line and is read back; bytes that are
  not UTF-8 or a line nested too deep in a ledger, and a `project.json` that is not UTF-8, are reported as damage instead of raising for the whole home; two
  people changing words at once both keep theirs, and a damaged vocabulary file is never written over; a
  clean-up keeps the snapshots an archived project names; the graph view no longer answers from a kept graph
  after a record was edited by hand, and a plain criterion id focuses the version in force.
- **Cockpit.** "Also bundle a live view" on a reviewer link called a route that does not exist and failed
  silently; it now makes the observer link, or says why not. A record that is gone (a stale tab, a second
  click) answers 404 in the kernel's words instead of "the cockpit hit a bug" with an incident. A body nested
  too deep to read is refused on the cockpit, the embed server and the gateway. The Telegram door checks its
  secret before it looks anything up and names no folder.
- **Development now.** "This is the project" on a folder not attributed yet showed no change for up to half
  a minute (the folders' index was kept); the mapping now shows at once.
- **Connecting Claude Code** keeps the `.claude/settings.local.json` it writes out of git; the hand-off brief
  for OpenCode names the config OpenCode reads.

## [1.0.0a2] - 2026-12-04

### Added

- **Tags, releases and a current README, checked (FR-PUB2-AC-6, AC-7, `tools/release_audit.py`).** `check` reads,
  with GET only, whether every version the changelog's table tags has its tag and GitHub Release; for a missing tag
  it names the public commit whose `pyproject.toml` first declares the version and prints the owner's two commands.
  It also checks that the README's Status names the declared version and that its Capabilities table links every
  guide the newest Added entries link. `python tools/repo_settings.py check` runs the same sections
  (`--settings-only` skips them). `prepare <version>` cuts a version in this checkout: the changelog, `pyproject.toml`,
  `SECURITY.md` and the README's Status ([maintainers](docs/maintainers.md)).
- **The results report (FR-RES1, `tools/results_report.py`).** One report per revision from the real outputs: the
  suite's counts and failures, the contract check and trace, the gate, the acceptance matrix by state, each browser
  test module (one whose tests all skipped drove no browser, so it is not counted as run) and the screenshot index
  of the full tour (`tests/test_ui_tour_shots.py`, on a demo home, every view
  for each persona, light and dark, and a 390 px phone). What was not run says *not run*, never passed or 0
  ([results](docs/results/README.md)).
- **Beyond one machine ([scaling](docs/guides/scaling.md), `kernel/scaling_chat.py`).** What is per machine today,
  what already spans machines, the limits, sizing from what is measured (*not measured* elsewhere) and the options
  ahead. Ask Rihma answers "can Rihmasto run on several machines?" from the access mode, IT's proxy and the machines
  registered, with the next step. It answers only when Rihmasto itself is what is scaled: the font scale, a product's
  scale or deployment, a team's tool and a plan's readiness stay with their own answers.
- **The daily playbook ([docs/playbook.md](docs/playbook.md)).** Each persona's day in real moves, each with the view
  or control to press and the Ask Rihma words that do the same; a test keeps it current with the cockpit's map and
  checks that each Ask Rihma phrase takes you to a view or control its own step cites, never a description of a view.
- **"What should I review?" across projects (`kernel/ask_records_across.py`).** Ask Rihma counts what the Review
  holds for you by group, names the first item and its project, and says the next step, on the Review page.

- **Health by cause (FR-HLT1, `kernel/health_causes.py`).** Every failing or unmeasured check names its cause: what
  it means, whether it is real, how far it reaches and its one fix, which Rihma applies on one confirmation
  (`health.ci.read`, `health.secrets.rejudge`, `health.tests.runner`, `health.enable.<kind>`). The Health page leads
  with a realness headline, a cause board and the Health map; every cell opens Explain (hits by file, where tests
  run, where CI is read from, how it ran). Secret-scan hits are judged by shared rules and can be marked as fixtures
  with a reason (`POST /api/projects/{pid}/checks/secrets/marks`).
- **The agent swarm (FR-SWM1, `kernel/swarm.py`).** Every coding-agent session (Claude Code, Cursor, Codex) is a
  lane beside people, Rihma's agents and pipelines; a nudge reaches a running Claude Code session through its hooks
  (Connect it adds them to the git-ignored local settings), each session's reach is said with its fix, and nudges
  and hand-offs are followed from sent to delivered to answered. Ask Rihma answers "what are my agents doing" and
  "did it arrive".
- **Data and context, every number traced (FR-DAT1, `kernel/data_sources.py`).** Where each project's knowledge
  comes from (origin, code, structure, its own plans, the code review, its ledger) and how fresh it is, with a drill
  drawer on every row and number (file, the ledger trail, the record) and Rihma reading old or missing sources again
  on a signed confirmation. The stores, ledgers and clean-up on the Data page say what they tell and what to do.
- **The Knowledge graph as an organic map (FR-GRV2).** What each project already holds drawn beside Rihmasto's
  records, settled into clusters by area, links, time, kind, project, named group or who decided; a coverage strip,
  dashed placeholders for what is missing with Rihma's fix, a node or cluster opened in depth, and Formalize.
- **Scan this project and the organic Board (FR-STA1, `kernel/project_scan.py`).** One signed scan reads the main
  folder and every part, the project's own work structures and its coding agents' to-dos, writes nothing there, and
  feeds a Board grouped by part, owner, epic or source; hand-offs you can follow; one-click model presets.
- **The scorecard: now against what it should be (FR-SCO1, `kernel/scorecard.py`).** One cell vocabulary for every
  "now vs should" matrix (failing, needs a look, not measured, missing, suggested, paused, unavailable, ok, not
  applicable, each with its count, reason, evidence link and fix id), a provider per area, and `grid` across
  projects or for one, by one area or every area at once (each area's worst cell), served by `GET /api/scorecard`
  and drawn by `cockpit/static/scorecard.js` (matrix, one-project strip, legend, table twin). Health's checks are
  the first provider.
- **Where a project lives (FR-WHR1, `kernel/project_origin.py`).** One read-only answer the areas share: a project's
  folders (main source, working copy, every part) and whether each is on this computer; its origin, followed through
  a local folder to GitHub (`owner/name`), a machine over ssh, another remote or none, with the default branch; its
  CI (each GitHub workflow's triggers, runners and deploy jobs; a self-hosted runner resolved to a machine by its
  label) and the deploy targets its files declare (Terraform, CDK, SAM, Bicep, Dockerfiles, Compose, Helm, platform
  files, DEPLOY.md); the Claude Code and Cursor session folders of the main folder and every part, matched by the
  cwd their sessions record; and any folder to its project. Machines now keep the other names they go by and their
  CI runner labels (Settings, `rihmasto machines add --alias --label`, Ask Rihma "also known as", "runner label").
  `kernel/checks/repo_of.py` gives a check the GitHub repository or why there is none.
- **Signed and anchored ledger heads (FR-L3, `kernel/ledger_anchor.py`).** `rihmasto ledger anchor|check|keygen`
  records a project ledger's head, chained to the anchor before it, optionally Ed25519-signed and copied to
  witnesses outside the host; `check` catches a ledger rewritten from its first record (which the hash chain alone
  cannot), edited or removed anchors, unsigned anchors when a public key is given, and anchors a witness still
  holds, and says in words what the set-up detects. `RIHMASTO_ANCHOR_KEY` / `RIHMASTO_ANCHOR_WITNESS` make the
  ledger anchor itself every `RIHMASTO_ANCHOR_EVERY` records (50), never inside an all-or-nothing change.
- **Approval fatigue (FR-APL1, `kernel/approval_rules.py`).** A standing rule for agent actions (strict; balanced:
  low risk approved at once; light: all but critical), set for up to 90 days in a named person's name, bounded by
  agents, target patterns and a daily cap; a critical action always waits for a person. Pending agent actions are
  approved or rejected together (never a critical approval in a batch). The approval load warns when asks wait
  long or many or decisions look rubber-stamped, and says what would ease it; it never throttles. In People in the
  loop, in Ask Rihma ("approve the low risk agent actions", "auto-approve routine actions, balanced", "is there
  approval fatigue here?") and over `POST .../actions/decide-batch`, `GET|PUT .../approval-rules`,
  `GET .../approval-load`. The kernel reads each action and its target and judges it at no less than what it sees
  ("drop the production database" declared low is critical), whatever risk the agent declares; every rule ends
  (30 days unless said); its daily cap is counted from the ledger; with access enforced it stops when its author's
  grant is removed.

- **Clickable inline links in Ask Rihma + blocked task diagnostics + Top-5 Governance & Provenance Upgrades.**
  - **Clickable inline entity links (`cockpit/static/assistant.js`, `kernel/assistant_live.py`):** Every ID mentioned
    in Ask Rihma answers (`C-0055`, `T-002`, `F-7`, `Q-0001`, `A-0001`, `R-0001`, `RES-0001`, `ACT-0001`, `M-0012`)
    now renders as an inline clickable hyperlink jumping directly to that card, task, finding, or approval; live
    context now includes `blocked_tasks` with gate failure reasons so Ask Rihma explains why escalated tasks failed
    and pairs short codes with plain-English titles.
  - **N-of-M Multi-Lens Quorum & Separation of Duties (`kernel/quorum.py`):** Configurable multi-person / multi-lens
    endorsement quorums (`GET|PUT /api/projects/<pid>/quorum`, `GET|POST /api/projects/<pid>/cards/<cid>/endorse`)
    with optional `no_self_approval` and inline **Endorse with lens** on open decision cards.
  - **Declared `allowed_paths` / `forbidden_paths` Scope Guard (`kernel/path_guard.py`):** Deterministic glob
    boundaries for AI coding agents (`GET|PUT /api/projects/<pid>/path-guard`), surfaced inside Agent Performance &
    Context Drift (`kernel/agent_drift.py`, `cockpit/static/drift.js`).
  - **Portable Decision Evidence Object (DEO v1), GitHub PR Merge-Gate & Offline Ed25519 Signing (`kernel/deo.py`,
    `kernel/pack_sign.py`):** `GET /api/projects/<pid>/deo` exports a portable `rihmasto.deo.v1` JSON + SHA-256
    digest + copyable `.github/workflows/rihmasto-deo-gate.yml` workflow right from **Releases** (`roads.js`), with
    offline-verifiable Ed25519 keygen/sign/verify via OpenSSL when installed.
  - **Inline MCP Action Approval Queue (`kernel/action_gate.py`, `mcp/bridge_tools.py`):** Coding agents can call
    `rihma_request_action` and poll `rihma_action_status` over MCP to pause before risky/external commands; humans
    **Approve / Edit & Approve / Reject** directly in **People in the loop** (`cockpit/static/hitl.js`).

- **Judgement Lenses & Anti-Rubber-Stamp Metrics, Agent Context-Drift & Proactive Sync Investigations, Visual
  Hub Polish, Governed External Research Sanity-Checks, and Opt-In 2-Way Telegram Bot Connector.**
  - **Iteration A (Judgement & Lenses):** `kernel/judgement.py`, `GET /api/judgement`, and
    `GET /api/projects/<pid>/judgement` separate Producers (Agents), Judges (7 Lenses: Customer, Business, Data,
    Security, Legal & Ethics, Operations, Architecture), and Deciders (Roles). Every open decision card now displays
    **Lenses touched**, **Devil's Advocate (Ask Rihma)**, and **Pull in a lens** (`cockpit/static/decide.js`), and
    **Insights** surfaces **Judgement quality** (detecting fast <60s unchallenged approvals vs substantive review).
  - **Iteration B (Agent Drift, Sync & Alerts Bell):** `kernel/agent_drift.py`, `GET /api/projects/<pid>/agent-drift`,
    and `GET|POST /api/investigate/sync` measure IDE-vs-Rihmasto throughput, context drift against project areas,
    tool/skill usage, and rework ratio (`cockpit/static/drift.js`), paired with a top-bar **Live Sync & Alerts Bell**
    (`cockpit/static/alerts_bell.js`) for 1-click Dev ↔ Deploy Sync investigations.
  - **Iteration C (Visual Hub & Progress Telemetry):** Project **Overview** gains a collapsible **Visual command map**
    hero (`cockpit/static/project.js`), **Assessment** adds a visual **Risk Matrix** strip (`assessment.js`),
    **Releases** adds a 5-stop interactive **Delivery Pipeline Rail** (`roads.js`), and waiting/loading windows
    display live animated progress bars with stage percentages (`core.js`, `assistant.js`).
  - **Iteration D (External Research & 2-Way Telegram Bot):** `kernel/research.py` and `cockpit/static/research.js`
    add governed, opt-in cited sanity-checks (best models per role, eval rubrics, IDE/MCP integrations, architecture)
    that promote findings into signed proposals (strictly blocked on confidential projects). `kernel/telegram_bot.py`
    adds IT-configured env-var-only Telegram Bot group push (`POST /api/projects/<pid>/telegram/send`) and
    secret-verified 2-way group reply webhook ingestion (`POST /t/webhook/<pid>`).

- **Universal Point & Ask (`Alt+I`), contextual AI explanations, Antigravity CLI (`agy`) & live Console hand-off,
  upgraded Visual Command Map, guided Health/Releases/Tasks, and Telegram/Signal HITL.** Clicking **Point & Ask**
  (or pressing `Alt+I`) lets users highlight any UI card, assessment finding, failed check, or metric to ask Rihma
  for an AI-grounded explanation, impact assessment, and recommendation (`cockpit/static/inspect_ask.js`,
  `kernel/assistant_live.py`, `kernel/assess_headline.py`, `kernel/assistant_chain.py`). **Work on it from your
  IDE** (`kernel/ide.py`, `cockpit/static/aitools.js`) and **Hand off to an agent** (`kernel/agent_bridge.py`,
  `cockpit/static/goal.js`) now support **Antigravity CLI (`agy`)** and live Console execution (`Run live in
  Console`). **People in the loop** (`kernel/hitl_links.py`, `kernel/hitl_send.py`, `cockpit/static/hitl.js`) adds
  **Telegram** and **Signal** group channels with ready-to-paste group messages bundling both `/o/` live read-only
  views and `/r/` signed feedback links. **Health** adds 4 guided "What do you want to test?" presets and a full
  result/evidence detail modal; **Releases** makes `"1 thing missing"` chips clickable with fix actions; **Changes**
  timestamps every change card; **Tasks** adds a "Where to focus next" guidance card; **Delivery square** fixes
  corner and insight jump buttons; **Floor** is decluttered from the primary sidebar (still reachable at `#/floor`);
  and **Live map** (`cockpit/static/mycelium.js`) upgrades into a minimalist, lens-driven Visual Command Center
  comparing IDE/terminal agents vs Rihmasto agents with inline Ask Rihma prompts and 1-click header access.

- **Zero-config local IDE/terminal tracing, organic Live map (Mycelium), proactive AI Ask Rihma, Deploy & runtime
  reach, lens tab focus, and Bring someone in.** `kernel/local_agents.py` automatically reads local Claude Code,
  Cursor, and Codex session metadata for adopted/attached working copies with bounded head/tail reads and explicit
  `cannot_see` blind spots, surfaced on the Development Board, Trace, Live map, and Ask Rihma. `kernel/mycelium.py`
  and `GET /api/projects/<pid>/mycelium` power **Agents → Live map** (`#/p/<pid>/map`), an organic three-layer SVG
  graph (**Soil** ↔ **Core** ↔ **Canopy**) with lens filtering, plain-language `why_missing` inspector explanations,
  clickable origin file/URL references, and 1-click Ask Rihma. **Ask Rihma** (`kernel/assistant_live.py`) no longer
  gets stuck on optional deploy steps once required onboarding steps finish, grounding open-ended questions in live
  git commits, WIP, channel posts, IDE sessions, `HANDOFF.md`, detected external CI/CD pipelines, `origin_refs`, and
  `visibility_gaps`. **Run → Destinations** adds a **Deploy & runtime reach** card detecting external CI/CD
  (GitHub Actions, Azure DevOps, Bicep, Terraform, Docker, Cloud Build) with localhost preview/Console and HTTP probe
  actions; capsule bars add a **Focus for `<Lens>`** tab filter; and project headers add a **Bring someone in**
  modal uniting temporary read-only observer/demo links (with localhost, Tailscale, and SSH guidance), `/r/`
  role-scoped reviewer links, and lasting team access. Also fixes `rihmasto channel --since YYYY-MM-DD` timezone
  comparison, native source prefetch/budget starvation on large repositories, and revisioned JSONL findings
  deduplication.

- **Asks between agents and machines (FR-XAG1) and Test connection (FR-RCH1).** Settings has **Machines**: the
  computers your agents and working copies are on, how each is reached (ssh, an https front, or by hand), its system
  and agents. A project's agent channel has **Asks to agents**: a question to a named agent, on this or another
  machine, with its state (waiting, delivered, answered, expired, withdrawn), delivered over MCP, through a one-use
  reply link (`/x/api/ask` and `/x/api/answer`, kept only as a hash, reachable from elsewhere only through the
  cockpit's trusted https front) or by **Copy for the other agent**, and answered back into the same thread (or
  pasted back). Home lists what waits on other agents. **Test connection** (on machines, and on a project's work in
  progress when its working copy is not here) says why something is not reachable, gives the fix for that system and
  drafts the ask to the agent there; a test records nothing. `rihmasto machines`, `rihmasto asks`, `rihmasto reach`
  and Ask Rihma ("what am I waiting on from other agents?", "is the laptop reachable?") do the same.

- **Work in progress (FR-WIP1).** An adopted project whose upstream is a folder on this machine, or an attached
  repository, shows on its Overview what its working copy holds that is not committed yet: files by kind and by
  top-level folder, the oldest change, the branch against its remote and the last commit. File names and times only,
  never contents, and nothing is written. A folder that is almost all untracked files looks generated (add it to
  `.gitignore`); large or old work is a nudge in Start here to commit it, never a blocker. `rihmasto wip <project>`
  and Ask Rihma's "what am I in the middle of?" say the same.
- **Gnomon posture per project (FR-GNP1).** A project's new Gnomon posture view (the Govern capsule, for developers
  and IT) scores how well Gnomon governs it, computed by Rihmasto from the project's own `.gnomon/config.toml` and
  `policy.toml`: six dimensions from Gnomon's documented settings, the weakest first, and for each setting that
  does not hold the exact change in the project's own file, which can be filed as a change card, signed; nothing
  is applied and Gnomon is granted no trust. `rihmasto gnomon-posture` and Ask Rihma ("what should I tighten
  first?") do the same. The view catalogue's purposes are now cut at 100 characters.

- **Enter sends in Shape it in chat.** Starting a new idea and answering Rihma now work like Ask Rihma and the agent
  channel: Enter sends, Shift+Enter inserts a newline, and IME composition is left alone. The send buttons remain.

- **Proactive coding-agent hand-offs.** A ready project's **What's next** now offers **Hand off to Claude Code (or
  another coding agent)**, and actionable audit findings offer the same hand-off beside **Make it a change**. The
  hand-off dialog opens with Claude Code preselected, while Codex, OpenCode, Cursor and a generic agent remain
  available. Ask Rihma's suggested questions also include **Give this to Claude Code**.
- Compact boxes open for review (FR-CMP1): Home's small and medium widgets, a view's compact sections, the agent
  channel beside the view, the live view's last action and the Agents strip carry Expand (and a click on their head),
  in place or in a side panel (a sheet on a phone), with Collapse; the chosen size stays as set. Ask Rihma opens a
  compact box on screen by its name.
- The agent channel says what it is for and who is connected; "ask Claude Code ..." has Rihma put the
  question to that agent (over MCP and the session-start hook), Rihma's answers carry next steps as buttons,
  a question about keeping in step with Rihmasto gets a by-rule answer, and records are quoted whole
  (FR-CHN2).
- Start here on every project's first view: what Rihmasto understood the project to be (with Correct it), the one
  to three things to do now from its records, each a button, and what runs on its own meanwhile; hide it for
  yourself and it comes back when something new needs doing. Ask Rihma's "what should I do here?" says the same
  (FR-LND1, [guide](docs/guides/start-here.md)).
- Tasks you can open: each task's panel at `#/p/<project>/tasks/<id>` with its criteria, the tests that check it and
  their last results, commits, agent sessions, status history, and Hand it to a coding agent, Start it, Mark it done
  with evidence and Ask Rihma; the board filters by status and source and updates while work runs; `rihmasto task`
  and `rihmasto start-here` do the same from a terminal (FR-LND1).
- The whole log of a run: a job's or the running cell's, followed live, copied, opened from the live panel, the
  Jobs page and Agent activity; a finished job lists what it changed (FR-LND1).
- Ask Rihma gives a sync plan when asked how to keep a coding agent (Claude Code, Codex, Cursor) in sync with a
  project and what to monitor (FR-LND2).
- **People in the loop** (FR-HITL1, FR-HITL2): questions, decisions and feedback put to a persona or a named person,
  each check family advised or required before delivery, **reviewers outside the system** answering through a
  one-use link (only its hash kept, one session, withdrawn with one click) on the embed server's `/r/` page, sending
  by Teams, Slack, email or WhatsApp through IT's provider, and nudges that escalate and count only once they
  reached someone. The People in the loop view (Govern) and Ask Rihma. Guide:
  [people in the loop](docs/guides/people-in-the-loop.md).
- **Enforcement levels per environment** ([D-0026](decisions/D-0026-enforcement-levels.md), FR-ENF1, FR-ENF2):
  off, advise, require review or enforce in development, testing and production per check family (quality,
  security, legal, governance), for all projects in Settings and per project in its Enforcement view, with presets,
  a preview, stage names placed by their whole words, the project's own GitHub pipeline read (never written) beside
  them, and reviews decided where they are held. Advise everywhere by default. Guide:
  [enforcement levels](docs/guides/enforcement-levels.md).
- **Integrations and data** (FR-ITD1, FR-ITD2): IT's view of every connection, platform-wide and per project, with
  its health, credentials by name, what each agent may reach, the data-flow diagram, Check now, Turn off and
  rotation reminders. Guide: [integrations and data](docs/guides/integrations-and-data.md).
- **The development board** (FR-DEV1, FR-DEV2): each project's work as lanes, the developer briefing with the next
  step, the trace of every person and agent, and session hooks for Claude Code and Cursor. Guide:
  [development board](docs/guides/development-board.md).
- **Agent operations, the AI architect's view** (FR-AOP1, FR-AOP2): what each agent role costs, how fast it
  answers and what it is given, across projects and per project, the Optimise audit with expected savings, model
  prices, and the `ai_architect` and `compliance` personas. Agent skills are shown platform-wide and per project
  (none applies to every project yet, said plainly). Guide: [agent operations](docs/guides/agent-operations.md).
- **The public repository explains itself**: About and help in Settings, `rihmasto --version`, and a repository
  settings check.
- **Ask Rihma proposes a plain request by rule, with no model**: pause, resume, a theme, let Rihma assume, answer a
  question, decide a card, report a change, log a signal, an operation that needs nothing (build the capability
  pack, assess), run a check, accept a suggested automation; to confirm, signed. When the rules refuse it, it says
  why (`kernel/rule_propose.py`).
- Epics in a project's canon (FR-S2): a business owner or product owner creates one with a named owner, a criterion
  in the owner's words, the requirements under it and the blocking questions it depends on; each epic says whether it
  qualifies and what is missing, and the Board, Ask Rihma and `rihmasto epics` read it down to tasks, commits and
  tests.
- The person menu has light, dark and system, so the theme is reachable at phone width.
- Automations can assess a project again on a schedule (`run_assessment`), and the builder chooses which Gnomon audit
  or eval and which Health check an automation runs, named in its sentence.
- Health suggests the checks for a project's solution type, and Ask Rihma answers "Is this project healthy?", "What
  failed and what should I do?", "What checks should this project have?" and "Why did AU-001 fail?" from the records,
  with the next step.

<!-- >>> mch -->
- Projects on several machines (FR-MCH1, FR-MCH2): a project's official copy may live on a registered ssh machine and is read there read-only (branches, commits, work in progress), offline said as not measured with last seen; adopt from a machine, move the official copy between machines and back, the `official_copy` check, `rihmasto official-copy`, three MCP tools and Ask Rihma by rule.
<!-- <<< mch -->

<!-- >>> dev -->
- **Development now** (FR-DEV3, FR-DEV4): who works on what, where, now, on every machine: this computer read live,
  other machines over your own ssh read-only, a relay or any tool posting dev-event/1 or OpenTelemetry logs with a
  relay token shown once, or a reading imported by hand. Sessions are attributed to projects by folder; each machine
  says how it is read or why not; a remote session is a Swarm lane reached by an ask. Ask Rihma, the command line
  (`rihmasto devlive ...`) and MCP (`rihma_dev_now`, `rihma_dev_machines`, `rihma_dev_report`) say the same.
<!-- <<< dev -->

<!-- >>> run -->
- **Following existing deployments** (FR-DPL1..3): a project follows the places it already runs, read-only,
  through the person's own `gh` sign-in, a version address or fixed read-only commands over SSH. Each is a Health
  check (`deployment:<name>`): up, which commit or version, drift from the code line, failed deploys; a failure
  opens one incident, offline is not measured. Destinations panel, Ask Rihma, `rihmasto deployments`, MCP tools.
  See [docs/guides/following-deployments.md](docs/guides/following-deployments.md).
  Guards: only a commit hash is kept (a revision label never reaches git, which also gets `--end-of-options`); a
  name is read only when it resolves to global addresses, connected at the checked one, unless marked private; a
  person's Check now tries a machine skipped a moment ago; docker logs work on a Windows PowerShell 5.1 shell; a fix
  whose containment cannot be told is not measured on the trace; suggestions say when `gh` is missing or signed out.
<!-- <<< run -->

<!-- >>> cld -->
- Cloud agents (FR-CLD1, FR-CLD2): a project's Cloud agents view lists what cloud and remote agents (Copilot coding
  agent, Codex, Claude Code on the web, bots, scheduled agents) produced on GitHub, attributed by rule with its
  confidence, its state and whose turn it is; read through git and the person's own `gh`, read-only and bounded;
  what could not be read is not measured with its fix. New and changed outputs reach the agent channel, the Review
  and a Swarm band; a reply to the agent is posted on the pull request in a solo home or drafted to paste, as an ask
  answered by the agent's next push; Ask Rihma, `rihmasto cloud` and MCP answer and propose the same.
<!-- <<< cld -->

<!-- >>> ins -->
- **Insights from elsewhere** (FR-INS3, FR-INS4): analyses and ideas made outside Rihmasto arrive through one
  record shape (Markdown with front matter, JSON Lines or JSON) from a folder, a folder on a listed machine over
  sftp, a git fetch-only mirror, an https address, a push to the intake door at `/i/v1/insights` with an `xi_`
  token, a paste or a coding agent's MCP offer. Each is masked, attributed and de-duplicated, waits unvetted until a
  person accepts it as a change or a question or dismisses it with a reason, and is shown on Insights, Decide what
  matters, Ask Rihma and `rihmasto insights-in`. A source that cannot be read says not read now with its fix, never
  zero. [Guide](docs/guides/insights-from-elsewhere.md).
<!-- <<< ins -->

<!-- >>> rev -->
- Agent reviews and audits (FR-ARV1, FR-ARV2): a review is its own kind of work, handed to a named agent as an ask
  with a read-only brief; its findings report comes back over MCP, as the ask's answer or pasted, is kept masked by
  its sha256, ranked, its evidence checked once read-only, and each finding is accepted into a change card or
  dismissed with a reason; a change card filed for a review by mistake becomes one. `rihmasto agent-review`,
  `rihma_reviews`, `rihma_review_report`, the Agent reviews view and Ask Rihma.
- The hand-off brief states the project's own test command (FR-BTC1): a person's mapping, else its CI workflow's
  command with its folder, file, line and setup lines; never a generic command for a project whose CI states its own.
<!-- <<< rev -->

<!-- >>> conn -->
- **Test connection wherever a connection is typed (FR-RCH2, FR-RCH3, `kernel/conn_test.py`).** Beside every field
  that takes an ssh address, a repository address, a folder, a URL or a host and port, one read-only test says Works,
  Needs a fix (the reason and the steps for that system) or Not measured (why), before it is saved. Typed input never
  becomes an option, a credential is refused and never echoed, private addresses are tested only where they may be
  saved, cloud metadata never. Add the machine keeps the test of its address as its last test, signed. A project's
  typed connections are tested together on Integrations and data; Ask Rihma, `rihmasto reach VALUE [--strict]` and
  MCP's `rihma_test_connection` give the same result.
<!-- <<< conn -->

- Stage 8, maintain and evolve (FR-STG8): a project in service enters it by rule on the first passing production
  probe after a promotion, or by a person's signed Move to maintain; the Maintain view, Ask Rihma and
  `rihmasto maintain` read its health from the records (not measured never 0) and Retire it, archived with its
  records kept. A project adopted to be maintained starts there.
- Model versions (FR-MLO1..3): a register with data cards, run records and evaluations, promotion one step at a time
  through the eval gate, a one-step rollback, drift as a retrain proposal a person decides, and the training template
  of the ML profile. Model versions view, Ask Rihma, `rihmasto model-version` and a weekly drift automation.
- The causal layer (FR-CAU1, FR-CAU2, FR-G9): did a change help as a paired effect with its decision ladder, the
  canary's anytime-valid confidence sequence in shadow, a single incident's cause only as a hypothesis, and the
  claim check on agent-written prose. The MCP server export package of a delivered capability (FR-OUT8), and
  maturity, mode and title from Ask Rihma in a person's own words (FR-SCH1).

### Changed

- The product is Rihmasto by name in every file the public release ships: the first specs name the old working
  name once, as "formerly", and a scaffolded product's Server header is `rihmasto-product`. The architecture page and
  its picture name the agent swarm, the feedback loop, the project scan into the Board, Connect, teams and scope,
  machines and asks and the sync alerts, each with its code; the README's Capabilities and Status name what was
  added since 1.0.0a1.
- The design page's inbox example warns first instead of throttling lanes. The README says what is solo and what
  is team, that no GPU is needed (every role routes to a local or hosted model through Gnomon, or to your coding
  agent), and that governance is as heavy as each project chooses; signed and anchored ledger heads moved from
  designed to built.
- **One name for the factory's own project**, Rihmasto itself, on every face (the CLI, the API, the cockpit, the
  demo); the cockpit's brand reads Rihmasto.
- `rihmasto status` names each open question's Q-id, and `answer` and `assume` take the question card's C-id too.
- `rihmasto doctor` and the help recommend Gnomon 0.6.7, the latest.
- MCP's Ask Rihma, and the agent channel, answer by the cockpit's Ask Rihma rules when the records do not.
- The developer briefing and Ask Rihma's "help" and "what should I do next?" answer for the persona asking: what
  they can do now, and who else must act (with Nudge them, or Switch to that persona when working alone).
- "Everything" applies in a project's Inbox too, and the Inbox across projects decides several changes together.
- A hand-off is the agent's card on the Board (waiting for its change to be accepted, or in progress) and counts as
  an agent session in the briefing; "Hand off T-002 to Claude Code" in Ask Rihma opens the dialog with both chosen,
  and "generate an automation ..." lands in Describe it, read.
- A demo home answers Ask Rihma from the map and keeps its own lanes unless asked otherwise.
- Destinations place preview and demo as development (D-0026): Deliver to test on a plan without a test environment
  says so and how to add one, instead of reprinting an old release.

### Fixed

- **Pages open fast on a real home (FR-PRF1).** On a home of sixteen projects the scorecard took up to a minute cold
  and was measured again after a minute or any project's write; Context health, Connections, the fixes, Agent
  operations, Insights, a project's context map and console took 5 to 90 s. Each area's cells, where a project
  lives, the fixes, the context packs and the sync alerts are now kept per project while its records, commits and
  the home's settings stand (`kernel/kept_answers.py`): one project's write measures that project again, a kept
  answer past its fresh time is served with when it was measured while it is measured again in the background, and
  the cockpit measures them in the background when it starts (`cockpit/warm.py`, `RIHMA_NO_WARM=1` turns it off)
  and writes what it keeps to the home's `_cockpit/kept.json`, read back at the next start, so the first page after
  a restart is served at once, saying when it was measured.
  Applying a fix reads only the named projects' fixes; git reads many files with one process; deploy targets are
  matched by name on the few files that can be one.
- The scorecard's sentence counts each project once, by its worst problem, so "16 projects: 2 failing, 14 need a
  look" adds up (FR-SCO1-AC-7).
- **Agent action ids are unique.** The queue keeps its last 100 asks and gave every new ask the same id after
  that, so an agent polling a pending action could read another action's verdict and a person could not decide
  it. Ids now count on from the highest ever kept; asks and decisions are written under the queue's lock.
- **Eval results say what needs action.** IT checks now shows each Gnomon eval's latest verdict, summary and findings
  beside its trend, not only the trend squares. On both IT checks and Health, findings are labelled **Action needed**
  or **For review**, suggested fixes are shown as actions rather than buried in evidence, and required findings can
  be made change proposals in place. A passing data-flow register therefore shows its destination summary and marks
  hosted-destination information as review, while compliance gaps name the fix and offer **Make it a change**.
- Compact boxes stay open for review (FR-CMP2): a compact Set up this project keeps its Expand after a reload; the
  head and Expand agree after Customize, and a section back to Normal has neither; two sections no longer share a
  key; the Agents strip made compact has one Expand; a compact section's Expand comes first and is the cut line, and
  a hidden control taking the focus opens it; the side panel follows what is decided in it and shows its toasts; it
  shows lists in full, and Expand shows only where something is cut. A section's saved size may need setting again
  once, where its key was the shared one.
- The agent channel holds up in daily use: a long question no longer breaks it, a person's questions no longer
  use up the agents' hourly cap, each message is answered once while the panel polls, only a request asks a
  coding agent, Connect a coding agent and the next-step buttons land where they say, an agent answers only
  with reply_to and its reply command runs, and the sync answer is short (FR-CHN3).
- Start here's first step on an adopted project says what Alignment reads and what it cannot, and after a read names
  the sources it left unread, so an old document is not taken for the current plan (FR-LND2).
- Correct it and the steps that point at Overview go there from the Board or the view last used; the Board's next
  development step and "where do I start?" agree with Start here (FR-LND2).
- Each project keeps its own task filters; a task waits for its dependencies and its open decision before it is
  started; a person's done has its own lane and moves the board (FR-LND2).
- The cell's whole log stays once it stops; a job's changes end when it ended, and an adoption's are its project's;
  on a phone the page starts at Start here (FR-LND2).
- A mistyped project, question or card id, or a wrong verdict, on `status`, `answer`, `assume`, `decide`, `run` or
  `change` is one line on stderr with the ids there are, and exit 2, never a traceback.
- Ask Rihma: "use Claude Code as the model" goes to Models setup's Use Claude Code (`rihmasto models use
  claude-code`), not the IDE journey; a how-to naming a control by its label ("how do I ask Gnomon in the
  workspace?", "how do I use data-flow diagram?") goes to that control, not a generic plan; a built project's AI
  tools say it has no repository AI-tool setup and open its AI tools tab, which every project now shows.
- A comment through MCP or Ask Rihma on a requirement, criterion, task, release or card that is not there is
  refused with the ids there are.
- Every server's help and guide name `$RIHMASTO_HOME` first, all ten personas and the `rihmasto-*` commands; the
  embed server finds its home as the other faces do.
- `python -m unittest tests.test_contract_trace` runs on its own, and a test imports every test module that way.
- A cockpit started with a relative `--home` runs the Console (the home is made absolute); a working copy that
  cannot be made is a 409 with one plain sentence, not a cut-off git command line.
- "Run it with Gnomon" says Gnomon is not installed before anything is filed; the Board's harness filter lists
  harnesses only.
- A hand-off brief hands on only open feedback; an unknown change in the dialog is said in words and the brief kept.
- A rejected or deferred defect withdraws its which-requirement question.
- The board's filters are per project and say how many cards they hide; a note about a card not in the view leaves
  with the view; Select buttons on the assessment replace what is ticked; an update card in the Inbox across
  projects reads as a sentence; Settings fits 390 px; the trace says a scripted stand-in is scripted and how a
  builder round ended.
- Saving enforcement levels is no longer read back as opting out of Gnomon's enforcement: the two have their own
  ledger kinds and Ask Rihma ids.
- "Run the tests" on a built project runs Health's Test suite check; one failed automation run opens one incident;
  "every 15 minutes probe production" keeps its schedule.
- Audits & evals show Running while their job runs and their result when it ends; Incidents show new ones without a
  reload, wrap within 390 px, do not close while their check still fails, and say what a remedy really does.
- The enforcement preview names personas in words and counts what Save counts; Check now says not measured when
  nothing runs; a demo home shows its scripted model and its own stores and contacts no outside host; navigating
  never meets a missing main area.
- Never lost when something breaks (FR-NVL3): one unreadable project.json no longer takes the whole cockpit down; a
  write the disk refuses records nothing and says so plainly; runs in flight at a restart show as interrupted or still
  running, with Stop and Run it again; a removed project's link says who removed it and where its records are; a run
  ended from outside, a panel with no usable answer, a relative `--home` and a shared lanes root are each said as
  what they are; Data and context and Home stay quick with 30 projects; every empty or warning item offers Why? Ask
  Rihma with the right subject, scope and reason; automations, team mode and a slow or nonsense model never leave a
  dead end ([never lost](docs/guides/never-lost.md#when-something-breaks-fr-nvl3)).

## [1.0.0a1] - 2026-11-25

The first alpha. Everything since the first public snapshot: Rihmasto now works on existing projects day to
day, beside your own IDE and agents; one person holds every persona by default and a team can come later;
failures become incidents with remedies; the knowledge graph, the context and data layer, Gnomon's audits and
evals, automations, checks, Review and Insights are views of their own; and the documentation is rewritten
around scenarios. Still alpha: the delivery roads beyond the local preview, proxy sign-in, notices and data
connectors are tested only against stand-ins, and the live acceptance run with real models has not happened
yet.

### Added

- **Never lost answers right** (FR-NVL2): Rihma checks the premise (a view with data is *not empty here*, with
  what it shows), reads a typed question's subject (*why is cost not measured?* is about cost, *the page* is the page
  you are on), answers *why did it fail?* from the last failure on the page, names a not-measured value by its label
  and follows its own hint; every run keeps the enforcement in force when it ran; a triage's proposal holds only what
  your persona may decide (a refusal says who may and records nothing); **Decide what matters across projects**
  (`#/decide`, `GET /api/triage`, and from Home in Ask Rihma) ranks what blocks work in every project with one
  proposal for the rest; Ask Rihma's triage, assumption, enforcement and who-acted rules take only their own
  questions (`kernel/neverlost_ask.py`, `kernel/triage_all.py`).
- **Never lost, who acted and decision triage** (FR-NVL1; the owner, 2026-11-25: "If I get some null results on
  any views ... the agents of Rihmasto will always get me back on track"; "I got 50 decisions. Can you prioritize
  those that block work? And assume me the answers."): **Why? Ask Rihma** on every empty state, not-measured value,
  error box and failed action opens Ask Rihma with the context and answers by rule why, with the step that fills
  it as a button (`kernel/neverlost.py`, `cockpit/static/neverlost.js`); **who acted** under every Ask Rihma
  answer and on every run in a project's Who acted view (agent and role, harness and model, local or hosted,
  whether Gnomon's contract, criteria and gate applied; `kernel/who_acted.py`); **Harness and enforcement** in
  Settings and per project, Gnomon's enforcement on by default with an explicit, recorded opt-out that never skips
  the gate (`kernel/harness_enforcement.py`); **Decide what matters**: the blocking few ranked with why and one proposal
  that assumes the rest, each recorded as the person's delegated choice (`kernel/triage.py`), with assumption
  weights that grow as work touches them (`kernel/assumption_weight.py`). The same by chat. A browser test walks
  every view as every persona on a sparse and a full project and fails on a raw null, undefined, NaN or an
  unexplained empty region. Guide: [never lost](docs/guides/never-lost.md).
- **Live progress for long jobs** (FR-PRG1; the owner, 2026-11-25: "'Assessing' should show some nice
  visualization of progress in different areas, since it seems to take minutes."): a job reports a plan (its
  groups and steps) and then each step as it starts, ends with its counts, fails (why) or is skipped (why),
  with its findings so far (`kernel/progress.py`). An assessment reports it (reading the code; one rule check
  per area and the security scan; each perspective of the panel with its model; the record) without changing
  its result, and can be cancelled between two steps, recording nothing. The Assessment tab shows it as rows of
  tiles that fill as each area runs and ends, with each area's findings as they land, the time taken, an
  estimate from the earlier runs of the same project ("first run: no estimate" when there are none), the step
  running now in words, Cancel, and a hand-over to the result (`cockpit/static/progress.js`); the same view,
  small, is on the Overview, in Ask Rihma ("how is the assessment going?" is answered from the progress), on an
  adoption's job and walkthrough, and on a folder scan; gate rounds, deliveries and audits that print their
  steps use the same adapter (`kernel/progress_jobs.py`). Routes: `GET .../assessment/progress?since=<cursor>`,
  `POST .../assessment/cancel`. An assessment by rule that takes longer than 20 seconds now goes on in the
  background (202) instead of holding the request. Guide: [assessing, and watching it run](docs/guides/assessment.md).
- **Choose a folder or a file by browsing** (FR-PICK1): every field that takes a path on the cockpit's machine
  (New project's existing project and a folder as the need, Add material, Shape it in chat's attach, Settings >
  Folders the cockpit may read, an automation's rescan folder, a Google Cloud road's workload identity file and a
  walkthrough's folder step) has **Browse…**, the computer's own folder dialog when you sit at the cockpit's
  machine, and **Browse here**, a folder browser in the page from any computer or phone: recent folders, the
  roots, home and the drives; git and project badges and whether the cockpit may read each folder; a filter and
  the keyboard; Allow it for a folder outside. Choosing a project's folder starts its scan at once. Browsing
  reads under source_guard's rules, never through a link out of the allowed folders, and records nothing
  (`kernel/pick.py`, `kernel/pick_native.py`, `cockpit/pick_routes.py`, `cockpit/static/picker.js`). Ask Rihma's
  "adopt the project in C:\dev\x" or "open the folder picker" offers Plug in an existing project from that folder.
- **Every view in the reader's words, and layouts that follow the person** (FR-UXO1 AC-8 to AC-11): every
  page and project view, the dashboard widgets, toasts and dialogs say each concept with one word from a glossary
  in `cockpit/static/words.js` (business word, technical word, explanation): a business owner reads "decision
  record", "acceptance check", "quality check", "attempt", "Done", "Stuck task" and "Design and checks" where a
  developer reads "ledger", "criterion", "gate", "round", "Merged", "Escalation" and "Spec and architecture"; a
  technical term a business owner still meets is a glossary term whose tooltip explains it. Filler wording is
  gone and listed in `SLOP`. Every empty view says what would appear and how it gets there. Customize's
  per-view layouts and capsule tabs are kept on the server per person (`GET`/`PUT /api/view-layouts`,
  `cockpit/viewlayout_routes.py`, `_cockpit/view-layouts/`, outside every ledger), so they follow the person to
  another computer; layouts an earlier version kept in a browser move there on first load, Reset clears them
  everywhere, and Ask Rihma's layout change is saved only when kept. `tests/test_ui_words.py` reads every view
  as a business owner and as a developer.

- **A cockpit that says what it is about and asks plainly** (FR-UXO1, the owner's feedback of 2026-11-24/25):
  a scope bar names all projects or the one project, whose accent the frame then takes, with a switcher (recent
  first, "← All projects"); inside a project the sidebar is the project's, never a second copy of its views, and
  every page title states its scope ("Inbox · all projects"). A project's views are five **capsules** (Now,
  Build, Run, Govern, Agents), each with its own short row, opened per persona and counting what waits there;
  views join by `registerView` (`cockpit/static/capsules.js`), the horizontal tab row and "Show all views" are
  gone, and `#/p/<pid>/<view>` links still work. An **Inbox card** leads with one plain "Decide:" line
  (`kernel/card_words.py`), offers its choices with a meaning each and none chosen, asks "Why? (optional, saved
  with your decision)" only after a choice, keeps **Add a comment** apart and folds its ids under Details; the
  Inbox across projects groups by project. The **Delivery square** explains itself in one line, switches
  between all projects and one, and opens with five lanes whose counts link to their items. **Ask Rihma** says
  what it talks about (this view, this project, the whole platform), says when a question named another
  project and it switched, names each proposal's target, and answers how-to questions with numbered steps for
  this project, its commands filled in with a Copy button and the action that opens the place
  (`kernel/assistant_howto.py`). **Customize** works on every view (sections shown, hidden, moved, resized)
  and on a capsule's tabs (hide, pin), never hiding a decision that waits, with Reset and Ask Rihma's previewed
  changes. Wording differs per persona where it should (`cockpit/static/words.js`), and every view works at
  390 px: one row of capsules, chips, sheets, stacked tables and 40 px targets.
- **Working on an adopted project, day to day** (FR-RPJ1-AC-17 to AC-22, found by feeding in a notes-and-scripts
  folder): the hand-off brief says the project's adopted state and its goal with what its README says, each
  finding and insight as a sentence, and its own test command (or that none was found), never the paved road's
  suite; Ask Rihma answers "how do I work on this in my terminal?" with the project's id and the commands to
  copy, and Take me there to Open a terminal here; a change to the project itself ("make the script do this and
  add a smoke test") gets goal help; Plug in an existing project says a folder is adopted already, with Open it
  and Adopt it again; How it is held says why a baseline is not measured and how to check the tests; Alignment
  says what would appear when it found nothing; an SVG diagram page is read by its labels; service units
  with no package manifest point to the Knowledge or tooling kind; and an adopted project's page names who
  adopted it as requested by (FR-RPJ1-AC-23).
- **Working on an existing project, dogfooded on a large real game repository**: the Console offers the commands
  the project's own AGENTS.md and CLAUDE.md state, with their file and line; Ask Rihma answers "how do I work on
  this in my terminal?" with the project's real id, the workspace open and submit commands and Take me there to
  Open a terminal here; goal help for a change to the work itself (make it faster, fix a bug, add a level) offers
  a branch of your own and its own commands; the hand-off brief tells the agent to follow the project's own
  instructions (FR-RPJ1-AC-17). For large repositories: a monorepo's dominant folder is split into areas
  (`apps/game/assets`), the lore index puts lore and world folders first and leaves out AI tools' dot-folders,
  folders set aside (`archive/`, `attic/`) give nothing to the structure map, a bookkeeping line ("Priority:
  High") is never a requirement's statement, the kernel's own commits never write the tree out (accepting an
  alignment item takes a second, not minutes), and every clone keeps Git LFS files as pointers and checks out
  long paths, so the console, a workspace and a lane open (FR-RPJ1-AC-18, `kernel/git_clone.py`). Plug in an
  existing project reads folders allowed in Settings and says when a folder is adopted already, with Open it
  (FR-RPJ1-AC-4, AC-8).
- **The data and context layer, visible** (FR-CTX1, D-0024 item 2): a project's **Context** view shows what
  Rihmasto knows and where it came from (sources, the canon, the ledger and its integrity, the graph, the spec and
  contract, model runs, what is stale, what is kept on disk) and what each Rihma agent is given right now: the
  context pack of the intake panel, the spec, the holdout author, the builder, the verifier, Ask Rihma, goal help,
  an agent channel answer, the hand-off brief and the MCP tools, part by part, with sizes, budgets, what was
  compressed and what was left out and why (content by persona; holdout content never). A compression audit
  (`rihmasto context audit`) flags packs over budget, lines said twice, stable-prefix violations and oversized
  outputs; the **Data and context** page shows the Context health per role, every store of the factory home,
  every ledger's chain, retention, and a signed clean-up (`rihmasto data cleanup`, `rihmasto data apply`). Ask
  Rihma answers "what does the verifier get for T-003?" and "why didn't Rihma know about X?"
  ([docs/guides/context-and-data.md](docs/guides/context-and-data.md)).

- **The Knowledge graph view** (FR-GRV1, [guide](docs/guides/knowledge-graph.md)): look at and filter each project,
  or every project at once, as a knowledge graph of its records as the ontology links them (requirements,
  criteria, tests, tasks, questions, assumptions, decisions and cards, comments, signals, releases and packs, agent
  runs, models and revisions, people), each node with its kind, label, state, time and record. Filters by kind,
  relation, state, time window, words and "only issues", and focus on a node within one to four links; the issues
  found are highlighted (a requirement no test checks, a test without a requirement, a decision overturned, a
  requirement on a refuted assumption, a broken link); a large graph shows at most 300 nodes and says how many
  more are not shown, by kind. In the cockpit: a project's **Knowledge graph** view and the page across projects,
  drawn by hand in SVG with pan, zoom and keyboard navigation, a table twin that is the default on a phone with
  the filters in a sheet, **Saved views** per person (kept outside every ledger), the mode it opens in, **Pin to
  Home** and **Reset to default**. Ask Rihma answers "show me how requirements trace to tests in ..." with Take me
  there to the view with those filters in the route, and explains a node. `rihmasto graph view <pid>` (or
  `--all`) with the same filters, as text or `--json`. Never holdout content or a credential-looking label; with
  access enforced, only the projects a person holds a persona on.

- **Destinations** (FR-DST1, D-0023): a project's Destinations tab, `rihmasto destinations <pid>` and the
  overview's **Where this goes** show every place its capability goes, read from what exists: each
  environment on its paved road with the release, URL and health; the data integrations it reads or
  writes; the website chats, relay subscriptions and MCP, HTTP and OpenAI faces it is used through; and
  the registries and outputs it is published to. Each is planned, configured, delivered, healthy, failing
  or not measured, with what is missing said exactly, and Deliver to test, Promote to production (IT's
  deploy gate decides), Publish, Open and Investigate. `rihmasto publish <pid> --to <registry>` pushes a
  release's image with the docker CLI to a registry IT names in `registries.json` (GHCR, Artifact Registry,
  ACR, Docker Hub), credentials by name only, test first and production only through IT's deploy gate,
  and writes an MCP registry entry as a file a person submits. A feedback round (Check now, `--check`, or
  the new **Destinations** check in Health) probes where it runs; a destination that becomes failing opens
  an incident, posts in the agent channel, is listed in the Review and fires the `destination_failing`
  automation event, with `published` and `delivered` beside it. Ask Rihma answers "where is this running?"
  ([docs/guides/destinations.md](docs/guides/destinations.md)).

- **Set up every project, suggested and described automations, archive and remove, UI and chat parity**
  (FR-SET1): a project's Overview opens with **Set up this project**, each feature that applies set up,
  offered with one signed click, or not applicable with why (`rihmasto setup`); a project is scanned for
  **suggested automations** from its shape and state, each with a one-line reason, set up with one click or
  dismissed and remembered (`rihmasto automations suggest|accept|dismiss`); **Describe it** turns words in
  English or Finnish into a draft automation with its summary and a dry run, by rules without a model and by
  the assistant model, checked against the allow-list, for the rest (`rihmasto automations describe`); a
  project is **archived** (hidden from every list, read-only, restorable) and an archived one **removed**
  after a confirmation naming it, its records exported first (`rihmasto project archive|restore|remove`,
  Projects, Archived and duplicates); Ask Rihma proposes each of these, and any other cockpit write, as a
  checked `act` whose request comes from the kernel's table of operations; and `tests/test_parity.py` keeps
  every cockpit control, assistant action and signed command with its other half
  ([guide](docs/guides/project-setup.md)).

- **Round three wired together** (FR-HEAL1-AC-10 to 13, FR-PPL1-AC-9): an IDE agent's failure the observability
  hub saw it not recover from opens an incident with the hub project and session ids; a failed Gnomon audit opens
  one with its findings, and a role eval where a model answered wrongly one with each wrong case
  (`kernel/heal_evals.py`). In solo mode the solo person approves learned remedies, feedback proposals and pull
  requests, Rihmasto's own included ("IT, or the solo person", `kernel/heal_approval.py`); in team mode approvals
  follow the team's roles. Approved prompt rules (`heal/prompt_rules.json`) are read by every agent prompt through
  one hook (`kernel/prompt_rules.py`): the intake panel, the spec, Ask Rihma, goal help and the agent channel's
  answers. Solo mode's table of the persona each write needs covers every write route
  (`cockpit/solo_routes.py`), the four streams' and the assume, settle, delegation revoke and automation routes.
- **Simple for one, governed for many** (FR-PPL1, D-0024 item 4). **Solo mode**, the default for a new home: one
  person, named once on the first visit, acts in every persona. "Viewing as: everything" shows every card they
  may decide; each decision is signed with the persona it needs and the record names it ("decided by Aino as
  IT"); the persona picker stays in the person menu as a lens. **A persona given to an agent** by delegation
  (kinds of card, verdicts, a count, an expiry): a Rihma agent decides by the factory's rules, a named agent
  through the bridge with `rihmasto access agent-decide`, never beyond what the delegation covers, shown as
  "operations: delegated to ops-agent until <date>". **Team mode** (Settings, People and access, or
  `rihmasto access team`): the platform's own users (added, invited with a one-use link of which only the
  sha256 is kept, deactivated; no password), an identity provider's groups mapped to personas (Entra ID, AWS
  ALB, Google IAP or any OIDC; its keys fetched once or pasted; Test with a token), project roles, the projects
  each person sees and the pages each persona sees. Moving from solo to team keeps every record, and the solo
  person keeps this machine's account so the command line signs as before. The first visit asks **Just me** or
  **A team**; Ask Rihma proposes switching the mode, adding a user, mapping a group and giving a persona to an
  agent, and says who may decide a card. New commands: `rihmasto access mode|who|test-token|team|solo|user-add|
  user-set|link|group|role|idp|keys-fetch|agent|agent-decide`. IT's own access file still governs whenever it
  is there (docs/guides/access.md).
- **Audits and evals (FR-EVL1)**: Rihmasto runs Gnomon's own capability-based audits, benchmarks and evals on a
  project's repository, headless: the security posture, the guard attack corpus, the compliance mapping, the data
  flow register, the agent metrics, audit trail integrity, a change judged by the surface, the eval on the
  project's own tasks, chaos, doctor, and from a Gnomon source checkout the claim check, the context cost and the
  degradation contract (`kernel/gnomon_evals*.py`). Each says what it measures, needs, costs and whether it calls
  models. Whether it runs here is read from the machine's own `gnomon --help`. A run from the cockpit is a job
  with its log streamed, recorded as `eval_ran` (scores and findings, never a prompt or source), kept with its
  history and trend. Each audit is a check kind (a weekly Gnomon audit is `every: 7d`) and an automation action
  (`run_eval`, template **Weekly Gnomon audit of this repository**). Insights has a tile per audit in QA,
  Governance or Context drift. Review says "an audit found N new issue(s)". A finding becomes a change proposal in
  one click, and goal help and Ask Rihma can propose running one. A model-calling eval on a confidential project
  is refused while its role is hosted. **Rihma's own evals per role** (intake questions, spec testability, Ask
  Rihma answers, goal plans) compare the configured model with others, and Models setup shows them under **On our
  evals**. `rihmasto evals list|run|history|findings|change|roles`; Audits & evals on the Health tab and page;
  docs/guides/audits-and-evals.md.
- **Self-healing by default** (FR-HEAL1, D-0024): every server error, failed or lost job, failed action, broken
  or empty view, refused step, failed check, automation or runner, degraded scan and "Something's wrong here" is
  an incident with a stable, secret-free fingerprint, its masked context and a ledger record
  (`kernel/incidents.py`). The cockpit never shows a bare error: what happened in plain words, Try again, the
  remedies Rihmasto knows (`kernel/immune.py`: built-in ones, and learned ones a person approves once, offered
  first and applied on their own only when safe) and **Investigate with Rihma**, whose diagnosis, classification
  and trace go to the incident's channel thread (`kernel/heal_investigate.py`). A proposed fix goes through the
  gate on a branch of its own and its pull request opens with `gh` only on a person's approval
  (`kernel/heal_fix.py`); a Rihmasto bug is prepared against the development repository for the owner. "This is
  unclear / this is wrong" feedback becomes wording, assistant rule and prompt changes a person approves
  (`kernel/feedback.py`); a scan that fails or runs long degrades to a partial map (`kernel/heal_feed.py`). The
  Incidents page and tab, What Rihmasto learned, What's next, Home, Review, Insights and Ask Rihma show them
  ([docs/guides/self-healing.md](docs/guides/self-healing.md)).
- **The round-two features wired together**: an automation can run a check (`run_check`, registered when the
  automations load) and re-read a repository for alignment (`align_scan`), with the templates **Notify when a
  check fails** (FR-CHK1-AC-10) and **Re-read the repository for alignment when it changes** (FR-ALN1-AC-10);
  the section for the IDE agent carries the accepted alignment and its open gaps (FR-ALN1-AC-9); Insights
  measures the checks from their `check_ran` results and the repository drift from `alignment_scanned`,
  `alignment_accepted` and `alignment_rejected` (FR-INS1-AC-8); every role's model run (analyst, holdout author,
  verifier, assistant) is recorded in the project's ledger as `model_run` with its role, model, endpoint,
  tokens, priced cost and duration, never the prompt (`kernel/model_usage.py`), and a refused step above the
  autonomy cap as `autonomy_capped`, which Governance counts (FR-INS1-AC-9); Health and Insights sit in the
  sidebar once each and Home says a failing check once (FR-INS1-AC-10); Plug in an existing project offers Open
  Alignment and the AI tools card once adopted (FR-WLK1-AC-10); the distribution lists every package directory
  (FR-REL1-AC-5).
- **The Review, the Google Cloud road and the agent bridge wired into the merged streams**: the Review reads the
  record kinds the streams really write (failed automation runs, checks and console commands, refused runners,
  paused automations; FR-REV1-AC-8) and fills **From agents** from the agent channel (FR-REV1-AC-9); its
  **Morning review digest** runs as an automation too (FR-REV1-AC-10); a Cloud Run job fires the life-cycle
  events like any road, has a **Scheduled job executions** check, and its failed execution shows in the Review
  and in Insights' health (FR-GCP1-AC-8); goal help plans a Google Drive goal with the Drive integration and the
  Google Cloud road (FR-CPL1-AC-6); Insights counts agents' proposals and Rihma's channel answers
  (FR-INS1-AC-11); the hand-off's "Run it with" names the project's builder runner.
- **The coding agent you already have, wired in** (FR-HMD1-AC-9): the agent channel's Rihma answers and goal help
  go through the same guard as every model call, so a harness-backed role answers there too, each run recorded
  once as `model_run` in the project's ledger with its harness and task; Insights' usage shows the harness as the
  runner; goal help offers "Use the coding agent you already have" when no model answers.
- **Run Rihmasto with the coding agent you already have** (FR-HMD1): with no API key, Claude Code (your
  login), Codex or OpenCode can answer the text roles: the analyst (intake, the spec, Shape it in chat),
  the holdout author, the verifier and the assistant. Each one runs headless as a text completion with no
  tools, in an empty folder, never given the repository, the contract or the holdouts. The verifier is
  given the change's diff in its task. `rihmasto models use claude-code [--roles ...]` (signed and
  recorded), **Use Claude Code / Use Codex / Use OpenCode** in Models setup, and Home's "No API key?
  Claude Code found: use it" set it up. Models setup lists the harnesses on this machine with their
  versions, Test sends its tiny prompt through the harness, and `rihmasto doctor` suggests the one it
  finds. Each call is a `model_run` in the ledger with the harness, its version, the model, tokens and
  cost, and the honest assurance "not through Gnomon's lane: no Gnomon audit trail for this call". The
  verifier stays another model family than the builder, and a confidential project refuses a hosted
  harness (an OpenCode on a local model can be declared private). It is slower than an API endpoint and
  spends your subscription: the pages say so. The builder's harness stays a cell runner. A proposal for
  Gnomon to run and record such calls itself is in `docs/upstream/gnomon-harness-provider.md`.
- **Real projects of every shape** (FR-RPJ1), after the owner's five real projects were fed in through New
  project: housekeeping files (ignore lists, editor settings, checksums, `.env.example`, lockfiles) are
  listed, never read, and the root README is read first and in full; a `.zip` is read inside, never
  extracted, size-capped, zip bombs refused; a copy's text is read once; a git repository is scanned as its
  last commit, with "N uncommitted changes (and M untracked files) are not in the last commit" and **Adopt
  the working copy as it is now** (`--working-copy`); a folder adopted already says so, with **Open** and
  **Adopt it again as a new project**; a workspace of several repositories lists them, **Adopt each as its
  own project** or **the folder as one**; a long scan shows its progress with **Cancel**, and a refusal says
  what to do (**Allow C:\dev**, or "Ask IT to allow it"); **Settings > Folders the cockpit may read**
  allows a folder without a restart; a confidential adoption says "Adopting works (it calls no model)" with
  **Use my local model for these roles**; a folder of documents only offers **Track and evaluate this
  work** (`--documents`). Five new work profiles (game, ML experiment or model, knowledge or tooling,
  library or CLI, data pipeline), with their gates and recognised from files too; **Kind: not chosen yet**
  in the header. An adopted project shows its real state instead of the seven stages, its maturity is
  asked ("How is it used today"), a failed baseline is a health item, a stated test command runs as the
  baseline after a yes (`rihmasto baseline`), **Set up the watch** watches it through the automations, and
  its **Areas** (inventory and activity by area, design and lore documents) are a card, served to Insights
  and answered by Ask Rihma.
- **Agent observability** (FR-OBS1, docs/guides/agent-observability.md): an opt-in module (off by default,
  in no preset) and a per-project **Agent sessions** view for developers and IT, read from the team's own
  agent observability hub over its read-only HTTP API: sessions by harness over time, rework hotspots,
  failures and whether they were recovered, contract read before edit, session trajectories and the hub's
  hash-chain verdict with what it attests, each "not measured" with why and how when the hub has nothing,
  and each linked into the hub. IT sets the hub's address (loopback or private at once; a hosted one only
  with explicit consent, over https; a token only by its environment variable's name). A developer or IT
  maps the project to the hub's project (suggested from the repository's catalog annotation, git remote or
  folder name), recorded. Adopting or attaching notes the hub's hooks by file name only, and the AI tools
  card offers the module. A snapshot records counts and ids in the ledger, and `agent_rework_heavy` or
  `agent_failure_unrecovered` when something is new; an automation action and three templates use them.
  Hooks for Insights, Review, the agent channel, the copilot's catalogue and the checks
  (`kernel/agentobs/feeds.py`); Ask Rihma explains the view and proposes turning it on and mapping;
  `rihmasto agentobs status|settings|show|map|snapshot`. Rihmasto installs nothing and writes nothing
  into the repository.

- **The owner's decisions of 2026-11-24** ("1. Yes 2. Skip 3. Agreed 4. Ask"), after a journey test walked
  their real flows:
  - **A new kind keeps only what a person chose** (FR-CHG1-AC-11): changing a project's kind of work and
    going back to the questions withdraws the assumptions the factory made on its own, "made for the old
    kind", and keeps the answers and assumptions a person chose; the settings preview counts what is kept
    and withdrawn, and the panel that runs again is told only the person-settled ones.
  - **Confidential work skips a hosted fallback** (FR-MAT1-AC-10): a role whose primary endpoint is local
    but whose fallback is hosted is no longer refused; the lanes a confidential project's calls run in are
    compiled without the hosted fallback, so Gnomon cannot reach it, and `confidential_fallback_skipped`
    records the skip once per run. A hosted primary is still refused.
  - **Look at the spec before building** (FR-CHG1-AC-12, AC-13): at explore and demo a project a person
    makes waits once, before its first build, for Go or Skip on its spec, in What's next and the Inbox;
    **Build without waiting for me** in New project and Project settings (`--build-without-waiting`) turns
    it off; a delegation may say Go (`go_ahead`, rule `go`); pilot and up keep the plan's approval; the
    scripted demo sets it off.
  - **Adopting asks the kind when it is not clear** (FR-X1-AC-4): an adopted project whose kind is not
    clear from its title, README and files gets the "Which kind of work is this?" question card with the
    candidate kinds, instead of a web app; one clear candidate is taken and said with why.
- **Models setup sees a key Gnomon holds** (FR-MDL1-AC-10): an endpoint whose key Gnomon keeps (`gnomon
  key set`) reads "key set by Gnomon", by `gnomon key list` (names only), not "no key"; when Gnomon cannot
  say but its credential store exists, "Gnomon may have its own key for this host". Rihmasto never opens
  the store. `rihmasto doctor` counts such a key as set.
- **Other harnesses as cell runners** (D-0019, FR-HRN1): the builder and the verifier can run with
  Claude Code, Codex, OpenCode or any command a team names instead of Gnomon, per role, for the
  factory or one project. Gnomon stays the default and the reference. Another runner is chosen on a
  **Cell runner** card only IT decides, with the version found on the machine pinned; a run with
  another version, a runner not found, or the docker sandbox where Docker does not answer does not
  happen (`runner_refused`). Each harness gets the task's envelope, its write scope and protected
  paths and the project's own conventions (AGENTS.md, CLAUDE.md, rules files), never the holdouts.
  After its run the gate checks the write scope and the holdout custody beside the suite, the trace,
  fail-first and the independent verifier (another model family, whichever runner); a change that
  fails any of them never merges. The optional docker sandbox mounts only the working copy, with no
  network but a proxy to the model endpoint. Every round's record, the ledger (`runner_ran`) and the
  evidence pack (`cell-runners.json`) name the runner, its version and its assurance: "in-run policy
  enforced by Gnomon" or "checked after the run", never the one shown as the other. Settings >
  Runners, a runner line in Project settings, and `rihmasto runners list|check|set`
  ([guide](docs/guides/harnesses.md)).
- **Your IDE and Rihmasto** (FR-AGC1): a project's AI tool configuration is recognised by rule and
  followed. The scan reads `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursorrules`, Cursor rules (with
  their description, globs and alwaysApply), Copilot, Windsurf and Cline instructions right after
  the README, then Claude skills (with their bundled files listed), subagents and slash commands;
  hooks, permissions and MCP servers by name only; personal settings never. Nothing found is run.
  The material map shows them as **How AI tools here are set up**. Intake's and the assessment's
  panels are told the conventions; adoption's baseline runs the test command they state (shell
  syntax never); a builder cell on an adopted project gets the instructions that apply to the files
  it may write. An adopted or attached project's Overview shows **AI tools in this project** and
  **Work on it from your IDE** (MCP configuration for Claude Code, Cursor and Codex, how a change
  comes back, and a section to paste into your own AGENTS.md); `rihmasto ide <pid>` prints the same
  and writes nothing ([guide](docs/guides/ide-and-rihmasto.md)).
- **Automations** (FR-AUT1): a trigger (a schedule, a ledger event, an inbound webhook ringing, or new
  commits on an attached or adopted repository), an optional guard, an action from an allow-list
  (advance, gate, re-scan a folder, notify, open a change proposal or a signal, rebuild an output, run the
  project's own tests in a sandbox, ask a model and post a comment), a scope (one project, a list, a tag,
  a profile, a source, or the factory) and limits (runs per hour, a circuit breaker, quiet hours, a dry
  run), owned and signed by a person and run with their rights, checked again before every run. Never a
  decision. Recorded as `automation_set`, `automation_ran`, `automation_paused` and the like. The
  cockpit ticks every minute while it runs; `rihmasto automations tick` runs from cron or Windows Task
  Scheduler (`install-help` prints the line). The Automations page with scope filters, templates and a
  builder that shows the kernel's plain-language summary before saving, and an Automations tab on each
  project with its tags. Inbound sources bind to projects (`hooks add --bind`, `hooks bind`), and a relay
  subscription can be one project's own (`relay subscribe --project`)
  ([guide](docs/guides/automations.md)).
- **The four together** (FR-HRN1-AC-11 to AC-13, FR-AUT1-AC-16): a harness other than Gnomon is given
  the project's conventions recognised and matched as a Gnomon builder's envelope matches them, for
  the files its task may write (and not twice on an adopted project, whose envelope already holds
  them); a confidential project's role run by another harness on a hosted model, or outside the docker
  sandbox, is refused as a hosted role is (`confidential_refused`); a runner card waiting on IT shows
  in the project's What's next (opening Settings > Runners for it) and in the Inbox beside the trust
  and road cards, as the go-ahead card does; an automation never says Go or Skip on the look at the
  spec, nor approves or declines a runner.
- **Automations on the life-cycle steps and their transitions** (FR-AUT1-AC-17, D-0023): a concept
  validated, the spec or plan approved, the first build through the gate, a release on a test road, a
  promotion to production, a rollback and a failed check are each a clear record an event trigger names
  (`concept_validated`, `plan_approved`, `first_build_passed`, `release_reached_test`, `promoted`,
  `rolled_back`, `check_failed`); `first_build_passed` and `release_reached_test` are new records. A
  `probe` action runs the probe check where the release runs and, with `every`, keeps probing
  production. Four templates: when a release reaches test, run its checks and notify; when promoted to
  production, enable the probe check and notify; when a concept is validated, notify the product owner;
  when the gate fails twice, open a change proposal.
- **Walkthroughs in Ask Rihma** (FR-WLK1): Rihma walks a person through **Plug in an existing project**
  (the folder or git address checked and scanned in the chat, with the counts, the AI-tool setup found,
  the languages and what was skipped as secret-looking; confidential, with a hosted role named and Set
  up a model as a detour; the intent and the posture; then Adopt, with the chat waiting on the job's
  progress and showing the baseline, the kind of work and What's next), **Start from a new idea**
  (handed to Shape it in chat, or a quick start), **Start from documents**, **Set up a model** (with
  Test) and a five-stop **Get started** tour. Without a model by rule (replies read as paths, yes or no
  in English and Finnish, or the options offered as buttons); with one, a free-text reply is read into
  an option and the chat says so. Each change waits on a Confirm signed with the person's name and is
  carried out by the cockpit's own route. Kept per person under `_walkthroughs/`, resumable, one at a
  time, cancel any time; the factory's ledger records `walkthrough_started`, `walkthrough_step` and
  `walkthrough_done` with ids and step names only. Started from Home's header, the chat's header, a
  first-run card on Home, or plain words ("I have an existing project", "uusi idea"); `rihmasto
  walkthrough <name>` in a terminal; the API under `/api/walkthroughs` ([guide](docs/guides/walkthroughs.md)).
  An adoption now prints its steps as it goes (`adopt: ...` on stderr).
- **The console and Open a terminal here** (FR-CON1): each project's Console tab, and `rihmasto console
  <pid> -- <command>`, run a command in the project's workspace (an attached repository's folder, your own
  workspace, or the console's working copy, which cannot push) with the output streaming line by line, a
  time limit and Stop that end every process it started; the commands it knows are offered as buttons
  (stated ones, the test command found by rule, `package.json` scripts, Makefile targets, CI steps). The
  Gnomon box runs `gnomon task` in the workspace under its own surface. Every run is a job and
  `console_ran` in the ledger (who, persona, command line, exit, duration; never an environment value or
  the output), for developers and IT unless IT changes it, through IT's isolation runner when access is
  enforced. **Open a terminal here** and `rihmasto shell <pid>` open the operating system's terminal in
  the workspace with the routing environment, refused through a public origin
  ([guide](docs/guides/console-and-checks.md), with where the line is between your IDE, the console and a
  real terminal).
- **Checks and Health** (FR-CHK1): checks a person enables per project or across projects (the test
  suite, CI/CD status through the GitHub API or `gh`, a dependency audit with pip-audit, npm audit, cargo
  audit or osv-scanner, the secret scan, a licence check against a copyleft policy list, a CycloneDX SBOM,
  an HTTP probe with TLS expiry, the repo gate, the security gate, a custom command), each giving passed,
  failed or not measured with evidence, never not measured shown as passed; run on demand, on a schedule
  with the rights of the person who enabled it, or from an automation (`run_check`,
  `kernel/checks/automation_hook.py`); a failure logs a signal or opens a change once per change of
  verdict. The Health tab and page show each check's last result, trend and last run; What's next and
  Home say what fails. `rihmasto checks list|enable|disable|run|history|tick`.
- **Alignment with your repository's own structure** (FR-ALN1): an adopted or attached project reads the
  development structure its team keeps in the repository, by rule and running nothing: specs and user
  stories (spec-kit, Kiro, BMAD, agent-os, PRDs, RFCs), acceptance criteria (given / when / then, EARS,
  Gherkin), ADRs, API contracts (OpenAPI, AsyncAPI, GraphQL, protobuf, JSON Schema), test suites and their
  test names, task lists, CI/CD jobs, quality tools and AI tool files (`rihmasto structure <folder>`). It
  proposes requirements (keeping the repository's ids as their source), criteria, a trace from the existing
  tests with its basis and confidence, tasks, decisions, API contract references and the gaps (requirements
  with no test, tests with no requirement, untestable criteria, specs older than the code, CI that runs no
  test). A person accepts, edits or rejects each, or a group at once: accepted requirements and criteria go
  into the project's contract, customer-endorsed and noted as imported from the repository
  (`alignment_accepted`, `alignment_rejected` in the ledger). Suggested changes for the repository (criterion
  ids in test names as a patch, task list entries, a CI job that runs the tests) are copied or downloaded,
  never written there; a re-scan shows the drift; the accepted contract and the open gaps go to the IDE.
  `rihmasto align <pid>`, the cockpit's Alignment tab ([guide](docs/guides/alignment.md)).
- **Insights** (FR-INS1): health, compliance, governance, security, context drift, QA and token, skill
  and memory usage of the projects and their agentic work, per project and factory-wide, over 24 hours,
  7 days, 30 days or all records. Every figure is counted from the records (the ledgers, the canons and
  Gnomon's own audit trails in the lanes) and none is estimated; a figure with no record says "not
  measured", why and how to measure it, never zero. Tokens and cost per project, task, role, model,
  endpoint, runner and local or hosted; tool calls by tool; skills used and compactions; gate pass rate,
  rounds per task, fail-first and verifier disagreements; decisions by person, delegation or automation,
  time to decide and verified ledgers; findings, secrets and the red team; spec age, untested
  requirements, contradictions and context trims. Each tile and chart has a one-line insight computed by
  rule. The cockpit's **Insights** page (sidebar) and each project's Insights tab, with a table view of
  every chart; any tile can be pinned to Home as an *Insight* widget. `rihmasto insights` and
  `rihmasto insights export --format json|csv|otlp-json` (OpenTelemetry GenAI conventions for model
  runs), which writes a file or prints and sends nothing anywhere (D-0017)
  ([guide](docs/guides/insights.md)). The sidebar's former "Insight" page is now named Floor.
- **Review what agents shipped: since you last looked** (FR-REV1): one place to review what agents and
  automations did while you were away, across your projects or one project, from the records alone:
  waiting on you (cards your persona may decide, with their age), went wrong (gate failures, escalations,
  failed releases, jobs and checks, refusals, automations paused by their breaker), decided for you
  (decisions a delegation or an autopilot made in your name, and the factory's assumptions with due
  dates), shipped (merged tasks with the gate's verdict, rounds and diff stats; releases to test and
  production; outputs), from your IDE (commits gated on attached repositories) and the period's cost by
  project and role. Every item links to its record and says who or what did it. Approve, decline,
  overturn, stop a delegation or report a change in place through the existing signed routes; mark a
  change reviewed (`review_marked`) and the whole review done (`review_done`, your next review starts
  there). The cockpit's **Review** page (first in the sidebar, Home's first card, a tab per project) is
  keyboard first and works on a phone; a **morning digest** goes to your Teams, Slack or mail receiver at
  the time you set, held back when nothing happened; `rihmasto review`, `review mark`, `review done` and
  `review digest` ([guide](docs/guides/review.md)).

- **A Google Cloud road and a Google Drive connector** (FR-GCP1, FR-GDR1): IT configures a `gcp-cloudrun`
  paved road (projects per environment, a region, an Artifact Registry repository, the identity Rihmasto
  deploys as and the one the product runs as, VPC egress, Secret Manager secrets by name), checked whole
  before it is written, in Settings > Paved roads or with `rihmasto road configure`. A product runs there as
  a Cloud Run service or as a Cloud Run job that Cloud Scheduler runs on a cron schedule with retries; the
  road renders and validates the exact YAML, scheduler job and gcloud commands (`rihmasto road render`),
  builds with Cloud Build, runs a job once in the test project as its smoke check, stops at IT's deploy gate,
  then promotes a service's candidate revision by traffic or gives a job its image and schedule, and rolls
  back to the previous revision or image (`rihmasto road rollback`, IT or operations). A job's last
  executions feed its probe, and a failed one opens an incident card. gcloud runs only when it is on PATH
  and signed in and the road is configured; otherwise the road card says exactly what is missing. A
  capability declares a Drive folder as a `gdrive` integration and imports the paved road's client
  (`app/gdrive.py`): the files that arrived since its cursor across every page, downloads, uploads, its
  scopes stated and its credentials by name (a token or key file for a local run, the runtime service
  account on Google Cloud), never logging a token or content; the gate runs its tests against a Drive v3
  stand-in. A project's Releases view shows where each environment deploys and lets IT choose the road and
  schedule; Settings lists the integration kinds with the Drive connector. Tested end to end against a fake
  gcloud on PATH and a Drive stand-in on loopback; **not yet run against a real Google Cloud project**
  ([guide](docs/guides/gcp.md): a scheduled agent that reads recordings from Drive and writes transcripts
  back, and where the audio goes).
- **Goal help, the agent bridge and the agent channel** (FR-CPL1, FR-BRG1, FR-CHN1): ask Rihma a goal
  in a project in your own words, in English or Finnish ("hook this to Google Drive", "run it every night
  in our cloud", "deploy to test", "add sign-in", "monitor it", "give this to my coding agent") and get a
  plan from the project's records and what this Rihmasto can do, read from its code (roads, connectors,
  integration kinds, outputs, and checks, automations, runners and walkthroughs when present), with gaps
  said plainly and each step one click: a drafted change you edit and file, the right settings, a
  walkthrough, a command, or a hand-off; a model's plan is checked step by step, and a confidential
  project never asks a hosted model. **Hand off to an agent** gives a coding agent its brief (the goal or a
  change, criteria, open questions, the plan, findings, failed gates and checks, conventions, tests, how
  to report back) and the way Claude Code, Codex, OpenCode or Cursor takes it. New MCP tools read what
  Rihmasto holds (`rihma_next`, `rihma_plan`, `rihma_questions`, `rihma_handoff`, `rihma_feedback`,
  `rihma_insights`, `rihma_alignment`, `rihma_health`, `rihma_channel_read`) and write back, signed as the
  agent for its operator and never deciding (`rihma_progress`, `rihma_propose_answer`,
  `rihma_request_gate`, `rihma_channel_post`, `rihma_ask_rihma`). Each project has an **agent channel**
  where people, Rihma's agents and coding agents talk: Rihma answers from the records by rule, else
  through Gnomon with a trace, within per-thread limits; a person confirms or rejects an agent's proposed
  answer, pauses the channel, and watches it live, as a tab or beside any view; **Agent activity** lists
  every live channel. The overview's **Agents working on this** strip shows what agents did. Commands
  `rihmasto goal`, `rihmasto handoff` and `rihmasto channel` ([guide](docs/guides/agentic-help.md)).

- **Change anything, go back a step, never get stuck** (FR-CHG1): a project's kind of work, mode,
  maturity and title change after it was made, with a preview of what the change means for the
  questions, spec and plan already done (`project_changed` in the ledger, before and after); a project
  goes back to its material, questions, spec or plan so that step runs again, with what it sets aside
  kept under `superseded/` and open questions withdrawn with the reason (never past a release); material
  is added later, and re-intake asks only about what is new; What's next on the overview, and
  `rihmasto next`, say what a project waits for, who can act, and the actions that move it on. Commands
  `rihmasto settings`, `rewind`, `material add` and `next`; the cockpit's Project settings dialog
  ([guide](docs/guides/change-anything.md)). An intake run again never asks a settled question again.
- **Shape it in chat** (D-0022, FR-SHP1): open a conversation with Rihma (the analyst role) with
  nothing, a sentence, a file (text, Markdown or Word) or a folder, and work out the need: Rihma asks
  one or two questions at a time and keeps a draft brief beside the chat that you can edit (a field you
  edited stays yours), and says when it is good enough. **Create the project from this** asks for the
  work profile, mode and maturity with Rihma's suggestion; the draft becomes the project's request, so
  intake never asks again what it says. Conversations are kept under `_shape/`, signed in the factory's
  ledger, and resume later. With no model set up, the chat says so and links to Models setup. In the
  cockpit from Home and New project, and as `rihmasto shape` (interactive, or
  `start|say|attach|edit|show|create`) ([guide](docs/guides/shape-in-chat.md)).
- **Models setup** (FR-MDL1): Settings > Models and `rihmasto models list|presets|test|set|remove`
  show each role's model, endpoint host, local or hosted, key state and readiness, and set a role to
  any OpenAI-compatible endpoint (presets for llama.cpp, Ollama, vLLM, OpenCode Go and hosted
  providers) in this machine's `kernel/routing.local.json`. A key is given as an environment
  variable's name or stored outside the repository, handed to Gnomon in its variable, and never shown,
  logged or put in the ledger. **Test** sends a tiny prompt and says the latency or the error. Home
  shows a **Set up a model** card while no model answers ([guide](docs/guides/models-setup.md)).
- **Releases** (FR-REL1): pushing a version tag such as `v1.0.0` runs the suite and the contract again,
  then builds the source archives, a CycloneDX SBOM and `SHA256SUMS`, signs a build provenance
  attestation and publishes a GitHub Release whose notes are the version's changelog section. A tag
  that is not `pyproject.toml`'s version, or a version with no changelog section, publishes nothing.
  "Run workflow" rehearses without publishing ([docs/maintainers.md](docs/maintainers.md)). CI uses
  `actions/checkout` and `actions/setup-python` v7.
- **Any folder as material** (FR-MAT1): intake scans whatever a folder holds instead of expecting
  certain file names. Word, PowerPoint, Excel, OpenDocument, HTML, CSV, JSON, YAML, TOML, PDF (partly
  read), logs (first and last lines) and code (an inventory, never its text) are read by rule; every file
  is read, summarised, listed or skipped with why, secret-looking files are never read, and a budget
  reads the most telling first and says what it cut. `rihmasto scan <folder>` and the cockpit's **Scan
  the folder** step show the map before anything is sent; `new` with a folder needs `--yes`. A
  **confidential** project keeps every model call on loopback or private endpoints and refuses a hosted
  one, naming the role. **An existing project** may be any folder: one that is not a git repository is
  snapshotted into a baseline repository (the folder is never changed), and one with no code is offered
  as material for a new project ([inputs](docs/guides/inputs.md), [brownfield](docs/brownfield.md)).

- **Autopilot, delegation and staying on track** (D-0017): a person delegates named card kinds on a
  project, for at most seven days, to the factory's deterministic rules, and the pipeline decides those
  cards in their name with "by delegation" on record; an autopilot run lets Rihmasto run on its own,
  bound to a sandbox (local preview or roads marked sandbox, sandbox relay receivers, no connector
  writes), until a person stops it; Track says whether a project stays on track against its approved
  plan, with every figure's basis, human checkpoints that can hold the run, and a daily digest through
  the relay. Commands `rihmasto autopilot`, `delegation`, `track` and `tracking`; the cockpit's Track
  view, pill and Home widget; the MCP reads `rihma_track` and `rihma_autopilot`
  ([guide](docs/guides/autopilot-and-tracking.md)). A pass under way when a person stops the autopilot
  stays in the sandbox (it delivers nothing and ends at its next safe point), the daily digest leaves a
  held project out for receivers outside the sandbox, and a project header shows one on-track answer.
- **Outputs per audience** ([docs/guides/outputs.md](docs/guides/outputs.md)): a person chooses what
  a project delivers, at intake or later, and the kernel builds each output from the records and the
  release, the same records giving the same bytes: a web app with the paved road's sign-in, a
  container with compose, an OpenAPI 3.1 description, a plain delivery report, the evidence pack and
  the source as a git bundle. `rihmasto output`, and the cockpit's **Outputs** view. The MCP server
  output is planned, through a hook to the small-capability faces. Outputs chosen with the request
  are told to intake and never asked again; the source's README runs as written outside any
  repository; the sign-in's checks catch session fixation; a sign-in added later runs unprivileged;
  and a factory check the sign-in turns away is recorded as not measured, never failed or passed.
- **Use only what you need.** Rihmasto is a catalogue of modules with presets (spec only, gate my code,
  assess only, security only, evidence only, capability only, the full factory), chosen per factory
  and per project by a named person and recorded in the ledger: `rihmasto modules show|set|presets`,
  Settings, Modules in the cockpit, and a first-run choice on a new factory home. A module that is off
  is refused where it acts, on the command line, in the cockpit, in the MCP server's write tools, in
  a website's chat and at the webhook server, is hidden where it shows and is not proposed by the
  assistant; a safety switch (revoking a chat, removing a webhook source, ending a subscription,
  disabling a connector) stays open whatever is on. An attached repository's tests run only through IT's isolation runner while
  access is enforced. A repository of your own is attached with
  `rihmasto repo attach` and judged by the gate (`repo gate`), scanned (`repo scan`) and its releases
  recorded for evidence (`repo releases`); `rihmasto contract export` ends spec only in files
  ([docs/guides/use-only-what-you-need.md](docs/guides/use-only-what-you-need.md)).

- **Small capabilities** ([docs/guides/small-capabilities.md](docs/guides/small-capabilities.md)): the
  `automation` profile and its capability template, a runtime declaration (`app/runtime.json`) judged
  at the gate and carried in the pack with secrets by name, one image whose faces (MCP over stdio and
  Streamable HTTP, an OpenAI-compatible chat also routed by the gateway, a website embed, HTTP) answer
  only after the pack guard has checked the pack, verified webhook and relay triggers, a schedule,
  results out as signed events, `rihmasto capability check` and `serve`, and the faces in
  `compose.yaml`. A face the declaration does not name stays shut on every transport, MCP's stdio
  included, and the openai face reports its token usage as not measured (the gateway's audit too),
  never as zeros.
- **Postures and priority weights** ([docs/guides/postures.md](docs/guides/postures.md)): prototype,
  balanced, production or regulated, tuned by ux, security, compliance, speed and cost, previewed
  before anyone chooses, recorded with who chose it, and changed during the run with what it changes
  now and later (`rihmasto posture`, New project's **How it runs**, where *No posture* is chosen
  until a person picks one, for a need and for an adopted project, and the **Posture** chip in the
  header and in Project settings, whose maturity and mode changes keep to the posture).
- **Brownfield assessment** ([docs/brownfield.md](docs/brownfield.md#assessing-an-adopted-system)):
  `rihmasto assess` and the cockpit's **Assessment** view judge an adopted system from every
  perspective by rule, versioned, with the panel's review apart, and file chosen findings as changes.
- **Access with the identity provider's signed token** ([docs/guides/access.md](docs/guides/access.md)):
  the cockpit verifies the provider's token (RS256 or ES256) and holds no shared secret; with access
  enforced, untrusted code (a suite, an adopted suite, a product, a Gnomon cell) runs only through
  IT's isolation runner, and the cockpit refuses to start a job that would need one it lacks.
- **Data integrations** ([docs/guides/data-integrations.md](docs/guides/data-integrations.md)): a
  product declares the databases, warehouses, cloud storage and business APIs it reaches, IT approves
  each binding, delivery wires it in by name, and the gate tests it on stand-ins.
- **The acceptance matrix** ([docs/acceptance.md](docs/acceptance.md)): every need, mode, maturity and
  access column with its offline cells in `tests/acceptance`, and the live acid-test plan.
- **Pull requests only.** `main` changes only through pull requests that pass the four CI jobs and
  the new DCO sign-off check, with a code owner's review, squash-merged
  ([CONTRIBUTING.md](CONTRIBUTING.md#how-changes-reach-main)).
- **The DCO sign-off check:** [tools/dco_check.py](tools/dco_check.py), run on every pull request by
  [.github/workflows/dco.yml](.github/workflows/dco.yml). It lists each commit without its author's
  sign-off and says how to fix it from the commit the branch starts from. The owner's and
  Dependabot's exemptions hold only in pull requests their own accounts opened, and a commit whose
  text holds a control character is still checked.
- **CODEOWNERS** and **Dependabot** for the GitHub Actions the workflows use (Rihmasto has no package
  dependencies).
- **The two-way sync:** [tools/release_sync.py](tools/release_sync.py) sends each snapshot of the
  maintainers' development repository here as a pull request, and brings merged contributions back
  with their authors and merged messages. A contribution comes in as the three-way merge of its
  change, so a change that is there already is never applied twice. The import refuses a path the
  release leaves out (in any case), a path that differs only in case, a merge commit, and a change
  to the exclude list, the release tools or a `.gitignore` that a maintainer has not read, or that
  would let a private or ignored file out. A copied export trailer never skips an import, and an
  export never reverts one. [docs/maintainers.md](docs/maintainers.md) gives the procedure and the
  repository's settings.
- This changelog.

### Changed

- **The public repository explains itself** (FR-PUB1; the owner, 2026-11-25: "README has to have a clear
  breakdown: what is it, capabilities, how to get started, the picture of architecture ..."): the README is
  rewritten around what Rihmasto is and is not, its capabilities, getting started, an architecture picture
  drawn as SVG for light and dark ([docs/assets/architecture.svg](docs/assets/architecture.svg)) with a
  Mermaid twin and the code behind each layer ([docs/architecture.md](docs/architecture.md)), the tech stack,
  the data and knowledge layers, the agentic capabilities, Gnomon and the kernel, the use scenarios and an
  honest status. New guides: [configure with your agents](docs/guides/configure-your-agents.md) (Claude Code,
  Cursor, Codex and OpenCode through MCP, the conventions file and hooks) and one guide per scenario with what
  happens under the hood ([docs/scenarios/](docs/scenarios/README.md): a blank page, an existing project and
  how much structure to enforce, improving and maintaining, fixing a project that lacks governance, workflows
  and automations). Getting started says how to verify Gnomon's checksums and build provenance before
  installing it; CONTRIBUTING maps the repository and says how versions and the changelog are kept; this
  changelog has a section per version.
- **Prompts compressed** (FR-CTX1): Ask Rihma's prompt from 43,008 to 18,652 characters (its catalogue names
  controls by id and label, the entries that match the question in full); MCP answers and resources are JSON
  without indentation and the hand-off tool says its brief once (all read answers 25,798 to 15,569 characters);
  the spec, holdout author, verifier and goal prompts put the instructions every call shares first, so a prompt
  cache reuses 62 to 92% of each call; goal help fits its rule-based steps by whole steps instead of slicing.
- Questions go to GitHub Discussions; security reports go to private vulnerability reporting, at
  the repository's security advisories ([SECURITY.md](SECURITY.md)).
- The release export's exclude list matches paths in any case, so a left-out folder spelled
  otherwise on a disk that ignores case stays out too.

### Fixed

Found by walking the owner's journeys in a real cockpit with a local model:

- New project no longer assumes a web app: **Let Rihma choose** is the default, and the intake proposes
  the kind of work by rule from the need or the folder.
- A project made from a folder, or adopted, opens its Project settings again (they read "unreadable"), and
  material added to it is kept beside the folder's map instead of failing.
- Material read with re-intake no longer goes on to build on the spec written before it; nothing is built
  past an open blocking question (FR-CHG1-AC-10).
- What's next drops a run's result from before a person went back a step, changed a setting or added
  material; says when the autonomy cap stops the build, on the command line too; opens Models setup for
  any persona when a model did not answer; names the command for every action; and offers an improved
  adopted project's next steps.
- The Jobs page opens the project an adoption made; the first-run name shows at once in the person menu;
  Ask Rihma no longer flags a cockpit view or control it cites as "not found"; a confidential refusal and
  Models setup say how to drop a hosted fallback; `rihmasto settings` and `rewind` previews need no signer.

Found by an independent check of the release before its tag (FR-PUB2; the owner, 2026-11-25: "make sure that
when you know how it happens I can also do it on a UIX level or by agent request on chat"):

- **Which version is this?** `rihmasto --version` prints it, `rihmasto doctor` reports it, **Settings > About
  and help** shows it with a check of the machine and the guides, Ask Rihma says it, and the MCP server tells
  an IDE agent `pyproject.toml`'s version instead of claiming `1.0.0` (`kernel/version.py`, `kernel/about.py`).
- **Ask Rihma answers questions about Rihmasto itself** by rule, model or not, with Take me there: which
  version this is, how to verify what you install, how to check this machine, how to fix a project that has no
  governance, how much structure to take on (the five levels), how to contribute and where the documentation
  is. They used to land on the Cell, Runners or Outputs view, or on "could not match"
  (`kernel/assistant_help.py`).
- **The repository's settings can be checked:** [tools/repo_settings.py](tools/repo_settings.py) reads them
  with `gh api` (GET only) and lists each one that differs from [docs/maintainers.md](docs/maintainers.md),
  with the owner's command that sets it. The page now names Dependabot alerts and security updates.
- Unreleased has its Added, Changed and Fixed headings again, so a change merged after this version's
  section was cut is not filed under it.

## [1.0.0.dev0] - 2026-11-23

The first public release: a development snapshot. Commands, file formats and the cockpit's API may
still change before 1.0.0. It covers the first public snapshot and what was published the same day:
the fixes below and Rihmasto's own red team.

### Added

- **The chain from a need to a running service:** an intake panel whose perspectives ask the
  questions that change what gets built; specs with given / when / then criteria and their
  provenance; a contract compiled with no model and pinned by its hash; Gnomon builder cells; a gate
  that runs the tests itself, checks that they fail first, keeps holdout scenarios in custody and
  asks an independent verifier; delivery on paved roads; and a change loop.
- **The cockpit:** one Inbox for the decisions that are people's, lenses per persona, and Rihma
  agents ("Ask Rihma"), behind a one-use sign-in on 127.0.0.1.
- **The capability layer:** capability packs, evidence packs with a chain check, and the autonomy
  ladder with its cap.
- **Signals and concepts, website chats (embeds), the security gate** for SARIF findings with
  accepted risks that expire, and **the MCP server** for a developer's own coding agent (reads and
  proposals, never decisions).
- **Seven work profiles:** `web_service` and `integration` ready, five in preview.
- **`rihmasto demo`**, a demo factory with no keys, no network and no Gnomon, and a 15-minute tour
  by role ([docs/demo.md](docs/demo.md)): a website feedback chat, a stakeholder comment, a
  security scan with an accepted risk, an exported evidence pack, an autonomy cap and an adopted
  existing service.
- **Rihmasto's own red team** (`python -m kernel.redteam`, [docs/guides/security.md](docs/guides/security.md)):
  static checks of Python, JavaScript and HTML, Dockerfiles, GitHub Actions and secrets, each rule
  with a CWE and an OWASP Top 10 2025 id, a seeded example it must catch and a clean twin it must
  stay silent on, and SARIF into the security gate; dynamic probes only of a service the factory
  deployed itself, on loopback, under a written scope an IT or compliance person grants for at most
  31 days; and agentic checks of Rihma agents and website chats against injection and leaks, scored
  by canaries. A layer that could not run is not measured, never passed. The bypasses independent
  attacks found are seeded cases it now catches, or limits the guide documents.
- **The Rihmasto logo:** the README banner, the cockpit's corner mark and its tab icon.
- **The project's rules:** the contributing guide, the code of conduct (Contributor Covenant 2.1),
  governance, the security policy, issue and pull request templates, and CI on Ubuntu and Windows
  with Python 3.11 and 3.12. Apache License 2.0.

### Fixed

- The tests hold on Python 3.11 and 3.12: deep JSON is refused at parsing, and a run with no test
  exits 0.
- A decision made before a workspace merged a task never undoes the merge.
- A capability pack keeps the criteria its release had; a malformed ledger line no longer stops an
  evidence export.
- A developer's label on a change, on an adopted solution too, waits for the business decision it
  needs; withdrawn holdouts never run.
- Cockpit Home: Customize keeps one lens and the keyboard focus, the pipeline reads at every size,
  nothing unmeasured shows as zero, and a read error shows as an error. The square, the catalogue,
  the Inbox and the settings have the fixes from a UI audit, each checked in a real browser.
- The routing overlay, the home variables, the install docs and the release export's checks; the
  release scan reads a private key as a header with key material after it.
- The browser driver waits through a page that is still navigating, so a slow machine is not a
  failure.
- The Gnomon surface's comments and the contract's prose say Rihmasto, not the project's working
  name.
