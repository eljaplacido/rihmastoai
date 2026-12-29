# Rihma over MCP

The MCP server is the headless form of the cockpit (FR-N3). A developer reaches the factory from
their own coding agent (Claude Code, Cursor, Codex or any other MCP client) without opening the
cockpit. It wraps the same kernel read models as `cockpit/server.py`, and it carries proposals,
never decisions: people decide in the cockpit.

It is standard-library Python 3.11+ (`mcp/server.py`), and it speaks MCP over **stdio**: JSON-RPC
2.0, one JSON message per line. The client starts it as a child process.

## Start it

From the repository root:

```
python -m mcp.server --home <factory home> --person "<your name>" --persona developer
```

- `--home` is the factory home (default: the first set of `$RIHMASTO_HOME`, `$RIHMA_HOME`, `$GNOMONFACTORY_HOME`,
  else `var/`).
  It must exist.
- `--person` and `--persona` are fixed for the life of the server. They sign every write and
  decide what the reads show: the cards this persona may decide, and what waits on it. The server
  refuses to start (exit code 2, a line on stderr, nothing on stdout) when the name is not a person
  (`kernel.people.is_person`: "assistant", "claude", "model" and the like are refused) or the
  persona is not one of `business_owner`, `product_owner`, `concept_evaluator`, `end_user`, `it`,
  `developer`, `operations`, `stakeholder`, `compliance`, `ai_architect`.
- `--lanes` is where the product lanes are, for the live cell (default: `$GF_LANES`, then
  `~/gf-lanes`).
- With access enforced ([guides/access.md](guides/access.md)), the server signs as the operating
  system user that starts it, `local:<os user>`, which the access file must name. `--person` must be
  that user's name in the file and `--persona` must be granted to them; otherwise the server refuses
  to start. Each proposal needs the persona granted on its project, and its records name the
  identity beside the person.

The file can also be run directly, from any working directory: `python <path to rihma>/mcp/server.py
...`. That is the form the client examples below use, because they do not depend on the client's
working directory. The package is named `mcp`; inside this repository it shadows the MCP Python SDK
of the same name, which Rihma does not use.

The server reads the factory home directly, so it runs on the machine that holds the home. To use a
home on another machine, run the server there through SSH (the client's command is `ssh` and the
server's command line is its argument); stdio carries over the connection unchanged.

## Connect a client

For an adopted or attached project, `rihmasto ide <pid> --name "<your name>"` (or the project
Overview's **Work on it from your IDE** card) prints these blocks filled in for this machine, with how
your change comes back ([your IDE and Rihmasto](guides/ide-and-rihmasto.md)).

### Claude Code

A project-scoped `.mcp.json` in your repository:

```json
{
  "mcpServers": {
    "rihma": {
      "type": "stdio",
      "command": "python",
      "args": [
        "<path to rihma>/mcp/server.py",
        "--home", "<factory home>",
        "--person", "<your name>",
        "--persona", "developer"
      ]
    }
  }
}
```

Or add it from the command line:

```
claude mcp add rihma -- python <path to rihma>/mcp/server.py --home <factory home> --person "<your name>" --persona developer
```

### Any stdio client

Most clients (Cursor's `mcp.json` among them) take the same shape: a command, its arguments and an
optional environment.

```json
{
  "mcpServers": {
    "rihma": {
      "command": "python",
      "args": ["<path to rihma>/mcp/server.py", "--home", "<factory home>",
               "--person", "<your name>", "--persona", "<persona>"],
      "env": {"GF_LANES": "<lanes root, optional>"}
    }
  }
}
```

Codex reads the same three things from `config.toml`:

```toml
[mcp_servers.rihma]
command = "python"
args = ["<path to rihma>/mcp/server.py", "--home", "<factory home>", "--person", "<your name>", "--persona", "<persona>"]
```

<!-- >>> agent-connect-hooks -->
**What Connect writes per tool** (the Swarm's *Set it up*, `POST /api/projects/<pid>/ide/connect`, FR-SWM2-AC-14):
Claude Code gets its hooks in the folder's `.claude/settings.local.json` and the server in its local setting; Cursor
gets the server in `~/.cursor/mcp.json` and, live, its hooks in the folder's `.cursor/hooks.json` (kept out of git by
`.git/info/exclude`); Codex gets the `[mcp_servers.rihma]` table above appended to `~/.codex/config.toml`; OpenCode
gets `mcp.rihma = {"type": "local", "command": [...], "enabled": true}` in `~/.config/opencode/opencode.json`; the
Antigravity CLI gets `mcpServers.rihma` in `~/.gemini/antigravity/mcp_config.json` and
`~/.gemini/config/mcp_config.json`. These are your own user-level
files, platform-wide (the same server for every project); everything else in them stays, a file that cannot be read
is never overwritten, and the repository's committed files are never written.
<!-- <<< agent-connect-hooks -->

## Tools

Every tool answers with JSON as text (`content: [{type: "text", text}]`) and the same object as
`structuredContent`. Read tools are marked `readOnlyHint`.

| Tool | Arguments | What it does |
|---|---|---|
| `rihma_projects` | none | Every project: id, title, work profile, maturity, stage, `now` (state and one line) and `health` (on track, at risk or off track, with reasons and the forecast). |
| `rihma_project` | `pid` | One project: now, health, evidence counts per state, open questions, the open cards this persona may decide (ids and titles only), the live cell, its posture (what it does and what holds the project now: [guides/postures.md](guides/postures.md)), and the persona's lens. |
| `rihma_waiting` | none | What waits on this persona across projects (`kernel.dashboard.queue`, kept to the card kinds `CARD_DECIDERS` lets it decide), oldest first, with age in hours. |
| `rihma_floor` | none | The gate's judgement (first-round pass rate, merged, escalated, rounds), the harness outcomes of each Gnomon run with the harness note, runs by phase, and spend. |
| `rihma_timeline` | `pid` | Each task's rounds: start, end, model and gate verdict, and when it merged or escalated. |
| `rihma_evidence` | `pid` | Each criterion with its evidence state (verified, claimed, held out, failing, not measured), what the state rests on, and the criterion's text. |
| `rihma_assessment` | `pid`, `version` (optional) | An adopted system's assessment ([brownfield.md](brownfield.md#assessing-an-adopted-system)), the latest or the version named (`AS-2`): its findings by perspective with evidence, severity and suggested change, the panel's model-proposed findings kept apart, what was not measured and why, and what changed since the version before. It files nothing. |
| `rihma_square` | none | The delivery square: signals waiting, concepts to validate, projects per stage band, end-user feedback waiting for triage, what runs in production. |
| `rihma_track` | `pid` (optional) | How a project is doing against its approved plan: on track, at risk, off track or not measured, with each reason and every figure's basis, and the checkpoints due; without `pid`, every project's line ([autopilot and tracking](guides/autopilot-and-tracking.md)). |
| `rihma_autopilot` | `pid` | The project's autopilot run, the sandbox it is bound to, its delegations, the cards they decided and the ones they left to a person. Starting or stopping one is a person's act, in the cockpit or the command line. |
| `rihma_ask` | `question`, `pid` (optional) | "Where is…" and "how is it going" answers from the cockpit's own map (`kernel.assistant.ask` with no model). It proposes nothing; the answer notes that decisions are made in the cockpit. |
| `rihma_report_change` | `pid`, `text` | Opens a change card (`kernel.change.submit`), classified by rule as the cockpit does. A change that needs a business decision waits on a product or business owner. |
| `rihma_comment` | `pid`, `target_kind`, `target_id`, `text` | A comment on a requirement, criterion, task, release, card or the project (`Canon.comment`). It decides nothing; an owner may promote it into a change. |
| `rihma_signal` | `text`, `source` | A business need into the delivery square (`kernel.signals.receive`, channel `manual`). A person triages it into a change or a concept. |
| `rihma_act` | `op`, `pid` (optional), `args` (a JSON object, optional) | Carries out one Ask Rihma operation, the one `rihma_ask` or the cockpit's Ask Rihma proposes (`propose[].args.op` and its arguments), through the cockpit's own route ([mcp/act_tools.py](../mcp/act_tools.py)). Only the operations on its allow-list, `MCP_OPS` in [kernel/parity_more.py](../kernel/parity_more.py): reading, running a check, a scan or an assessment, building, and filing a change, a signal or feedback for people to decide. Never an operation that decides, answers, approves, settles an agent's proposed answer, delegates, sets the autonomy or the enforcement, changes a person's role or access, pauses, stops, archives or removes: people do those in the cockpit, so an agent can never confirm its own proposed answer. It is then checked as the cockpit's Confirm is: its project there and not archived, its module on, this server's persona allowed by the operation and, with access enforced, granted on the project. The call is filled from the operation's table, never from the client's words. |

Each write is signed with the server's person and persona, and also noted in the ledger as
`mcp_write` (`action`, `target`, `person`, `persona`): in the project's ledger, or the factory's
own for a signal or a Rihmasto-wide operation. An operation done by `rihma_act` is noted as
`act:<op>` with its route's path, beside the route's own signed record. A signal keeps the persona in its record and its `signal_received` event, and
triage routes it by that persona: IT's need becomes an infrastructure change, not a stakeholder's
change request.

A write answers with the ids it made and with what the client sent, as it sent it: the change
card's title (the first line of `text`), the comment's target and the signal's source.

### The agent bridge and the agent channel

The agent bridge (FR-BRG1, FR-CHN1, `mcp/bridge_tools.py`) adds the tools a coding agent works on a
project with. [guides/agentic-help.md](guides/agentic-help.md) is the guide.

| Tool | Arguments | What it does |
|---|---|---|
| `rihma_next` | `pid` | What the project waits for, who can act, and the actions, each with its cockpit control and command line (`kernel.next_step`). |
| `rihma_plan` | `pid` | The spec in short, the contract's requirements with each criterion's given, when and then, and the tasks with their state. |
| `rihma_questions` | `pid` | The open questions and assumptions. |
| `rihma_handoff` | `pid`, `change` (optional), `to` (optional) | The hand-off brief (`kernel.agent_bridge`) as JSON and Markdown, and how the agent named in `to` takes it. |
| `rihma_feedback` | `pid`, `since` (optional) | Review feedback, failed gates and checks, change cards, settled proposals and people's messages in the channel since a time. |
| `rihma_insights` | `pid`, optional `persona` | Key figures per dimension, and the persona's lens (the bridge's own persona when none is named): each question with its answer, state, impact and next action. |
| `rihma_alignment`, `rihma_health` | `pid` | Alignment gaps and checks, when this installation has them; otherwise `available: false` and why. |
| `rihma_channel_read` | `pid`, `since`, `thread` (optional) | The project's agent channel, oldest first, plus open `asked_agents` waiting for an answer; posts a person's pause holds are not shown. |
| `rihma_progress` | `pid`, `text`, `files`, `criteria`, `commit`, `agent`, `harness`, `thread` | Posts the agent's progress to the timeline and the channel. |
| `rihma_propose_answer` | `pid`, `question`, `text`, `agent` | Suggests an answer to an open question: a proposal a person confirms or rejects in the cockpit, never an answer by itself. |
| `rihma_request_gate` | `pid`, `head` or `check`, `agent` | Asks the gate to check a commit of an attached repository (or an enabled check to run); the result posts itself into the channel. |
| `rihma_channel_post` | `pid`, `text`, `kind`, `criteria`, `commit`, `agent`, `thread`, `reply_to` | A message in the channel; `reply_to` names the channel message it answers (`M-…`), and when that message asked an agent, the ask is marked settled; a question naming `@analyst` or `@verifier` is answered by a Rihma agent. |
| `rihma_ask_rihma` | `pid`, `question`, `commit`, `agent`, `thread` | Asks a Rihma agent: answered from the records by rule with its sources, or through a model when `RIHMA_AGENT_MODEL=gnomon` (a confidential project only on a local or private one), within per-thread limits. |

Each of these writes is signed as the agent (`agent`, default `agent`) for the server's person, its
operator, recorded as `mcp_write` and in the channel (`channel_posted`), and decides nothing.

### Asking before a risky action, feedback on Rihmasto, the external board, and where a project lives

| Tool | Arguments | What it does |
|---|---|---|
| `rihma_request_action` | `pid`, `action`, `risk`, `rollback`, `target`, `agent`, `harness` | Asks a person before a risky, outward or irreversible action: queued (`ACT-0001`) for approve, edit or reject in People in the loop. The kernel reads the action itself and judges it at the higher of the declared risk and what it sees (a force push, a delete, a deploy), with look-alike letters read as the letters they imitate. **The one tool whose answer can be an approval:** when a person set a standing rule for the project that covers the action's risk, agent and target, it answers `approved` at once, in the rule author's name and recorded (`action_auto_approved`). A critical action always waits for a person. The agent name is what the caller says it is; a rule that names agents trusts that name. |
| `rihma_action_status` | `pid`, `request_id` (optional) | Reads one request, or all of them: pending, approved, edited (with the command as the person changed it) or rejected. Poll it before running. |
| `rihma_feedback_open` | none | Open feedback on Rihmasto itself, and fixes not yet running here (FR-FBL1). |
| `rihma_feedback_report` | `pid`, `words`, `where`, `project`, `agent`, `harness` | Files feedback on Rihmasto itself, tracked on Your feedback; `pid` is the Rihmasto project. |
| `rihma_feedback_fixed` | `pid`, `id`, `state`, `commit`, `summary`, `agent`, `harness` | Reports a feedback item as being fixed, or fixed in a commit with a plain summary. A person settles it. |
| `rihma_board_read` | `pid` | The linked external board: the link, its items as last read in the board's own words, its data model, the drift and the conflicts. |
| `rihma_board_outbox` | `pid` | What to change on the board, in its own words: the changes a person pushed for an agent to carry. |
| `rihma_board_report` | `pid`, `items`, `applied`, `agent` | Reports the board's items as the agent read them, and the outbox changes it applied, signed for the operator. |
| `rihma_which_project` | `folder` | The project a folder belongs to, the most specific first, or none with the step (add it as a part, or adopt it). Call it first to find the `pid` the other tools take. It records nothing. |
| `rihma_where` | `pid` | A project's folders, origin, branches, CI and runners, deploy targets, agent sessions and what Rihmasto cannot see, each with its source. It records nothing. |
| `rihma_readiness` | `pid` | Tests, CI, deploy, docs, security and structure: each level now against what the project should have, why, where that is set and the next step. Not measured is said, never 0. |

Over `rihma_act`, `ask_agent` is refused: it is a person's message from the cockpit. An agent speaks
in the channel as itself, with `rihma_channel_post` or `rihma_ask_rihma`.

<!-- Per-area blocks (C23): each build area writes only between its own two markers. -->

<!-- >>> mch -->
Projects on several machines (FR-MCH1; [the guide](guides/projects-on-several-machines.md)):

| Tool | Arguments | What |
|---|---|---|
| `rihma_official_copy` | `pid` | Where a project's official copy lives, when it was last read over ssh or why not (not measured, last seen), its head, branches, recent commits and work in progress counts. A read. |
| `rihma_machines` | none | Every machine: how it is reached, its system and agents, when it was last seen and the projects whose official copy it holds. Never an address. A read. |
| `rihma_read_official_copy` | `pid` | Reads the official copy on its machine now, read-only there, signed as the server's operator (`machine_copy_read_asked`). |
<!-- <<< mch -->

<!-- >>> dev -->
- `rihma_dev_now` (read): who works on what, where, now, on every machine, or one project's view.
- `rihma_dev_machines` (read): each machine's reading level, why, and what would read it.
- `rihma_dev_report` (write): an agent reports its own step on this computer; kept in this computer's development
  buffer, never a ledger. A harness read from its own transcripts here is refused. See
  [Development as it happens](guides/development-as-it-happens.md).
<!-- <<< dev -->

<!-- >>> run -->
### Followed deployments

| Tool | Kind | What |
|---|---|---|
| `rihma_where_running` | read | what is deployed where (one project, or every project): state, commit or version, drift, when read |
| `rihma_running_changes` | read | the commits not deployed yet, the feedback fixed in them, whether a given commit is live there |
| `rihma_running_check` | write | read a followed deployment now, signed as the server's operator |
| `rihma_running_follow` | write | follow one with an address and GitHub or version address readers (never SSH, never private) |

See [Following deployments](guides/following-deployments.md).
<!-- <<< run -->

<!-- >>> cld -->
Cloud agents (FR-CLD1, FR-CLD2): `rihma_cloud_outputs` (a project's outputs, states, whose turn, with the rule that
named each agent; titles masked) and `rihma_cloud_waiting` (every project's outputs waiting on a person) are reads;
`rihma_cloud_follow` reads and records now, signed with the server's person and persona, and is refused where the
route would be (an archived project, a module turned off). No MCP tool comments on a pull request. See
[Cloud agents](guides/cloud-agents.md).
<!-- <<< cld -->

<!-- >>> ins -->
### Insights from elsewhere (FR-INS4)

| Tool | Arguments | What it does |
|---|---|---|
| `rihma_insights_in` | `pid` | Reads what came in from elsewhere: counts, sources and items with their state, title and attribution; the body only of an item a person accepted, never of an unvetted or dismissed one. |
| `rihma_insight_offer` | `pid`, `title`, `text`, `kind`, `agent` | Offers one insight: filed unvetted through the project's agent feed, signed as the agent for the server's person (`insight_offered`); refused where the change module is off and after 30 offers per agent per hour. |

No tool accepts, dismisses or routes an insight: a person vets it in the cockpit, in Ask Rihma or on the command
line. See [Insights from elsewhere](guides/insights-from-elsewhere.md).
<!-- <<< ins -->

<!-- >>> rev -->
Agent reviews and audits:

| Tool | Arguments | What it does |
|---|---|---|
| `rihma_reviews` | `pid`, `to` | Read: the agent reviews of a project, the ones put to `to` first, each with its state and what it waits for ([guide](guides/agent-reviews.md)). |
| `rihma_review_report` | `pid`, `review`, `report`, `agent`, `harness` | Files an agent review's findings report, signed as the agent for the server's person: parsed, its evidence checked read-only, kept masked; it answers the review's ask and decides nothing. `rihma_handoff` with `change` `RW-0001` gives the review's brief. |
<!-- <<< rev -->

<!-- >>> conn -->
Test connection (FR-RCH2, FR-RCH3; [guides/machines-and-asks.md](guides/machines-and-asks.md)):

| Tool | Arguments | What it returns |
|---|---|---|
| `rihma_test_connection` | `value`, `kind`, `pid`, `place` (each but `value` optional) | One read-only test of a typed connection, as the cockpit's Test connection runs it: the state (works, needs a fix, not measured), the verdict, the fix steps for that system and, for a machine, the drafted ask. The policy uses the server's persona; nothing is kept. |
| `rihma_connections` | `pid` | A project's typed connections that Connections does not test itself, each with its last kept test or none. Nothing is tested. |
<!-- <<< conn -->

<!-- >>> context-knowledge-graph -->
The Knowledge graph, read-only (FR-N3-AC-4, `mcp/graph_tools.py`; [guides/knowledge-graph.md](guides/knowledge-graph.md)):

| Tool | Arguments | What it returns |
|---|---|---|
| `rihma_graph` | `pid`, `cluster`, `layers`, `q`, `focus` (each but `pid` optional) | The project's map as the cockpit draws it for the assistant: counts, clusters (label, size, tested of testable, gap score, why they are together), issues, and the first 200 records and links. Not measured says why. |
| `rihma_graph_node` | `pid`, `id` | One record in depth: its links, what it rests on and what rests on it, its trail, source and clusters. |
| `rihma_graph_depends` | `pid`, `id`, `direction` (`down` or `up`) | What rests on the record (or what it rests on), and for a requirement the tasks a change would reopen and the releases that carry it; not measured before a contract, never 0. |

Holdout content is redacted from each, as from every tool; an unknown project or record is a plain tool error.
<!-- <<< context-knowledge-graph -->

## Resources

| URI | What it is |
|---|---|
| `rihma://projects/<pid>/spec` | the project's `spec.md` (`text/markdown`) |
| `rihma://projects/<pid>/contract` | the project's `contract.json` |
| `rihma://projects/<pid>/ledger` | the last 100 ledger records, as JSON: seq, kind, time, payload, hash |
| `rihma://cockpit/map` | `cockpit/ui_map.json`, the cockpit's map of views and controls |

`resources/list` lists them for every project that has them, and `resources/templates/list` gives
the three project templates.

## The safety boundary

- **Reads, proposals and operations, never decisions.** There is no tool that decides a card,
  answers a question, lets the factory assume, settles an assumption, approves, pauses, resumes,
  advances or deploys. One answer can carry an approval a person gave beforehand:
  `rihma_request_action` under that person's standing rule, never for a critical action, in their
  name and recorded. `rihma_act` carries out only the operations on its allow-list
  (`MCP_OPS`: reads, runs, builds and filed proposals, never a decision, an answer, an approval, a
  settlement, a delegation, the autonomy, the enforcement, a person's access, a pause, an archive or
  a removal), with the same checks the cockpit's Confirm has, and every tool says what it mirrors in the cockpit
  (`kernel/parity_more.py` `MCP`, FR-SET1-AC-12). The server's `instructions` say so to the client. A test checks that the tool list holds
  no such tool, and that `rihma_act` refuses each such operation
  (tests/test_parity_mcp.py).
- **One signer.** The person and persona are set when the server starts, not per call, so a model
  cannot sign as someone else. A name that is not a person cannot start it.
- **No holdouts.** The holdout custody (`<home>/holdouts/`) is never served: no resource or tool
  reads from it. The kernel's own records can quote a holdout, so every output is also guarded:
  - the ledger's holdout fields (`failing`, `expected`, `observed`, `steps`, a re-authoring
    reason) are dropped, and the reason of a failed holdout step is replaced. The record says which
    fields it lost, and a redacted record no longer matches its hash;
  - the kernel's phrase for a failed holdout ("holdout R-1-AC-2 failed at step 2: …") keeps its
    first part and loses the rest, wherever it appears (a project's `now` line, for example);
  - the string values of every scenario in the custody that its project's spec and contract do not
    already show are replaced by `[held out]` in any output. The custody is read for this only.
  - what the client itself sent is never redacted. A refusal names the argument names or the
    project id it was given, and a write answers with its own title, target or source, each as
    the client sent it. Redacting the client's own words would make every read tool an oracle:
    send candidate strings, see which come back as `[held out]`. What a write stored is the
    factory's record, and a later read of it is guarded like any other.
- **Nothing outside the home.** Project ids are checked by pattern, a project folder that leads out
  of the home (a link) is not a project, and every served file must resolve inside the home and
  outside the holdout custody. The one exception is the cockpit's map, which is part of the code.
  Paved roads, credentials and environment variables are never served. A live cell's last target
  names no folder of the machine, wherever it stands in a command: the factory home, the lanes and
  the user's home become `...` (also when the kernel's 120-character cut ends inside one), and every
  other absolute path, quoted or not, keeps only its last part (`pytest .../repo -k x`). Relative
  paths and web addresses stay as they are.
- **Clean stdout.** stdout carries only protocol messages. Logs and tracebacks go to stderr.
- **No line ends the server.** A line nested deeper than the JSON parser goes is refused with
  `-32700`, a line that breaks the server gets `-32603` with a null id and its traceback on stderr,
  and the next line is read as usual.

## Errors

- An unknown tool, or `arguments` that are not an object: JSON-RPC error `-32602`.
- Bad arguments (missing, not text, too long, an unknown name, a value outside its list) and an
  unknown project: a tool result with `isError: true` and a plain message, so the model can correct
  itself.
- An unknown resource, or one a project does not have yet: `-32002`. An unknown method: `-32601`.
  A line that is not JSON, or is nested too deeply to parse: `-32700`. A bug: `-32603` with the
  exception's type only.
- A message that is not a JSON-RPC 2.0 request: `-32600`. Its id is echoed only when it is a
  string or a number; any other id is answered with `null`.

## Protocol

The server implements MCP's handshake revisions: `initialize` (answering with `protocolVersion`,
`serverInfo` `{name: "rihma", title, version}`, `capabilities` `{tools: {}, resources: {}}` and
`instructions`), `notifications/initialized`, `tools/list`, `tools/call`, `resources/list`,
`resources/templates/list`, `resources/read` and `ping`. The field names were checked against the
2025-06-18 and 2025-11-25 specifications. It accepts `2025-11-25`, `2025-06-18`, `2025-03-26` and
`2024-11-05`, and answers any other requested version with `2025-11-25`. A batch (a JSON array) is
answered as an array.

The current MCP revision, 2026-07-28, drops the handshake for per-request metadata. This server
does not implement that revision. A client that supports both probes with `server/discover`, gets
"method not found" and falls back to `initialize`, as that revision's compatibility rules describe.
