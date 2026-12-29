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
- "Why is Claude Code stuck on this project, and what do I do?" (the Ask button on a stuck item), "what is the agent
  stuck on?", "why did Cursor stop?": for that lane, or each stuck item, the reason (a nudge it cannot hear, a
  hand-off nobody picked up, it waits for your answer in its own window, its context is nearly full, its runs fail)
  and the item's own fix proposed: Connect it, Send it live, withdraw it, or answer it in its window. With nothing
  stuck it says so and names the oldest open nudge.
- "What is session 31679123 doing?", "what did the Claude session last do?", "which sessions are idle?": its state,
  what it last did ("idle since 14:02; last did Edit app/main.py on "Fix login"; 3 to-dos open") and whether it
  hears you, with a nudge to carry on prefilled from its first open to-do: confirm it, signed, or say "nudge
  <label>: <your words>" to send your own words.
  "What are my agents doing?" says the same for each idle lane and how to wake it, proposing nothing.
- "Pause the Claude Code session", "resume session 31679123", "re-run AU-3", "resume session 31679123 headless:
  finish the tests": proposed as Pause, Resume, Re-run or Resume headless with what happens (see *Act on a lane*
  below); a session that cannot be paused is offered the nudge "Stop after this step and wait for me".
- "Connect all my agents" (or "connect my agents" with no project open): one Connect it per tool across every
  project that needs it, as Connect all on Agent activity; archived projects are left out.
- On an archived project every answer here starts with its archive line, Take me there opens Projects, Archived
  (Restore), and nothing is proposed: say "restore it" or press Restore first.

## What needs you on the Live map

A project's **Live map** (`#/p/<project>/map`) lists *N things need you* above the map: each node that needs
attention, or is a blind spot not connected yet (never a failure), with its layer in words (your IDE and tools,
Rihmasto, where it runs), what it says, why, **Open** to the place to fix it and **Show on map**. No lens hides
them, and the *Needs attention* group lights only them. The *Spec & contract* node says how many requirements, how
many criteria are verified, have a test, or are untested (not measured when the tests cannot be read), and waits on
you when criteria are untested, alignment gaps are open or requirements proposed from the repository wait to be
accepted, naming that one next step.

Ask Rihma says the same list: "what needs me on the live map?", "things need you", "blind spots on the map", "what
needs attention on the map?" (with no project open: per project, the most first). It proposes Read the repository
when the spec was never read from it, and Connect Claude Code when no IDE agent trace is found; Take me there lights
the list.

## Across projects

**Agent activity** (`#/agents`) starts with *Can your agents hear you?*: every project by Claude Code, Cursor,
Nudges and Hand-offs, each cell in the scorecard's words (ok, needs a look, suggested, unavailable with why) and
leading to that project's Swarm, with Connect all.

## What is kept

Nudges in the project's `agent_mailbox.json` (and a small `agent_mailbox.pending.json` the hooks read); each
session's last event in `agent_presence/`; both in the project's Rihmasto folder. The ledger records
`nudge_created`, `nudge_delivered` and `nudge_withdrawn` with ids and who, never the text; the text is in the
channel. Session titles and prompts are the 140 redacted characters the trace already keeps.

<!-- Per-area blocks (C23): each build area writes only between its own two markers. -->

<!-- >>> dev -->
### Sessions on other machines (FR-DEV3)

With reading on for a machine (ssh, a relay or an import), its sessions are Swarm lanes like any other, with "on
<machine>" in their line. Their reach is **Reached by an ask**: **Ask the agent there** puts an ask to that agent in
the project's agent channel. See [Development as it happens](development-as-it-happens.md).
<!-- <<< dev -->

<!-- >>> agent-connect-hooks -->
## Act on a lane (FR-SWM2)

Every write below is signed with your name and persona and recorded on the project's ledger; each is a button on
the Swarm, a proposal of Ask Rihma by rule, and a `rihmasto swarm ...` command.

### Set it up

A lane that does not hear you live has **Set it up** (on its row, and in the Nudge composer). It says how the agent
hears you now and numbers the steps from there, each with its button: **Connect it** (the swarm's own fix), **Set up
Codex / OpenCode / Antigravity CLI** (Rihmasto's server in that tool's own user-level file: `~/.codex/config.toml`,
`~/.config/opencode/opencode.json`, `~/.gemini/antigravity/mcp_config.json` and `~/.gemini/config/mcp_config.json`;
platform-wide, the same for every
project), **Copy** the configuration or the command to run on another machine, and **Register** the machine a folder
is on. Ask Rihma: "how do I make codex hear me?", "why can't cursor hear me?", "connect codex".

### Connect and disconnect, one at a time or all

Connect Cursor live adds Rihmasto's hooks to the folder's `.cursor/hooks.json` (beforeSubmitPrompt, afterFileEdit,
afterShellExecution, stop), keeping yours, and lists the file in `.git/info/exclude` so it is never committed; a hooks
file git already tracks is never written (it says so). A nudge then reaches a Cursor conversation at its stop as a
follow-up message. **Disconnect** on a connected session's drawer removes only Rihmasto's hooks (or its server) and
the lane drops to copy only. On *Agent activity*, **Connect all (N projects)** lists, per project and tool, what each
write touches; ticked projects are connected in one signed batch (archived projects are left out); "or one tool at a
time" keeps the single fixes. Ask Rihma: "connect all my agents".

### Pause and resume

A connected Claude Code session can be **paused** from its drawer: its hook stops it at its next tool call, tool
result or prompt, and never at its stop, so there is no loop. The row says *paused by <who> since <when>*.
**Resume** takes the pause away; a session still open is told "Resumed: carry on" at its next prompt (type
`continue` in its window). Only Claude Code has a hook that can stop it: Cursor, Codex, OpenCode and the Antigravity
CLI are refused with why, and Ask Rihma offers the nudge "Stop after this step and wait for me". A folder connected
before the before-a-tool-call hook existed says "cannot be paused until Connect it again". Ask Rihma: "pause the
claude code session", "resume it".

### Resume headless

An ended Claude Code, Codex or OpenCode session can carry on without its window: **Resume headless** shows the exact
command (`claude --resume <id> -p ...`, `codex exec resume <id> ...`, `opencode run --session <id> ...`), takes your
instruction and runs it in the session's own folder through the governed console, as a job you follow on Console.
A session running now, a paused one, a tool not on this computer, a folder elsewhere, Cursor and the Antigravity CLI
are refused with why.

### Re-run

A pipeline record's drawer (an automation's run, a check, CI) has **Re-run**: the same path a click on Automations or
Health takes, with its own persona rules. A release is re-run from Releases, a Rihma role is asked again, a coding
session is resumed: each says so.

### Which tools are read natively

Claude Code, Cursor (its workspace and agent transcripts, with their open to-dos), Codex, OpenCode (its own session
store; a store in a format not read yet is said, never guessed) and the Antigravity CLI (its plan markdown, matched to
the project by the files it links; the binary conversation file is never opened) are read on this computer. Sessions
elsewhere come in by reading on (FR-DEV3) or are reported by the agent itself (FR-DEV4).

### Your agents across projects

*Agent activity* opens with **Your agents across projects**: per project, whether each coding agent hears you,
**Working now**, **Stuck** (the first stuck item said), **Cost today** (Rihma's model runs in dollars; runs with
tokens and no price are not measured, never 0) and **Where** (this computer, or the machine the folder is on).
Ask Rihma: "which projects have agents working now?", "show my agents across projects".
<!-- <<< agent-connect-hooks -->

<!-- >>> cld -->
## Cloud and remote agents

Agents that never run on this computer have their own band, *Cloud and remote agents*: one lane per agent
with a span per pull request, and in *Needs you* "waiting on you" (Open) and "waiting on the agent" (Reply). The
Swarm reads what the last follow kept and never calls GitHub. See [Cloud agents](cloud-agents.md).
<!-- <<< cld -->

<!-- >>> swarmview -->
## Seen whole

The strip's tiles filter the agents, the roster and the lanes are one card with heartbeats and hand-off arrows, the
hand-off graph and the goals, Needs you with batches and standing rules, and a session's flags, tokens, cost and what
it knows: see [The agent swarm seen whole](agent-swarm-more.md). Every agent across projects is on Agent activity:
see [Every agent, across projects](swarm-across-projects.md).
<!-- <<< swarmview -->
<!-- >>> w5-agent-delivery-asks -->
## Hand off into a running session (FR-SWM2-AC-5)

A copied brief waits until someone pastes it. When a coding agent session already works on the project, **Send into
a running session** (in the hand-off dialog, a task's **Hand it to a coding agent**, or a Swarm lane's **Hand off
into this session**) lists that agent's sessions on the project, active first, each with whether it hears you.
Choose one and **Send into this session**: the whole brief is kept beside the project's records, the hand-off is in
the channel and the ledger as *sent into a session*, and a hand-off nudge goes to that session only. Its hook gives
the session the whole brief at its next prompt, tool call or stop; another session of the same tool never gets it.
The same brief into the same session within 10 minutes is refused, naming the first; a session that cannot hear you
cannot be chosen and says what to fix first. Ask Rihma: "hand off T-002 to claude code session 1a2b3c4d" proposes
it; with no session named it lists the running ones to choose from.
`rihmasto agent-delivery sessions <project>` and `rihmasto agent-delivery handoff <project> --to claude-code
--session 1a2b3c4d --task T-002 --person ... --persona ...` do the same.

## After delivered: Seen, Send again, Read the answer, Reply (FR-SWM2-AC-6)

*Did it arrive?* follows a nudge past delivered: **Seen** once its session did something after it (its next tool
call, prompt or stop, named with its time), then **Answered**. A nudge withdrawn, never delivered, or delivered and
not answered for 30 minutes offers **Send again** (to the same session, or another one), which makes a new nudge
marked as repeating the first (a nudge still waiting is withdrawn first). An answered nudge offers **Read the
answer** and **Reply**: your follow-up is threaded under the agent's answer and sent to the session that answered.
Ask Rihma: "send my nudge N-0003 again", "resend it to session 5e6f7a8b", "what did claude answer to N-0003?",
"reply to N-0003: now run the full suite". Each write is signed.

## Agents on other machines

A session on another machine hears you once that machine has Rihmasto's remote hook and a pull token: see
[Nudges on other machines](remote-nudges.md). Its reach then reads **Hears you on its machine**.

## Who holds a task (FR-LND1-AC-10)

Every task on **Tasks** and in its panel says who holds it now, by rule, the newest act winning: Rihma's builder
building it, a coding agent session whose branch, title, prompt or to-do list names it (with **Open its lane**), a
hand-off of it nobody answered yet, or a person who started it; with since when and why, *looks stalled* when its
session ended or its hand-off waits too long, and *nobody holds it* otherwise. A task's panel also shows its
hand-offs step by step, as the Board does, and so does the hand-off's message in the Agent channel. The **Console**
names the task of each run and lists *Who holds what*; a Swarm lane's drawer lists the tasks it holds. Ask Rihma:
"who holds T-003?", "what is Claude Code working on here?", "did the hand-off of T-002 work?".
`rihmasto agent-delivery holders <project>` says the same.
<!-- <<< w5-agent-delivery-asks -->
