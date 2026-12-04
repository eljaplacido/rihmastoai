# Connections: what is connected, and what each project needs

**Integrations and data** (Settings, then Connections; or a project's Run tab) is IT's one view of every
connection Rihmasto makes or reads, and of what each of your projects needs connected. It answers two questions
at once: *what is there now*, and *what should be there and is not*, with the fix for each gap.

The owner (2026-11-30): every view populated for every project, with the current state, what is missing, and
where and how to fix it; Rihma proposes and does the setup when you confirm, and never asks you to type in what it
can find out itself.

## What is connected

Every connection is one card, in the same words whatever its kind:

- **Coding agents**: Claude Code connected in a project folder (Rihmasto's hooks in the folder's git-ignored
  `.claude/settings.local.json`, and its `rihma` server in Claude Code's local MCP setting), and Rihmasto's server
  in your own Cursor settings (`~/.cursor/mcp.json`);
- **Machines**: the computers in Rihmasto's machines list, how each is reached, its other names and CI runner
  labels;
- **Code host**: GitHub's command line (signed in on this computer) or a `GITHUB_TOKEN`, which Health's CI check
  and the Square read with; only whether it is set is ever read, never a token;
- the **model endpoints**, **relay channels**, **webhook sources**, **connectors**, **registries**, **roads**,
  **website chats** and a project's declared **data integrations**.

Each card says where it is kept (the file or the variable's name, never a value), **who set it up and when**,
with its ledger record (press the record's id to open it and its trail), its last test, and two buttons:

- **Test** runs one read-only test of that connection: a machine by an ssh login that runs nothing (or one https
  request), GitHub by `gh auth status`, a coding agent by reading its hooks again and asking Claude Code whether
  its server is set, a model endpoint by a tiny prompt to each role that uses it. The result is kept, with the
  failures in a row, and recorded.
- **Disconnect** removes only what Rihmasto wrote: its hooks and server in that folder (every other hook of yours
  stays), its server in Cursor's settings, or a machine from the list. A relay channel, a webhook source or a
  connector is **turned off** by IT through its own rule instead; anything else says where it is changed.

Press a connection's name to see all of it in the side drawer.

**Feedback sources (the Square).** What a person connected on the Square to hear a project's users is a connection
too ([kernel/connect_signals.py](../../kernel/connect_signals.py)): one card per source, collected or stopped, named by
its family and project ("Issue trackers: GitHub issues · Bike shop"), with who connected it and when (its
`signal_source_connected` record), where it is kept (`signal_sources.json SS-<n>`, its collect automation and any
variable a reader needs, by name only), its health from its last read, **Test** (reads it now, as its morning collect
does, recorded with `via: test`) and **Disconnect**, said **Stop collecting**: its automation is paused and what it
collected stays. **Open on the Square** goes to where it was set. A place Rihma found that needs IT first (a Telegram
group, a website form) or has no reader yet is listed as **waiting**, with why and the steps. The webhook sources IT
keeps have their own card, **Webhook sources**, on the platform view: add, bind and remove, signed by IT (the
Square's guide, [Webhook sources](square-and-signals.md#webhook-sources)). Ask Rihma: "which feedback sources are
connected?", "what does the Square collect from?": each on or stopped, who connected it, its last read, Test
proposed for those on.

## What each project needs

The matrix has one row per project and one column per thing it needs:

| Column | Ok when | Otherwise |
| --- | --- | --- |
| Where it lives | its folders are here (or Rihmasto reads its mirror, or Rihmasto builds it in its own home), the machine its code comes from is in the list and answered, and every self-hosted CI runner it uses is on a known machine | **missing**: its code comes from a machine over ssh that is not in the list (fix: *Register the machine*); **not measured**: that machine was never tested (fix: *Test it*); **failing**: it did not answer, with why and the steps; **needs a look**: a CI runner label no machine carries (*This computer runs it*, or *Another machine*); **missing**: an adopted project with no folder recorded (add it as a part on its Overview) |
| Code host | GitHub was reached from this computer | **not measured** (fix: *Test it*), **missing** (no `gh` and no token), **failing** (sign in once with `gh auth login`); a project on GitLab or Bitbucket is said to be not read |
| Models | every role's model answered its last Test | **not measured** (*Test every role*), **failing**, or, for a confidential project, **blocked** roles on a hosted model (*Use my local model for these roles*, which says first that it changes Models setup for every project, then asks you to confirm) |
| Data integrations | each declared data system is bound and approved | **missing**, with what IT approves or binds |

Claude Code and Cursor are the **Agent swarm**'s own columns, shown beside these: whether the sessions there hear
a nudge, with its *Connect it*.

Press a cell for its reason, its evidence and its fix in the drawer. **Needed first** groups the gaps by what fixes
them, the most serious first: *Fix on N projects* applies Rihma's fix to all of them after one confirmation that
lists what is written where. The same fixes are in **Rihma suggests**.

## Audit only, or apply

At the top, choose for every project (or, on a project's view, for that project):

- **Apply** (the default): Rihma offers each fix; nothing happens until you confirm it, signed;
- **Audit only**: Rihma traces what is missing and offers no fix, the Agent swarm's *Connect it* and the one-click
  setups included. The cells say so.

## Models and Runners

**Models** shows, for each role, the preset its endpoint is on (OpenCode Go, Ollama on this machine, a GPU machine on your network...)
and its **last Test**: answered and how fast, failed with the error, tested long ago, never tested, or tested on
another model than it uses now. **Not priced** lists every model whose runs have no price, and fills in what Rihma
can tell from where the model runs:

- served on this machine or your own network: **Mark it local** (no API cost);
- served through a subscription plan (OpenCode Go): **Covered by OpenCode Go** (its tokens priced at zero, and its
  cost said as the plan's, never as free);
- runs that recorded no token counts: said, since no price can measure them; a price set for such a model prices
  its runs from now on, and the model is not offered again;
- any other hosted model: only its input and output price per million tokens, which only you know.

**Runners** lists the machines with their reach, other names, CI runner labels, last test and when each was last
reached, with Test and Remove, and what your projects need from them.

## Ask Rihma

- "What is not connected yet?", "what needs connecting?", "is everything connected?", "which projects cannot reach
  GitHub?" (only the needs a question names)
- "This computer runs the CI runner hh-runner", "use my local model for the blocked roles"
- "Which models are not priced?", "do the models answer?"
- "Who connected Claude Code?", "when was build-box added?"
- "Test GitHub", "disconnect Rihmasto from Claude Code here", "disconnect Cursor"
- "Register the machine" (in a project whose code comes from one), "only audit the connections"

Rihma answers from the same records and proposes the same signed writes as the buttons.

<!-- >>> conn -->
**Also typed for this project.** Under a project's needs, Integrations and data lists what is typed for it that the
inventory above does not test (a non-GitHub upstream, where it runs, its checks' addresses and endpoints, the folders
it is made of), each with its last test and its own Test, and **Test all**, four at a time. Ask Rihma: "test this
project's connections". See [Test connection wherever a connection is
typed](machines-and-asks.md#test-connection-wherever-a-connection-is-typed).
<!-- <<< conn -->

## Your first notification channel

Where alerts go is IT's relay subscription. IT adds the first one from Automations (Set up a notification channel)
or Ask Rihma ("send failure alerts to Slack"), not only with `rihmasto relay subscribe`: Teams, Slack, a webhook or
email, for every project or one, the address only by the name of the environment variable that holds it. Test now
says whether a notice gets through. See [Your first notification
channel](automations.md#your-first-notification-channel).
