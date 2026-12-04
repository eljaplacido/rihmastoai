# Agent observability: what the IDE agents did, per project

Your developers work in their IDE and terminal with coding agents: Claude Code, Cursor, Codex, OpenCode
and others. **Agent observability** shows, per project and for developers and IT, what those agents did
in the project's repository: the **Agent sessions** view.

The owner (2026-11-24): "this should be a per-project view for the developer and maybe the IT persona;
maybe not on by default but a module to plug in, but still something embedded inside the platform."

Rihmasto stays the system of record for decisions and evidence, not for telemetry
([D-0017](../../decisions/D-0017-governance-everywhere.md),
[D-0023](../../decisions/D-0023-what-rihmasto-is-and-is-not.md)): it reads when you open the view and
keeps nothing in a ledger, unless a person records a snapshot. It writes nothing into your repository.

## Where the sessions come from

**Rihmasto's own intake, by default.** Every agent that reports development events reports into one
place: OpenTelemetry logs posted to `/i/v1/logs`, dev-event/1 posted by the relay to `/i/v1/events`, or
an agent connected to Rihma's MCP server reporting each step with `rihma_dev_report` (see
[Development as it happens](development-as-it-happens.md)). With no external service set, Agent sessions
reads that intake, **attributed by folder**: each session belongs to the project whose folder it worked
in, or whose relay token it used. No mapping is needed.

**An external service, when IT sets one.** A team that runs its own agent observability service sets its
address in **Settings, Agent observability**; the view then reads that service's read API for the
project mapped to it (below).

## What the view shows

| Section | What it says | From the intake |
|---|---|---|
| Sessions by harness | the sessions per day, by harness, and each session | any reading |
| Rework hotspots | files touched by three or more sessions | any reading (a session counts once per file) |
| Failures and recovery | recovered, not recovered and cannot be told (a shell command has no file) | step-level readings only |
| Contract read before edit | of the sessions that touched code, the share that read the contract (AGENTS.md, CLAUDE.md, a contract file) before the first edit | step-level readings only |
| Session trajectories | productive, exploratory, execution and corrective steps, each session as a strip | step-level readings only |
| Hash chain | intact or broken, and what the verdict attests | not measured: the intake is a working buffer, not a hash-chained record |

**Step-level or a summary.** OpenTelemetry, `rihma_dev_report` and a tool posting each step report
**each step**. The probe (`devprobe.py`, read over ssh or run as the relay) reports **a summary per
session**: which session, where, which files. Failures, contract-first and trajectories need each step:
for a machine read only by the probe, those sections say *not measured: <machine>'s reading is a summary
per session (the probe), not each step*, with the next step. A section with nothing says **not
measured**, why, and how; it is never a zero.

A harness this computer reads from its own transcripts (Claude Code, Cursor, Codex) that also reports
over OpenTelemetry or `rihma_dev_report` here is kept as **steps only**: its session is the local
reader's lane, never a second one, and its steps feed the step-level sections.

**Privacy: metadata only.** Event types, times, harness, session ids, tool names, file paths, status;
never a prompt, a response, a diff or a line of source. The snapshot keeps counts and ids, never a step.

## Turn it on

The module is **off by default** and in no preset. A developer, IT, a product owner, a business owner
or compliance turns it on for one project (or the factory) in **Settings, Modules**, or:

```bash
rihmasto modules set --project <pid> --enable agentobs --person "Dana Example" --persona developer
```

On a project with the module on, developers and IT see the **Agent sessions** tab.

## Make a repository report

The view's **Report from this repository** card says whether the repository reports and lists
Rihmasto's own steps, with the folder filled in:

1. **Connect it**: Rihmasto's live hooks and MCP server in the folder's own settings
   (`rihmasto ide connect <pid> --folder <folder>`, or the Connect it button).
2. **Report from any tool**: issue a relay token in **Development now**, then set OpenTelemetry to the
   intake (`OTEL_EXPORTER_OTLP_LOGS_ENDPOINT=<front>/i/v1/logs`, `OTEL_EXPORTER_OTLP_PROTOCOL=http/json`,
   the token as a bearer header).
3. Or run **the relay** on the machine where the agent works
   (`python devprobe.py --post <front>/i/v1/events --token-env RIHMA_RELAY_TOKEN`).

When an external service is set and IT wrote a setup note, the note is shown with these steps.

**Markers.** Whether a repository reports is read from generic markers, by file name or one settings
file's keys only (nothing else is opened, nothing is run):

- `rihmasto-hooks`: Rihmasto's own live hooks in `.claude/settings.local.json`;
- `otel-claude-code`: an `OTEL_EXPORTER_OTLP_ENDPOINT` or `OTEL_EXPORTER_OTLP_LOGS_ENDPOINT` key in
  `.claude/settings.json`'s `env` (the key only; its value is never read into the result);
- `otel-codex`: an `[otel]` section in `.codex/config.toml`;
- `it:<name>`: each marker file name IT lists.

What it finds is on the project's **AI tools in this project** card and in the ledger
(`agentobs_instrumentation_seen`).

## IT's platform-wide settings

In **Settings, Agent observability** (platform-wide: every project), IT alone sets, each signed and
recorded (`agentobs_settings_set`):

- **Marker file names**: at most 20 names relative to a repository, no `..`, no absolute path;
- **The catalog annotation key** that names a repository's project for an external service
  (`rihmasto.dev/project` by default);
- **A setup note** for the external service (300 characters), shown with the setup steps;
- **The external service's address**, optional. A loopback or private address is read at once; one on
  your own network under a public-looking name: tick *It is on our own network* (`--private`); a hosted
  one only with IT's explicit consent (`--hosted`) and over https. A token is named by its environment
  variable (`--token-env AGENTOBS_TOKEN`), never kept, recorded or shown.

```bash
rihmasto agentobs settings --markers tools/telemetry.yml --annotation example.org/service \
  --note "Ask IT for access" --person "Ilkka Example" --persona it
rihmasto agentobs settings --url https://observability.example.internal --private --person "Ilkka Example" --persona it
rihmasto agentobs status
```

## Map a project to an external service

Only with an external service set. A repository's id is found from the catalog annotation IT names in
`catalog-info.yaml`, else `owner/repo` from the git remote `origin`, else `local/<folder name>`; Rihmasto
suggests the one the service knows, and a developer or IT confirms it (`agentobs_mapped`).

```bash
rihmasto agentobs map <pid> --suggested --person "Dana Example" --persona developer
rihmasto agentobs show <pid>
```

## Record what it shows

**Record what it shows** (or `rihmasto agentobs snapshot <pid>`) puts the figures that matter into the
project's ledger (`agent_sessions_observed`, with its source: `intake` or `external`). When something new
appears since the last record, `agent_failure_unrecovered` or `agent_rework_heavy` follows, so an
automation can react. Automations add the action `agent_snapshot` and three templates.

## Ask Rihma

"How are the agent sessions going?" is answered from the project's source, with Take me there to the
view, and for each section not measured the next step (a relay token and OpenTelemetry, or
`rihma_dev_report`). With the module off, Ask Rihma proposes turning it on. IT asking "set the marker
files to tools/telemetry.yml" or "set the annotation key example.org/service" gets a proposal with
those values, confirmed and signed by IT; anyone else is told IT sets them.

## Where else it shows

Insights (QA, Governance, Usage tiles), Review ("From your IDE agents"), the agent channel, the
copilot's catalogue and the check *Unrecovered agent failures* read the intake when no external service
is set, and the mapped service otherwise (`kernel/agentobs/feeds.py`).

See also [Your IDE and Rihmasto](ide-and-rihmasto.md) and
[Use only what you need](use-only-what-you-need.md).
