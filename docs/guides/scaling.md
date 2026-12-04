# Beyond one machine

Rihmasto runs as one process on one machine, with one home folder. People, coding agents and
deployments can be on many machines; the records are in one place. This page says what is per machine
today, what already spans machines, the limits, how to size it from what is measured, and the options
for going further.

Ask Rihma answers the same from your home's real state: *"can Rihmasto run on several machines?"*,
*"can it scale for a team?"* or *"does it have high availability?"*. It names your access mode, whether
IT's sign-in proxy is set, the machines you registered and the next step.

## What is per machine today

| Part | Where it lives | What that means |
|---|---|---|
| The home | One folder (`--home`, else `$RIHMASTO_HOME`, else `var/` in the checkout) | Every project, ledger, setting and decision is in it. Back it up yourself. |
| Ledgers | Hash-chained JSON files in the home (`kernel/ledger.py`) | Appended by the one process that holds the home. |
| The cockpit | One process, bound to `127.0.0.1` only (`cockpit/server.py`, `LOOPBACK`) | It refuses any other address. Other devices reach it through a front, below. |
| Kept answers | In the process, and in the home's `_cockpit/kept.json` (`kernel/kept_answers.py`) | A second process on another machine would not see the first one's. |
| File locks | Local lock files beside each record (`kernel/store.py`, `kernel/filelock.py`) | They hold between threads and processes on one machine. They are not a network lock. |

**Two hosts must never write one home.** A home on a network share, or synced between two machines
while both run a cockpit, can lose or fork records: the locks do not cross machines, and two writers
can append to one ledger at once. Run one cockpit per home, and give each machine its own home if it
needs one.

## What already spans machines

- **People on any device.** The cockpit stays on loopback. A trusted HTTPS front in front of it
  (`rihmasto-cockpit --public-origin https://rihmasto.example.org`) lets phones and laptops in, each
  person signing as themselves in team mode. With IT's identity-aware proxy and access file, access
  is enforced: every decision is signed by a verified identity
  ([access](access.md#setting-up-an-identity-aware-proxy)). An SSH tunnel works for one person.
- **Coding agents on other machines.** **Settings > Machines** lists the computers where your agents
  and working copies are (a `laptop`, a `build-server`), how each is reached (SSH, HTTPS or by hand)
  and which agents run there. Asks travel to those agents, and **Test connection** says whether a
  machine answers ([machines and asks](machines-and-asks.md)). An agent on the same machine as the
  cockpit connects over the MCP server ([MCP](../mcp.md)).
- **Deployments read remotely.** Destinations, checks and probes read deployed services wherever they
  run, over HTTP, DNS or a database connection ([destinations](destinations.md),
  [console and checks](console-and-checks.md)).
- **Events and notices out.** The relay sends signed events to your receivers, and notices go to
  Teams, Slack or email; verified webhooks come in ([integrations](integrations.md)).
- **Observer links.** A read-only view for someone outside, without an account
  ([observer links](observer-links.md)).
- **A witness for the ledger.** Anchoring copies ledger heads to a witness folder another machine
  holds, so a rewrite of everything on this machine is caught
  ([anchoring](never-lost.md#anchored-ledger-heads)).
- **Two homes sharing one GPU box.** Two homes on the machine that holds the GPU box (the locks are local
  ones, so not across a network share) can share a resource's slots through a shared quota folder: each lane lease takes a slot,
  split fairly by yield with at least one each, and a lease with no heartbeat is freed. Off by default; IT sets it
  on Agent operations' Capacity panel ([agent operations](agent-operations.md)).
- **A public copy of the code.** The release export writes a scanned snapshot to a public repository,
  and contributions come back through the import ([maintainers](../maintainers.md)).

## Limits, said plainly

- **No shared database.** The records are files in one home.
- **No high availability.** If the machine or the process stops, the cockpit is down until it starts
  again. Runs in flight at a restart show as interrupted, with Run it again.
- **No multi-writer.** One process writes a home. A second cockpit on the same home is not supported.
- **Backup is yours.** Copy the home while the cockpit is stopped, or snapshot the disk it is on.
  Anchors with a witness show whether a restored ledger is the one you anchored.

## Sizing: what is measured

Only what has been measured is given as a number. Everything else is *not measured*, never a guess.

| Question | Measured | Source |
|---|---|---|
| Projects in one home | A home of 16 real projects: pages that took 5 to 90 s are served from kept answers, each saying when it was measured | `kernel/kept_answers.py`, `tests/test_perf_restart.py` |
| Browser tabs asking for Home at once | 8 tabs share one build of the page | `tests/test_neverlost_acc.py` |
| People in team mode | Up to 500 users in the team file (a cap in the code, not a measured load) | `kernel/team.py` |
| Machines in the list | Up to 50 (a cap in the code) | `kernel/machines.py` |
| People working at the same moment | not measured | |
| Ledger records before a page slows | not measured | |
| Agents connected at once | not measured | |

If you measure one of the *not measured* rows on your own home, the numbers belong here with how they
were measured.

### Time a cold start

`python tools/cold_load.py --home <your home>` times the slow pages' first read after a restart on a copy of the
home, never the home itself: it copies the home (the same guard as the write sweep: it never works in the home it
reads or under the live one), starts the cockpit on the copy, lets the background measure run once and keep its
answers in `_cockpit/kept.json`, stops it, starts it again with that snapshot only, and times the scorecard, Context
health, the Data page and the first project's context map twice for each persona (`--persona`, repeatable; the
first read and the second). It writes `cold-load.json` and `cold-load.md` to `--out` (a new temporary folder when not
named): seconds per read, and "not measured" with why for a route that failed. It exits 1 when a first read after
the restart took longer than `--budget` seconds (default 5, the "few seconds" of FR-PRF1). `tests/test_cold_load.py`
runs it on a small home.

## Options for the path forward

These are options, not promises. None is built.

- **A shared database behind the store**, so that two cockpit processes could serve one home.
- **A standby machine** that takes over a copied home when the first stops.
- **Projects on other machines over SSH**, so a home could hold projects whose folders live elsewhere.

Each would come with its own decision record and acceptance criteria before any of it is built.

## Next steps

1. Want other people in? Turn on team mode in **Settings > People and access** and put an HTTPS front or IT's
   proxy in front of the cockpit ([access](access.md)).
2. Agents on other computers? Add each one in **Settings > Machines** and press **Test connection**
   ([machines and asks](machines-and-asks.md)).
3. Worried about losing the home? Anchor the ledger to a witness and back the home up.
