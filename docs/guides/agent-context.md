# The coding agents' context: what each agent is given, now against what it should be

The coding agents that work on a project (Claude Code, Cursor, Codex, GitHub Copilot, OpenCode, Gemini CLI) each
read their own files: CLAUDE.md and the `.claude` folder, AGENTS.md, `.cursor/rules`, `.github` instructions. A
project whose CLAUDE.md says one thing and whose AGENTS.md says another, or where Cursor works and reads none of the
rules, has agents that work blind to its conventions. Rihmasto shows, for every project whose code lives elsewhere
(adopted, attached, a folder brought in, or made of parts), what each agent is given and what is missing (FR-AGR1).
Nothing found is ever run, and Rihmasto never writes into a project's folders.

## A project's AI tools view

The view opens with one sentence of where the project stands and what to do next, and **Ask Rihma**.

- **The tiles** (the scorecard's *Agent context* area): **Recorded** (Rihmasto's own record of the rules against the
  code now: current, behind with what came or went, or missing), **Rules** (how many rule files the agents get),
  **Agents** (whether every agent working here reads a rule file), **Drift** (whether the rules agree), and **Parts**
  on a project made of several folders. A tile opens its reason and **Fix it** when Rihma has a fix.
- **Rihma suggests**: this area's fixes for the project, each listing what it writes before you confirm.
- **Which agent reads which rules**: one row per coding agent, the ones working here first, one column per kind of
  file (rules, skills, subagents, commands, hooks and permissions, tool servers). Each count opens the files behind
  it and why that agent reads each one. **Worked here** opens the agent's sessions on this computer, each a link to
  its lane on the [Swarm](agent-swarm.md). An agent that works here and reads no rule file is a gap.
- **Where the rules disagree**: two rule files at a root that tell agents different test commands (and which agents
  read each); rules that name a test command other than the one a person set for the project or its pipeline
  runs; Rihmasto's own section in a rule file naming another project or an older contract. Each says the change to
  make, **Hand it to the agent** and **Ask Rihma**.
- **Recorded against the code now**: the record beside the code as two bars, the files that came or went, when and
  by whom it was recorded (its ledger record opens with its trail), and **Record the rules** (signed).
- **Where the rules live**: the main source and every part, each read where it is (its saved state on this computer,
  else Rihmasto's copy of main, else the material brought in), the commands its rules state, and whether
  Rihmasto's section is in a rule file. A part that is not on this computer says so and where it is.
- **Across your projects**: every project's tiles in one grid, worst first; the same grid is on **Agent
  operations**, with each fix's **Apply to N**.

The project's other agent views use the same reading: **Context** says what the coding agents are given beside what
Rihma's own agents are given; **Agent sessions** lists the sessions per coding agent, each into its Swarm lane,
whether or not the team's observability hub is on; **Agent operations** per project ends with the same card.

## Rihma's fixes

| Fix | When | What it does |
|---|---|---|
| Record the rules your coding agents read | no record, and the code holds rule files (P2) | reads the rules of the main source and every part and writes Rihmasto's own `agent_context.json` |
| Record the agents' rules again | the code changed since (P3) | the same, again |
| Give every working agent the project's rules | an agent works here and reads no rule file (P2) | hands that agent the change: a CLAUDE.md holding `@AGENTS.md` for Claude Code, an AGENTS.md pointing to CLAUDE.md for Cursor, Codex or Copilot |
| Have the agent write the project's rules | the code gives agents no rule file (P3) | hands the agent working there (or the next one that comes) the request to write AGENTS.md and a CLAUDE.md holding `@AGENTS.md` |
| Set the agents' rules straight where they disagree | drift (P2) | hands the agent working there each disagreement and its change |

The agent's change is a nudge through the swarm: you can follow it from sent to delivered to answered. While it is
open (sent or delivered), its tile, the drift list and the next step say where it stands and the fix is not offered
again. Where the code holds no rule file there is nothing to record yet: the Rules tile offers the writing instead.
Every fix fits every project it applies to and is signed once; any project can be left out.

## Who did what

A project's **Who acted** view starts with **Who did what**: every person and agent who acted in a window (24 hours,
7 days, 30 days or all), the busiest first, with how many records and of what kinds. A coding agent's posts in the
channel are that agent's, and so is what it signed for its operator ("Claude Code for Aino"); Rihma's runs are by
role; Rihmasto's own processes (the upstream sync, the ledger sweep) are Rihmasto itself, never people; an automation
is named by its name. A row opens its records, newest first; each record opens with its
file and every step that names it.

## Ask Rihma

- "Which agents read which rules here?", "Does Claude Code have the project's rules?"
- "Do the agents' rules drift here?" (with **Set the agents' rules straight** proposed)
- "Which projects lack agent rules?" (with the fixes for all of them)
- "Record the agent rules" (proposes the signed record)
- "Who did what here?"

## The API

- `GET /api/projects/<pid>/agent-rules`: the rules per source and per agent, the record, the drift, the sessions.
- `POST /api/projects/<pid>/agent-rules/record` (signed: `person`, `persona`): records the rules.
- `GET /api/projects/<pid>/who-did?window=24h|7d|30d|all[&actor=<key>]`: who acted, or one actor's records.
- `GET /api/scorecard?area=context`: every project's tiles; `GET /api/fixes`: the fixes.
