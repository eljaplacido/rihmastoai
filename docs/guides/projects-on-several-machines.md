# Projects on several machines

The work on a project often happens on another computer than the one Rihmasto runs on: a game developed on a
laptop, a service built on a build server, a model trained on a GPU box. Rihmasto reads such a project **where it
lives**, over ssh and read-only, so its view of the work is the real one and not a stale clone on this computer.
(FR-MCH1, FR-MCH2)

## The official copy

Every adopted project has an **official copy**: the folder where its work really happens. It is either a folder on
this computer, or a folder on a registered machine (`laptop:C:/work/game`, `build-server:/srv/app`,
`gpu-box:~/src/model`). Rihmasto reads the official copy's branches, recent commits and work in progress from there.

The official copy is **per project** (scope: this project). The machines list is **platform-wide**: one list for every
project, kept in Settings, Machines.

Without a record, the official copy is the folder on this computer the project was brought in from.

## Register the machine

Add the computer in **Settings, Machines**, reached by **ssh**: its name (`laptop`), its address (`dana@laptop`), its
system (Windows, Linux or macOS) and the agents on it. See [Machines and asks](machines-and-asks.md). Test connection
says what is missing and the fix for that machine's system.

Rihmasto uses **your own ssh** and your own keys. It never stores a key, never asks for a password and never accepts a
new host key for you: connect once by hand (`ssh dana@laptop`) to check and accept the host key yourself.

## Adopt from a machine

**New project, An existing project, Where is it? Another machine.** Choose the machine, name the folder there
(`C:/work/game` or `~/src/game`) and press **Check**: Rihmasto checks it read-only and shows its branch, head and how
many changes are not committed. Then **Adopt from laptop** fetches its last commit over ssh into Rihmasto's own copy,
runs its tests for a baseline here and records the laptop as where its official copy is. What is not committed there
is counted and left out (commit it there first, or ask the agent there to).

The same from a terminal:

```
rihmasto adopt "Game" --source machine:laptop:C:/work/game --intent maintain --person "Dana Example" --persona developer
```

Ask Rihma: "adopt C:/work/game from laptop", "check /srv/app on build-server". Checking a folder on a machine, and
adopting from one, is a read over ssh with this computer's keys: a developer or IT does it, in the dialog, on the
command line and in Ask Rihma alike, and each check is recorded (`machine_copy_probed`, with the person, the persona,
whether it came from chat and a short hash of the path, never the path); anyone else is told who may.

An ssh address typed as a source (`dana@laptop:C:/work/game`) is refused: register the machine and adopt from it.
A folder inside a repository (not its top), and a snapshot of its working copy or documents only, are refused with
why. Attaching a repository that lives on a machine comes later: adopt it instead.

## What is read, and what is never read

Read from the machine:

- its branches and commits, fetched into Rihmasto's own mirror (fetch-only, never pushed);
- its work in progress: the branch, ahead and behind its remote branch, the files changed by kind and by top-level
  area, generated piles and the nudge to commit (counts and area names only; file names are never kept);
- its own origin (its GitHub repository, say), credentials taken out.

Never read or written: file contents outside git's own transfer, anything outside the folder, keys or passwords.
**Nothing is written on the machine.**

## What runs on the other machine

Only these commands run there, with only the folder substituted (double-quoted, checked first):

```
git -C "<folder>" rev-parse --is-inside-work-tree --show-toplevel
git -C "<folder>" config --get remote.origin.url
git --no-optional-locks -c core.fsmonitor=false -c core.untrackedCache=false -c submodule.recurse=false -C "<folder>" status --porcelain=v2 --branch -z --untracked-files=all --ignore-submodules=all
git upload-pack '<folder>'          (git's own fetch)
```

ssh always runs in batch mode with strict host key checking, a connect limit, no agent or X11 forwarding, and `--`
before the address; these hold even when `GIT_SSH_COMMAND` is set in your environment.

## Offline means not measured

When the machine is off or does not answer, Rihmasto says **not measured**: the reason in words (it does not resolve,
timed out, refused, unknown host key, key refused, git missing there, folder missing there...), when it tried, when the
machine was last seen, and the last reading as of its time. Never failed, never zero, never "no new commits". The
card offers Test connection, the fix for that system and a drafted ask to the agent on the machine, sent only when
you confirm. Several projects on one sleeping machine cost one timeout per poll.

The `official_copy` check passes when the copy was read within its window (24 hours by default), is not measured
when the machine does not answer, and fails only on what it measured: the machine answered and the folder is gone, is
not a git copy, or holds another repository. For a project built in Rihmasto, or adopted from a remote address, it is
not measured: it applies to a project brought in from a folder or a machine.

Every read fetches the machine's branches into a staging place in Rihmasto's own copy first. Only when they share
history with the project's baseline do they become its upstream branches. When the folder there now holds another
repository, the read says so ("the folder holds another repository"), the card shows the fix, and the scans and
checks keep judging the last good branches.

## Read now

The **Official copy** card on the project's Overview has **Read now**: it tests the connection, fetches its branches,
reads what is not committed and records it, showing each step live. Polls read it every few minutes on their own
(one fetch per four minutes, fifteen minutes after a machine did not answer); a page load never runs ssh.

From a terminal: `rihmasto official-copy read <pid> --person "Dana Example" --persona developer`.
Ask Rihma: "read it from the laptop".

## Moving the official copy

**Official copy, Change official copy**: choose the machine (or This computer), name the folder, press **Check it**,
then **Make it official**. A developer or IT moves it, signed. The target is checked read-only first; a machine that
does not answer, or a folder whose history shares nothing with the project's baseline, is refused. The baseline, the
contract, the default branch and every record stay; the previous place is kept in the card's history. The move is
recorded (`official_copy_set`) with the machines, why and who moved it, and only a short hash of each folder's path:
a path can carry an account's name, and the ledger cannot be changed afterwards.

```
rihmasto official-copy set <pid> --machine build-server --path /srv/game --person "Dana Example" --persona developer --why "the work moved"
rihmasto official-copy set <pid> --machine this --path C:/work/game --person "Dana Example" --persona developer
```

Ask Rihma: "make build-server the official copy at /srv/game", "move the official copy back to this computer".

A machine that holds a project's official copy cannot be removed from the list until the copy moves.

## Windows machines

The OpenSSH server for Windows runs commands in its default shell. Rihmasto's commands work with PowerShell and
cmd.exe for reads; git's fetch needs `git` on the PATH of the ssh account. When the folder is owned by another
account, git says the folder is not trusted: add it with `git config --global --add safe.directory C:/work/game` on
that machine, as that account (Rihmasto never trusts every folder for you).

## The watch, Sync and the new-commits trigger

A watch, a person's Sync, the project's own sources and the new-commits trigger of automations all read the official
copy on its machine through the same throttled read: new commits there open "Upstream changed: review". While the
machine does not answer they say not measured, record no failure and send no failure notice, and they resume when it
answers. A person's Sync (the Sync button, Ask Rihma's sync and `rihmasto sync <pid>`) always reads the machine at
once, like Read now; only the watch and the automations share the last read.

## Command line, MCP and Ask Rihma

```
rihmasto official-copy show <pid> [--json]
rihmasto official-copy read <pid> --person P --persona X [--json]
rihmasto official-copy set <pid> --machine NAME|this --path PATH --person P --persona developer [--why TEXT]
rihmasto official-copy probe --machine NAME --path PATH [--json]
rihmasto wip <pid>
```

MCP tools: `rihma_official_copy` (where it lives, its read state, head, branches and work in progress counts),
`rihma_machines` (every machine, what it holds and when it was last seen, never an address) and
`rihma_read_official_copy` (read it now, signed as the server's operator).

Ask Rihma: "which machine is it on?", "where does Game live?", "is the work on the laptop in rihmasto?", "read it from
the laptop", "is it up to date?".

## Who may do what

| What | Who | Scope |
|---|---|---|
| Read the card, Read now | any persona held | this project |
| Check a folder on a machine, adopt from a machine | a developer or IT (this computer's ssh keys are used) | this project |
| Move the official copy | a developer or IT, signed | this project |
| Add, change or remove a machine | the machines list's editors (developer or IT working alone, IT in a team) | platform |
