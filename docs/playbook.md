# The daily playbook

What each persona does in Rihmasto on an ordinary day, move by move. Every move names the view or control
to press (its id in the cockpit's map, `cockpit/ui_map.json`) and the words to give Ask Rihma, which does
the same from your real state: it takes you to that step's view or control with the next thing to do.
A move on a view across projects (Home, Health, Integrations and data, Settings) is asked with no project
open; a move inside a project is asked there. Solo, you hold every persona: read the sections in order. In
a team, read your own.

This page is the source of the published playbook. A test (`tests/test_playbook_current.py`) fails when a
view is added to the cockpit and this page neither names it nor lists it as left out on purpose, when an id
cited here no longer exists, and when an Ask Rihma phrase here no longer takes you to a view or control its
own step cites, so the playbook cannot go stale silently.

## Everyone: start the day

1. **Open Home** (view `home`). The first card is **Since you last looked** (control `review_card`): what
   agents shipped, what went wrong and what waits on you.
   Ask Rihma: *"what did agents ship since I last looked?"*
2. **Enter a project.** **Start here** (control `start_here`) at the top of its first view says what
   Rihmasto understood the project to be and the one to three things to do now, each a button.
   Ask Rihma: *"what should I do here?"*
3. **Decide what waits on you** in **Decide what matters** (view `decide`): open a row (control
   `decide_row`), or let Rihma settle what the standing rules allow (control `decide_apply`).
   Ask Rihma: *"what decisions are waiting?"*
4. **Something unclear or wrong?** Press **This is unclear / this is wrong** at the foot of any view
   (control `give_feedback`), or report it on **Your feedback** (view `feedback`, control `fb_loop`). Each
   report is tracked until it says *fixed in commit X, running here*.
   Ask Rihma: *"feedback: the board is confusing"*, then later *"what happened to my feedback?"*

## Developer

1. **Scan this project** (control `project_scan`) on the project's Overview, or on the Board while it is
   empty. It reads the project's folders, git activity, its own task lists and the coding-agent sessions,
   then feeds the **Development board** (view `board`), which you group by part, owner, epic or source
   (control `board_group`). It writes nothing into the project's folders.
   Ask Rihma: *"scan this project"*, then *"show me the board"*
2. **Connect your coding agent.** On an adopted or attached project's Overview, **Connect** (control
   `ide_connect`) connects Claude Code or Cursor in the project's folder, in your name; **Work from your
   IDE** (control `ide_setup`) gives the MCP configuration to paste for Claude Code, Cursor or Codex.
   Ask Rihma: *"connect Claude Code to Rihmasto"*: it says what it will write in which folder, and you confirm.
3. **Watch the agent swarm** (view `swarm`): every coding-agent session is a lane beside people, Rihma's
   agents and pipelines. **Nudge** a running session (control `swarm_nudge`), and **Withdraw a nudge**
   that is not delivered yet (control `swarm_withdraw`). The **Live map** (view `map`) draws the same
   agents and where they reach.
   Ask Rihma: *"show the agent swarm"*, *"nudge claude code to run the tests"*, *"withdraw the nudge"*
4. **See who acted** (view `who`): every run, person and agent on the project, and **Who acted** under
   each Ask Rihma answer (control `who_acted`).
   Ask Rihma: *"who acted here?"*
5. **Fix what fails.** The project's **Health** (view `checks`) names each failing check's cause and its
   one fix; **Run a check now** (control `health_run`).
   Ask Rihma: *"what is failing?"*
6. **Keep an eye on sync.** The bell in the top bar lists live sync alerts and the investigations Rihma
   started on its own. Ask Rihma has no rule of its own for the bell yet: open it from the top bar.
7. **Development now** (view `devlive`): the coding-agent sessions, uncommitted changes and IDE windows in
   the project's folders on this computer and the other machines it lives on; **Read now** reads a machine
   over ssh at once (control `devlive_pull`). Across every project, **Development now** (view `devlive_all`).
   Ask Rihma: *"what is everyone working on right now?"*
8. **Cloud agents** (view `cloud`): what Copilot, Codex, Claude Code on the web and bots did on the
   project, each pull request and its CI; **Read now** (control `cloud_follow`).
   Ask Rihma: *"what did the cloud agents do?"*

## IT

1. **Health across projects** (view `health_all`): every check by cause, with **Enable a check on several
   projects** (control `health_enable_all`).
   Ask Rihma: *"what is the health of my projects?"*
2. **Integrations and data** (view `connections`): every connection, platform-wide and per project.
   **Test** each one (control `connect_test`), choose audit only or apply (control `connect_mode`), and
   register a machine a project's code or runner lives on (control `connect_machine`).
   Ask Rihma: *"what is connected?"*; inside a project, "test the connections" proposes a signed Test for each.
3. **Machines** in Settings (control `machines_page`): the computers where agents and working copies are;
   add one (control `machine_add`) so asks reach its agents.
   Ask Rihma: *"show my machines"*
4. **People and access** in Settings: solo or team (control `people_mode`), users and invite links.
   Beyond one machine, see [scaling](guides/scaling.md).
   Ask Rihma: *"can Rihmasto run on several machines?"*
5. **Destinations** (view `destinations`): where each capability runs and is published; **Check the
   destinations now** (control `destinations_check`).
   Ask Rihma: *"where does this project go?"*
6. **Incidents** (view `incidents_all`): open ones first, each with **Investigate with Rihma** (control
   `investigate_incident`).
   Ask Rihma: *"what incidents are open?"*

## Product owner

1. **People in the loop** (view `loop`): who still has to answer what. **Ask someone** (control
   `hitl_ask`) and see what is **Waiting on someone** (control `hitl_waiting`).
   Ask Rihma: *"who is waiting on whom?"*
2. **Alignment** (view `align`) on an adopted project: **Triage** its items (control `align_triage`), and
   **Decide what matters** in the project (view `triage`).
   Ask Rihma: *"triage the alignment items"*
3. **Review** (view `review_all`): what agents shipped, marked **Reviewed** one by one (control
   `review_mark`).
   Ask Rihma: *"what should I review?"*
4. **The board again** (view `board`): what moved, what is blocked and who holds it.
   Ask Rihma: *"show me the board"*
5. **Product** (view `product`): the goals, the epics under each and their requirements with their
   acceptance state; **Accept** an epic once its criteria hold (control `epic_accept`).
   Ask Rihma: *"how are we doing against our goals?"*
6. **Agent reviews** (view `agent_reviews`): hand a review or an audit to an agent (control
   `agent_review_start`); its findings come back ranked and you choose which become changes.
   Ask Rihma: *"show the agent reviews"*

## Business owner

1. **All decisions** (view `inbox_all`): the cards waiting on you, decided in place (control `decide`).
   Ask Rihma: *"what is waiting on me?"*
2. **Track** (view `track`): whether a project is on track against its approved plan.
   Ask Rihma: *"is the project on track?"*
3. **The delivery square** (view `square`): **Where users are heard** (control `square_coverage`) and
   the signals they leave.
   Ask Rihma: *"where do our users talk?"*
4. **Insights** (view `insights_all`): health, governance, cost and quality across projects, counted from
   the records, with *not measured* where nothing measures it.
   Ask Rihma: *"how do my projects stand?"*
5. **Share** (view `share`): a time-limited, read-only link for someone outside.
6. **Priorities** (view `priorities`) in a project: its open work in four quadrants (Do now, Schedule,
   Delegate, Drop), each with why.
   Ask Rihma: *"show the eisenhower matrix"*

## Where to read more

- [Start here](guides/start-here.md), [the development board](guides/development-board.md),
  [the agent swarm](guides/agent-swarm.md), [connections](guides/connections.md),
  [people in the loop](guides/people-in-the-loop.md), [health](guides/health.md) and
  [destinations](guides/destinations.md).
- [The cockpit](cockpit.md) lists every view.
