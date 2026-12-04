# Development as it happens: every machine, every agent, now

**Development now** shows who works on what, where, right now: each coding-agent session (any harness) with its
person, machine, folder and branch, what it does now, its last prompt (at most 140 redacted characters), the files it
touched, the tests it ran and how they went, and when it started and was last active; each working copy's
uncommitted changes and recent branches; and the IDE windows open on the project's folders. It reads this computer
live, and every machine you registered: over your own ssh (read-only), through a relay or any tool that reports, or
from a reading you import by hand.

Reading changes nothing and needs no approval. Turning reading on, relay tokens, imports and folder mappings are
signed and recorded, never with an address, a token or a full path.

## Where to find it

- **Development now** in the top navigation (`#/devlive`): every project and every machine. One sentence says who is
  working on what, where; rows are active first, grouped by project; the machines strip shows how each machine is read.
- A project's **Development** tab (`#/p/<pid>/devlive`): that project's sessions, work in progress, branches and IDE
  windows, and **What cannot be seen** with why.
- **Ask Rihma**: "who is working on what?", "what is happening on build-server?", "did the tests pass on
  build-server?", "why can't you see laptop?", "read build-server now", "turn on reading on build-server",
  "/srv/shop on build-server is shop", "import this reading for build-server: <the probe's lines>". Each answer
  has **Take me there**; writes are proposals you confirm.
- **Command line**: `rihmasto devlive now|machines|pull|reading|token-new|token-list|token-revoke|import|map|forget|probe`.
  A refusal is one line and exit 2.
- **MCP**: `rihma_dev_now`, `rihma_dev_machines` and `rihma_dev_report` (an agent reports its own step on this
  computer).

## How each machine is read

Each machine says its level and when it was last read, or why not:

| Level | Means |
| --- | --- |
| Read on this computer | the agents' own session files, git and the IDEs' state files, read live |
| Reports live | a relay or a tool posted events with a relay token |
| Read over ssh | Rihmasto ran the probe there over your ssh, read-only |
| Imported by hand | you imported the probe's printed reading |
| Last seen ... | the last reading is older than 30 minutes (a day for an import) |
| Not read | reading is not turned on and nothing reports from there |
| Can't reach | the last read failed: the reach doctor's verdict, the fix for that system and a drafted ask |

A figure that depends on a machine that was not read says **not measured** with why, never 0.

### Over ssh (read-only)

Turn on reading for an ssh machine (developer or IT working alone; IT in a team). **Read now** (or the background
read every five minutes) runs one constant command over your own ssh: batch mode, a known host key only, no
forwarding, no shared connection, a timeout, and `python3 -I -` with the probe on stdin and its parameters as data.
Nothing is written on that machine; a folder name is data, never code. A machine that does not answer is skipped
for a while unless you ask.

### A relay or any tool

**New token** (in Development now, Report from any tool) issues a relay token for one machine, one person and the
projects you choose, for 1 to 90 days (30 by default). It is shown once; only its hash is kept. Then, on that machine:

```
RIHMA_RELAY_TOKEN=dr_... python devprobe.py --post https://<your front>/i/v1/events --token-env RIHMA_RELAY_TOKEN
```

**Download the probe** gives `devprobe.py`: one file, the standard library only, Python 3.8 or later. It posts to
https or to this computer only, never follows a redirect, and reads the token from the environment only.

Any tool can post **dev-event/1** JSON lines to `/i/v1/events` with the header `X-Rihmasto-Token`, or point an
agent's own OpenTelemetry logs exporter (OTLP/HTTP JSON) at `/i/v1/logs`. The schema is served at
`GET /api/devlive/contract`. Who and where come from the token, never the payload; secret-like text is redacted
(an API key, a bearer value, and a relay or push token, also inside the setup lines this page gives you to copy, so
running one of them through an agent never puts the token on the page); events for a project outside the token's
scope are refused line by line, whether the folder, the git remote or the project the tool names says so. The events are kept in a bounded buffer
(the newest 5,000 within seven days per machine), never in a ledger. **Forget this machine's reading** empties it.

### By hand

Run `python devprobe.py --print > reading.jsonl` there and **Import a reading** for that machine. Each line is
checked by the same contract; a broken line is refused with its line number and reason. Or paste the lines to Ask Rihma
after "import this reading for <machine>:" and confirm the proposal.

## Which project a session belongs to

By folder: the project's folder or a part on this computer, its origin on another machine, a part that names a
machine, a folder a person mapped, the folder above when the session touched files under it, and a working copy whose
origin is the project's. A folder written from the home (`~/src/shop`, as an origin `host:~/src/shop` names it) is
read against that machine's home. A token for chosen projects never puts a session in another project, whichever rule
would. An unknown folder is listed under **Not attributed yet**; **This is the project** (developer or IT) maps it for
every later session there.

## The Swarm and asks

A session on another machine is a Swarm lane with its machine. Its reach is **Reached by an ask**: **Ask the agent
there** puts an ask to that agent in the project's agent channel. A waiting agent elsewhere or a large work in
progress there is Start here's step, and Ask Rihma ("what is happening on build-server?", "what is uncommitted on
build-server?", "who is working right now?") drafts the same ask for you to confirm.

## Who may do what

| Write | Solo | Team |
| --- | --- | --- |
| Turn reading on or off (ssh machines) | developer or IT | IT |
| Relay token: issue, revoke | developer or IT | IT |
| Import, Forget a machine's reading | developer or IT | IT |
| Map a folder to a project | developer or IT | developer or IT |

What applies where lists reading and tokens as all projects and a project's folders on other machines as this
project.
