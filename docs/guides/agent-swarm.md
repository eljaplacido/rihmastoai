# The agent swarm: see every agent, nudge any of them, see it arrive

Open a project, then **Agents → Swarm** (`#/p/<project>/swarm`). It answers three questions for the project:
who is working on it right now, what each of them is doing, and whether what you sent them arrived. It is not a
chat log: the Agent channel stays where it was, and the Swarm links into it.

## What you see

- **Key figures**: sessions active now, sessions waiting on you, things that need you, open nudges (and how long
  the oldest has waited), and what Rihma's own agents cost in the window. Each figure jumps to its part of the page.
- **Needs you**: only what needs a person, each with its fix: a question no hook could deliver (Connect it), a
  copied hand-off no agent picked up within two hours (Send it live), a session waiting for your answer in its own
  window, a context nearly full, a failing automation or CI run.
- **Every agent, by time**: one lane per agent on one time axis with a "now" line, in four bands:
  - *People*: your nudges, questions and hand-offs;
  - *Coding agents*: every Claude Code or Codex session and every Cursor workspace that worked in the project's
    main folder, in any of its parts, or in the folder that holds it (only when it touched a file of the project).
    Each session is its own lane: forty-six sessions are forty-six lanes. A tool installed with no session yet, and
    a folder that is on another computer, are lanes that say so, with what to do;
  - *Rihma's agents*: the assistant, the analyst, the verifier and the builder cell, with their runs and cost;
  - *Pipelines and automations*: each automation, the CI check, the other checks, releases.
  Clicking a mark opens it: a session's drawer, a nudge's steps, or the record behind a run.
- **Coding agents** (the roster): one row per session with what it is doing now (its last tool call), how many of
  its own to-dos are open, how full its context was at its last turn, and whether it can hear you. Every row has
  **Nudge**, and **Connect it** when it cannot hear.
- **Did it arrive?**: every nudge as *Sent → Delivered → Answered* (which session, by which hook, when; the reply
  that answered it), every question put to an agent in the channel, and every hand-off as *Handed → Picked up →
  Answered* (copied, downloaded, launched live in Console, or filed for the builder cell). The same hand-off
  given several times within ten minutes is one item said "x3"; giving it again is refused with the one already
  given.
- **What Rihmasto cannot see here**: folders not on this computer, a project whose origin is on another machine,
  tools installed with no reader yet (OpenCode, the Antigravity CLI), sessions left out and why.

A session opens in a drawer: what it is doing now, its own to-do list (`TodoWrite`, or the tasks it made), its
context in tokens (and as a share of its window when the model's window is known), the tools it used lately, the
files it touched, whether it hears you and why, and the nudges sent to it.

## Can it hear you?

Each lane says it in words:

| Says | Means | Fix |
|---|---|---|
| Hears you live | Rihmasto's hooks are in its folder and it started after them, or its hook has been heard: a nudge reaches it at its next prompt, tool call or stop | none needed |
| Hears you next session | it started before the hooks (Claude Code reads its hooks when a session starts), or only the session-start hook is there | copy the message in now; a new session hears you |
| Hears you when it reads | only Rihmasto's MCP server is set up: it sees a nudge when it reads the channel itself | Connect it |
| Copy only | nothing of Rihmasto's is set up where it works | Connect it |
| Can't reach | its folder is not on this computer | add the machine in Settings → Machines |

**Connect it** is a fix Rihma proposes (also in *Rihma suggests* and on *Agent activity*, where **Connect all**
does it for every project it fits with one confirmation). The confirmation lists exactly what it writes: the
folder's own `.claude/settings.local.json` (Claude Code's per-machine file, which git ignores) with Rihmasto's
hooks beside yours, which stay, and Claude Code's local setting for Rihmasto's server; for Cursor, your own
`~/.cursor/mcp.json`. Rihmasto never writes into the repository's committed files.

## How a nudge reaches a running session

The hooks run on the session's start, each prompt, each tool call, each stop, each notice and its end. Each run
first reads a small index of what waits (no kernel, a few milliseconds), keeps the session's last event, and exits
when nothing waits. When a nudge waits for that session (or any session of its tool), the hook takes it, once, and
gives its text to the session: as added context at a prompt or a tool call, or at a stop by holding the stop once
with the message, so the agent takes it up before it finishes. The text says who asked and how to answer:
`rihma_channel_post` with `reply_to` over MCP, or `rihmasto channel <project> post ... --reply-to <message>`. The
reply moves the nudge to *Answered*. A hook that fails never stands in the agent's way.

What no hook can do, the page says: a session idle at its prompt hears you only when someone types in it; a session
started before Connect hears you from its next session; Codex and the Antigravity CLI hear you only when they read
the channel.

## Ask Rihma

- "What are my agents doing?": each active session, what it is doing, whether it hears you, and what needs you.
- "Did Claude Code get my question?": the newest nudge or hand-off step by step, why it stalled, Connect it.
- "Nudge Claude Code: run the full suite" (or "tell the cursor session ..."): a nudge proposed with where and when
  it will arrive; you confirm, signed.
- "Withdraw my nudge N-0003": taken back before any agent reads it.
- "Ask Claude Code what is left": still the channel's; it now becomes a nudge too, so the Swarm follows it.

## Across projects

**Agent activity** (`#/agents`) starts with *Can your agents hear you?*: every project by Claude Code, Cursor,
Nudges and Hand-offs, each cell in the scorecard's words (ok, needs a look, suggested, unavailable with why) and
leading to that project's Swarm, with Connect all.

## What is kept

Nudges in the project's `agent_mailbox.json` (and a small `agent_mailbox.pending.json` the hooks read); each
session's last event in `agent_presence/`; both in the project's Rihmasto folder. The ledger records
`nudge_created`, `nudge_delivered` and `nudge_withdrawn` with ids and who, never the text; the text is in the
channel. Session titles and prompts are the 140 redacted characters the trace already keeps.
