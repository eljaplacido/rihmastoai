# Every agent, across projects

**Agents → Agent activity** (`#/agents`) opens with **Every agent, across projects**: one list of every agent lane of
every live project (each coding session, Rihma's agents, the pipelines), above the grid that says whether each
project's agents can hear you.

## What each row says

- the project, the agent and its **state**: waiting on you, stuck, failed, offline, active or idle; those that need
  you come first, then the active ones, then the most expensive;
- what it is doing (its title or current task) and its heartbeat ("heard 3 min ago"), or when it was last seen;
- its **cost in the window**: a coding session's turns in the window priced from Agent operations' price table, or
  **not measured** with why (a model with no price, a tool that keeps no token counts, a pipeline), never $0; a
  session read only from its end says *partial*;
- **Nudge** on every coding agent. The row opens that project's Swarm on the lane.

Each project has a subtotal (the measured sum, with how many lanes are not measured beside it). Archived projects are
left out and named; a project that cannot be read says why and never stops the rest. Reading the list writes nothing.

## Filters

Filter by **project**, **tool**, **band** (coding agents, Rihma's agents, pipelines) and **state**, in a window of
24 hours, 7 or 30 days. The filters are kept in the address (`#/agents?state=waiting&tool=claude-code`), so a link
opens the same list. The same list is `GET /api/swarm?window=&project=&tool=&band=&state=`.

## Ask Rihma

With or without a project open: "what are my agents doing across projects?", "which agent costs the most?", "cost
per agent this week", "which projects have agents waiting on me?". Rihma answers by rule with the top lanes and
their cost, proposes **Connect it** across projects where agents cannot hear you, or a nudge to a named lane, and
**Take me there** opens this list with the filters.

See also [The agent swarm seen whole](agent-swarm-more.md).
