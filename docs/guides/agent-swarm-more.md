# The agent swarm seen whole: filter, act on many, see hand-offs, what an agent knows and what it used

This page adds to [The agent swarm](agent-swarm.md). Open a project, then **Agents → Swarm**
(`#/p/<project>/swarm`). Everything here is also one question away in Ask Rihma, which answers from the same records
and proposes the next step; nothing is written until you confirm, signed with your name and persona.

## The strip: filter the agents by what they need

The tiles at the top count **active now**, **waiting on you**, **need you**, **offline** (a coding agent not heard
for 30 minutes or more, not connected, or with only older sessions), **failures today** (Rihma's and the pipelines'
runs that failed, were refused or escalated since the start of today, by Health's cause: a setup gap is never a
failure), **open nudges**, **cost today** and **agent tokens today**.

Press a tile to show only its agents: the lanes and *Needs you* then show the matching rows, with
"Showing: offline (3) · Show all". The filter stays in the address (`?filter=offline`), so a reload or a link keeps it.
A cost that cannot be measured (a model with no price, a tool that keeps no token counts) says **not measured** with
why, never $0.

Ask Rihma: "which agents are offline?", "how many agents are offline?", "what failed today?". Take me there opens
the filtered Swarm.

## One row per agent

The roster and the lanes are one card. Each coding session's row leads with its state, what it is doing (or its
title), its **heartbeat** from Rihmasto's hook ("heard 3 min ago"; with no hook, "no hook heard: not connected",
never guessed from its transcript), its open to-dos, how full its context is, whether it can hear you, what it cost
in the window, and **Nudge**, **Connect it** and **Open**. The lane runs on the shared time axis with the now line.

Arrows join the lanes: a nudge from People to the session that got it, and a **hand-off** from People to the session
that took it (dashed until it is answered, then one back). The line under the chart counts both.

An agent that cannot be heard is never hidden. Its lane says when it was last seen ("Not connected, last seen 2 days
ago", or "never seen here"); after **Connect it**, "Connected at 14:05, waiting for its first heartbeat" until the
hook is heard, then the lane says heard. A tool whose sessions all ended before the window keeps a hatched lane
("Claude Code in shop: last seen 3 days ago (session 1a2b3c4d), nothing in this window") with **Open session**.
The nudge composer says what a nudge does now: delivers at its next prompt or tool call, is queued until it connects,
or cannot be delivered until it is connected.

Idle sessions with open to-dos have a line above the lanes saying so and how to wake them, with **Nudge** prefilled
"Carry on with <its first open to-do>, or say in the agent channel what blocks you." Nothing is sent until you press
Send. Ask Rihma says the same words when you ask what the agents are doing.

Ask Rihma: "who took my hand-off?", "when did Claude Code last check in?", "which agents can't you reach?" (it lists
each with when it was last seen and proposes only Connect it).

## The hand-off graph and the goals

Beside the window, **Lanes | Hand-off graph** and **No grouping | By goal** change the view (kept in the address as
`?view=graph` and `?group=goal`).

- **Hand-off graph**: people, goals, each coding session and Rihma's builder cell, left to right. Each edge is one
  record (a hand-off, a nudge, an agent's reply to another session) with its state: handed, picked up, answered, or
  stalled (listed first). A hand-off nobody took points at the tool as a gap. Select a node to open its drawer; the
  table beside it lists every edge with its record. Arrow keys move between nodes.
- **By goal**: the session lanes grouped under the goal or change each works on, from what is recorded only (its
  branch's item code, the hand-off it took, a nudge's task), each group with its sessions, state and open items.
  Sessions with none are under **No goal said**, never guessed.

Below *Did it arrive?*, **Who hands off to whom** draws the same records as a layered flow: people on the left, the
agents and the builder cell on the right, each edge counted and toned (stalled, answered, sent), with a table twin.
On **Automations**, **What feeds what** draws what starts each thing, the thing and where it runs the same way.

Ask Rihma: "who handed what to whom?", "which agents are on goal G-3?", "show the hand-off graph", "who hands off to
whom?", "what triggers what?".

## Needs you: act on many, and standing rules

Each *Needs you* item has a checkbox. Tick some (or **Select all**) and:

- **Apply N fixes**: one confirmation listing what each fix writes, then applied in your name;
- **Withdraw N nudges**: each nudge not yet delivered is withdrawn, signed once, one record each;
- **Snooze N for a day**: they come back on their own (at most 72 hours).

**Quiet this kind…** keeps a standing rule: which kind (context warnings, waiting on you, nudges not heard,
hand-offs not picked up, failing runs), for this session, this tool or any agent, on **this project** or on **every
project** (platform-wide), until a date (at most 90 days). A context rule can quiet only below a threshold. The form
and every answer say which scope applies. A rule quiets *Needs you* items only: the agent's lane stays. Quieted items
are under **Quieted by your rules (n)** with **Undo**, and the rules in force are listed platform-wide apart from this
project's, each with **Remove**. An archived project takes no rule until it is restored.

Ask Rihma: "stop flagging context warnings on this project", "quiet waiting-on-you for Cursor for a week", "snooze
what needs me", "apply all the swarm fixes", "withdraw all stalled nudges" (each a proposal you confirm), and "which
swarm rules are on?" (a read).

## A session in depth

**Open** on a row (or a mark) opens its drawer:

- **Why it is flagged**, first: every reason it needs you with its evidence and fix: waiting on you, context nearly
  full, a long step, a nudge it cannot hear (Connect it or Send again), older than its hooks, or a day far over its
  usual (both numbers said). The drawer's chip takes the worst tone.
- **Tokens per day** over its life (input, output, cache read and written), and its **cost** from Agent operations'
  price table, or **Cost not measured** with why, the models with no price, **Price a model** and Ask Rihma to set
  the price. A local model says it runs locally; a plan's model says it is covered by the plan.
- **What it knows**: the rule files its tool loads on its folder path (every CLAUDE.md and .claude/rules for Claude
  Code; AGENTS.md for Codex, Cursor and OpenCode; Cursor's rules that apply), with Rihmasto's own section named when
  its session-start hook is there; personal files (CLAUDE.local.md, your own ~/.claude/CLAUDE.md) are named as
  *personal, never read*; the specs and contracts it read with when; its skills and Rihma tools; its token budget.
- **Hand-off context**: for the newest hand-off it took, each key of the brief (criteria, convention files, tasks)
  marked carried and seen, dropped, or seen but not in the brief. **Hand it the missing context** opens the nudge
  composer with the dropped items for you to send.

Ask Rihma: "why is session 1a2b3c4d flagged?", "what did that session cost?", "what does the Claude Code session
1a2b3c4d know?", "which rules did it load?", "what did the hand-off lose?" (it proposes the nudge with the dropped
items).

## The Live map

On **Agents → Live map**, each coding session is its own node (the active ones, then the newest, six at most, then
"N more sessions" to the Swarm), each with its tokens today and over seven days, and a chart per day in its details.
The IDE pill says "N sessions · X tokens today". Ask Rihma: "how much did my agents use today?", "tokens per day",
"which session used the most?".

Across projects, see [Every agent, across projects](swarm-across-projects.md).
