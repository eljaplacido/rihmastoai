# Machines, asks between agents, and Test connection

Work rarely happens on one computer. A coding agent runs in a terminal on your laptop, another on a build server, a
working copy sits on a third machine, and when something there needs doing, the usual way is to copy a message, paste
it into the other agent, wait, and copy its answer back. Rihmasto carries that back-and-forth for you: you put the
question to the agent where it runs, Rihmasto delivers it the best way that machine allows, and the answer comes back
into the project's agent channel, beside everything else about the project (FR-XAG1). Wherever something Rihmasto
needs is not reachable, **Test connection** says why, how to fix it on that system, and drafts the ask to the agent
there (FR-RCH1).

## Machines

**Settings › Machines** lists the computers your agents and working copies are on. The list is shared by all
projects. Each machine has:

- a **name** (`laptop`, `build-server`);
- **how it is reached**: `ssh` (an alias your ssh knows, or `user@host`), `https` (an address in front of a
  cockpit or an agent), or **by hand** (nothing connects; asks go by copy and paste);
- its **system** (Windows, Linux or macOS), so a fix is given for that system;
- the **agents** that run there (`claude-code`, `codex`), which asks name;
- the other names it is **also known as** (the ssh host in a repository's address, such as the `build-server` in
  `build-server:tools`), and its **CI runner labels**: the label only its self-hosted runner has (the `build-box`
  in `runs-on: [self-hosted, windows, build-box]`). A label every runner of a kind has (`self-hosted`, `linux`,
  `windows`, `x64`) names no one machine and is refused, as is a name another machine already answers to.

Working alone you keep the list as a developer; in a team, IT keeps it. Every change is signed and recorded in
Rihmasto's own ledger with the machine's name and what changed, never its address.

```
rihmasto machines add laptop --reach ssh --address me@laptop --os windows --agent claude-code \
    --person "Dana Example" --persona developer
rihmasto machines list
rihmasto machines add build-server --reach ssh --address me@build-server --alias builder --label build-box \
    --person "Dana Example" --persona developer
rihmasto machines remove laptop --person "Dana Example" --persona developer
```

Ask Rihma: "which machines do I have?", "add the machine build-server, reached by ssh me@build-server, linux, also
known as builder, runner label build-box", "remove the machine laptop" (each a proposal you confirm).

### Where a project lives

With the machines known, Rihmasto says for every project where it lives (`kernel/project_origin.py`, read only):

- its **folders**: the main source, the working copy it reads and every part, each on this computer or not (a
  part on another computer names its machine); a project adopted from an address is read from Rihmasto's own
  mirror of it;
- its **origin**: a folder cloned from GitHub is followed to GitHub `owner/name`; `build-server:tools` is the
  machine `build-server` over ssh (said as one to add when no machine answers to that name); a folder with no
  remote is said as such. Its **default branch** is read from the origin's HEAD, beside the branch adopted;
- its **CI**: GitHub Actions, GitLab CI, Azure Pipelines, CircleCI, Jenkins or Bitbucket, read from the files; each
  workflow's triggers, jobs, deploy jobs and environments, and the machine a self-hosted runner is on (by its label);
- its **deploy targets**, from infrastructure as code and deployment notes: Terraform (providers, environments,
  modules), AWS CDK, SAM and CloudFormation, Azure Bicep, Pulumi, Dockerfiles and Compose files, Helm and Kustomize,
  platform files and `DEPLOY.md` (examples, test fixtures and archives left out);
- the **agent sessions** that worked in it: the Claude Code session folders whose sessions ran in the main folder or
  any part (matched by the working folder each session records, so two folders with similar names never mix; a
  session started one or two levels above is said as a parent, since it may be about other projects too), and the
  Cursor workspaces opened on them.

What cannot be seen is said with what to do, never guessed: a folder not on this computer, an origin on a machine
not in the list, a self-hosted runner no machine is labelled for.

## Asks to agents

A project's **Agent channel** has **Asks to agents**. An ask is a question to a named agent, optionally on a named
machine, with why you ask and the answer you expect. It is posted in the channel addressed to that agent, signed with
your name, and its state follows it: **waiting**, **delivered**, **answered**, **expired** (after 7 days unless you
set another, at most 30) or **withdrawn**. It reaches the agent one of three ways, and all of them end in the same
thread:

1. **An agent on this machine** reads it over MCP: `rihma_channel_read` lists it under `asked_agents`, and the
   session-start section (`rihmasto ide <project> --section`) shows it under "Questions for you". The agent answers
   with `rihma_channel_post`, `reply_to` the question's id.
2. **An agent on another machine** answers through a **Reply link**: shown once, kept only as its hash, it expires
   (24 hours unless you set another, at most 7 days) and takes one answer. The agent calls two JSON endpoints:

   ```
   curl -s -X POST <cockpit>/x/api/ask    -H 'Content-Type: application/json' -d '{"token": "<token>"}'
   curl -s -X POST <cockpit>/x/api/answer -H 'Content-Type: application/json' \
        -d '{"token": "<token>", "answer": "<the answer>"}'
   ```

   The cockpit listens on this computer only. A reply link reaches it from elsewhere only through the cockpit's one
   trusted https front (`python -m cockpit.server --public-origin https://…`, for example `tailscale serve` or a
   company reverse proxy); without one, the link says it works on this computer only. A wrong, used or expired
   token, a call without a JSON body or from another site is refused, and refused tries are slowed per address.
3. **Always: Copy for the other agent** gives one self-contained message (what to do, why, the answer expected, how
   to answer, the ask's id) to paste into the other agent, and **Paste the answer** files what came back as that
   agent's reply, vouched for by you.

Home's **Waiting on other agents** lists every ask still waiting, oldest first. Ask Rihma answers "what am I waiting on
from other agents?", proposes "ask the agent on laptop to run the tests and tell me what fails", files "the answer to
AK-0002 is …" and withdraws "withdraw AK-0002"; you confirm each, signed.

```
rihmasto asks put <project> --to claude-code --machine laptop --text "Run git status and say the branch" \
    --person "Dana Example" --persona developer
rihmasto asks copy <project> AK-0001 --person ... --persona ...      # the message for the other agent
rihmasto asks answer <project> AK-0001 --text "main, clean" --person ... --persona ...
rihmasto asks link <project> AK-0001 --base https://cockpit.example --person ... --persona ...
rihmasto asks withdraw <project> AK-0001 --person ... --persona ...
rihmasto asks list [--project <project>]
```

The ledger records each ask's id, whom it is to, how it was delivered and who answered, never the words.

## Test connection

Test connection is on each machine in Settings, on a project's **Work in progress** when its working copy cannot be
read here, and as `rihmasto reach <machine|project|https://…|github>`. It tests once and records nothing:

- a machine reached by ssh: `ssh -v -o BatchMode=yes -o ConnectTimeout=… <address> exit`. Batch mode never asks for a
  password, a host key is never accepted for you, and nothing runs on the other side;
- an https address: one GET; GitHub: `gh auth status`; a project: whether its working copy is here and is git.

The verdict says the specific reason: the name does not resolve, no route, refused (nothing listens: no SSH server),
timed out (off, asleep, or a firewall), an unknown host key, the key refused for that user, or the session dropped
after the key was accepted (on Windows, a directory account that gets no session from a key alone). The fix is
given as steps for the machine's system: installing and starting the SSH server, where this machine's public key
goes and the file's permissions (only the public key is read, from `~/.ssh/*.pub`), a local account where a directory
account fails, checking a host key's fingerprint by hand.

When a machine is not reachable, Rihma drafts the ask to its agent with the same steps; **Send to the agent on …**
puts it in the project you pick, and with nothing connected there you copy it over. Nothing is sent without your
Confirm. Ask Rihma: "is the laptop reachable?", "test the connection to build-server", "can you reach github?".

<!-- Per-area blocks (C23): each build area writes only between its own two markers. -->

<!-- >>> mch -->
### Projects on a machine

A project whose work happens on a registered ssh machine is read there, read-only: adopt it from the machine (New project, Another machine) or move its official copy there from its Overview. Settings, Machines names, for every machine, the projects whose official copy it holds and when it was last seen; a machine that holds one cannot be removed until the copy moves. See [Projects on several machines](projects-on-several-machines.md).
<!-- <<< mch -->

<!-- >>> dev -->
### Reading development on a machine (FR-DEV3)

A registered ssh machine can have **reading development** turned on: Rihmasto then runs the probe there over your
own ssh, read-only, and shows its agents' sessions, working copies and IDE windows in Development now. A machine
reached otherwise reports through a relay token or a reading imported by hand. A machine that does not answer says
the reach doctor's verdict, the fix and a drafted ask. See [Development as it happens](development-as-it-happens.md).
<!-- <<< dev -->

<!-- >>> run -->
### A deployment's SSH reader

A followed deployment may read a registered machine over SSH with one fixed, read-only command (`git_head`,
`docker`, `systemd`, `version_file`), added by a developer or IT. When that machine cannot be read, the card
offers the drafted ask to the agent there, sent on your Confirm. See [Following deployments](following-deployments.md).
<!-- <<< run -->

<!-- >>> cld -->
## Asks to cloud agents

A reply to a cloud agent on its pull request is an ask too (to `claude-code-cloud`, `codex-cloud`, ...), with the
output as its source. In a home that is yours alone with `gh` signed in it is delivered by **comment**; otherwise it
waits as delivered by **copy**, with the words to paste. The next follow that sees the agent push or comment again
answers it, via `cloud`. See [Cloud agents](cloud-agents.md).
<!-- <<< cld -->

<!-- >>> ins -->
**Insights from a listed machine.** A folder on a machine of the list can be an insight feed: Rihmasto lists and
fetches its Markdown and JSON files over sftp with your own ssh configuration, read only and bounded. When the
machine refuses the key, the host key is unknown or the read times out, the feed says not read now with the
connection test's verdict, its fix and an ask drafted for that machine's agent. See
[Insights from elsewhere](insights-from-elsewhere.md).
<!-- <<< ins -->

<!-- >>> rev -->
An **agent review** is an ask too: a review or audit handed to an agent, whose answer is a findings report you
decide finding by finding. See [Agent reviews and audits](agent-reviews.md).
<!-- <<< rev -->

<!-- >>> conn -->
## Test connection wherever a connection is typed

Every field that takes a connection has **Test connection** beside it, so a wrong address is found before it is
saved, not when something stops working. One read-only test runs, with a hard time limit, and the answer is one of
three: **Works**, **Needs a fix** (the reason, and the steps for that system) or **Not measured** (why: this computer
is offline, a demo home, no ssh or git here, a machine reached by hand). Not measured is never counted as failed.
Saving is never blocked: after Needs a fix you can still save, and the item reads not reachable until it is tested
again. Changing the value clears the result, so an old result is never shown for a new value.

| Place | Where it is | Kinds | Saved for |
|---|---|---|---|
| `machine.address` | Settings, Machines, Add machine | ssh, https | all projects |
| `adopt.source` | New project, An existing project: Folder or git address | folder, git | all projects |
| `adopt.base_url` | New project, An existing project: Where it runs today | https | this project |
| `watch.upstream` | An adopted project's Watching card, before Set up the watch | its upstream | this project |
| `sources.upstream` | The project's own sources, beside Read again | its upstream | this project |
| `parts.folder` | What this project is made of, Add as a part | folder | this project |
| `roots.folder` | Settings, Folders the cockpit may read | folder | all projects |
| `check.url` | Health's check builder: a probe's URL | https | this project |
| `check.api` | Health's check builder: an API address | https | this project |
| `check.targets` | Health's check builder: targets (host:port) | host:port | this project |
| `check.hosts` | Health's check builder: hosts (host:port) | host:port | this project |
| `check.endpoint` | Health's check builder: an endpoint | host:port | this project |
| `hitl.webhook` | People in the loop, Channels: the provider URL | https | all projects |
| `hitl.link_base` | People in the loop, Channels: where outside links point | https | all projects |

A deployment's saved address keeps Destinations' **Check now**, which already tests it, signed and kept.

What each kind runs, and nothing else:

- **ssh** (`user@host` or an alias): one batch-mode login that runs `exit`, through the one place Rihmasto builds ssh
  commands. An unknown host key fails; nothing is accepted for you, and nothing runs on the other side;
- **https**: one GET; a redirect is not followed (it works, naming only the host it points to), and an API or webhook
  address that answers 401, 403 or 405 works: it asks who is calling;
- **a repository address** (`https://…/app.git`, `git@host:org/app.git`, `host:path`): `git ls-remote --symref --
  <address> HEAD` in an empty temporary folder, with no credential helper, no prompt, a protocol allow-list and no
  redirect. A works result names the default branch. For `host:path` on a machine, the ssh login runs first and git
  only after it works. The host of git over ssh is the one your ssh config gives (`ssh -G`), so an alias that only
  `~/.ssh/config` knows works the same as with the ssh kind;
- **a folder**: through the folder guard first; at Folders, through its allow rules. A folder name may hold spaces. A
  network share (`//host/share`, or the same with backslashes) is not tested: opening it would contact that host and
  offer this computer's Windows sign-in;
- **host:port**: one TCP connect to the address the policy judged. Nothing is sent.

Safety: typed input never becomes an option or a shell (a leading `-`, spaces outside a folder, control characters
and `<transport>::` are refused before anything starts). An address with a user and password, a token, a query or a
fragment is refused and never echoed. A private or loopback address is tested only at a place where it may be saved,
by a persona that may save it there; a cloud metadata address never, nor anything in the IPv4 link-local range
169.254.0.0/16, nor an IPv6 address that carries one (mapped, 6to4, NAT64). ssh and git over ssh use this
computer's keys, so only who may save at that place tests them. Each person has 12 typed tests a minute.

A test writes nothing. **Add the machine** after a test of the same address keeps that test as the machine's last
(Settings, Machines shows "Tested …: works" or "needs a fix", else "not tested yet"), signed and recorded as
`connection_tested`, never with the address.

A project's typed connections, beside what Connections tests itself (its GitHub origin, the machines its code is on),
are on the project's **Integrations and data** under **Also typed for this project**: each with its last test and its
own Test, and **Test all**, four at a time. Each is tested by its id; the value is read on this computer, never sent
from the page.

The same test in every channel:

- Ask Rihma: "test git@github.com:org/app.git", "can you reach me@build-box", "test the upstream", "is where it runs
  up", "test this project's connections", "where can I test a connection". After a working ssh address that is not
  a machine yet, Rihma proposes adding it; after a failing registered machine, the drafted ask. Rihma tests an
  address only when a test word is right next to it ("test …", "can you reach …", "is … reachable"); a source line
  such as `app.py:40`, a part of a path, or an e-mail address (unless you say ssh or reach) is left to the rest of
  Ask Rihma, and nothing leaves this computer;
- the command line: `rihmasto reach VALUE [--kind K] [--place P] [--project PID] [--persona P] [--strict]`,
  `rihmasto reach --all PID` and `rihmasto reach --places`. With `--strict` it exits 0 (works), 3 (needs a fix) or 4
  (not measured); without it 0, and 2 on a refusal. `rihmasto reach <machine>` answers as before;
- MCP: `rihma_test_connection` (a read: nothing is kept) and `rihma_connections` (a project's typed connections; it
  tests nothing).
<!-- <<< conn -->

<!-- >>> w5-agent-delivery-asks -->
## Asks delivered automatically (FR-XAG2)

Copying an ask, or making a reply link for each one, needs a person in the middle. An agent that works somewhere
else for longer (a build server, a GPU machine, a deployed service) can fetch its own asks instead:

1. In a project's **Asks to agents** (or **Settings > Machines** for every project), **Deliver asks automatically**:
   choose the agent, where it works (a machine of the list, or a deployment written `<project>:<environment>`) and
   which projects, then **Give it an inbox**. The inbox token (`xq_...`) is shown once, with the poller's command
   line for that place; only its hash is kept. A developer or IT gives one (IT alone in a team).
2. **Download the poller** (one standard-library Python file, 3.8 or later; or `rihmasto agent-delivery poller`) and
   run it there with the token in the environment, never on the command line:

   ```
   RIHMA_ASK_TOKEN=xq_... python rihma_ask_poller.py --url https://<the cockpit's https front> \
       --token-env RIHMA_ASK_TOKEN --every 60 --drop ./rihma-asks
   ```

   With `--drop` each ask becomes `rihma-asks/<project>__AK-0001.md`; write the answer into `<project>__AK-0001.answer.md` and the poller
   posts it back. With `--run "<agent command>"` each ask is piped to that command and what it prints is the answer
   (you opt in to running it). `--once` does one round.
3. The poller calls the cockpit's intake door (`POST /i/v1/asks`, then `/i/v1/asks/answer`, the token in the
   `X-Rihmasto-Token` header). Each ask is marked **delivered (inbox)** once; the answer is filed in the project's
   channel under the ask, in the agent's name, vouched for by the person who gave the token.

The token list says, per token, the agent and place, **platform-wide, scoped to** its projects, when it last
fetched, how many asks it delivered and answered, and **Revoke**. A token used for a project outside its scope, after
Revoke or past its expiry (30 days unless set, at most 90), or for an ask already answered, is refused with the
reason. The door is reached from another machine only through the cockpit's https front (`--public-origin`), and
only https is spoken (http on the machine's own loopback). An agent whose machine already has a remote hook
([Nudges on other machines](remote-nudges.md)) gets the asks to that machine with its nudges, no poller needed.

Ask Rihma: "deliver asks to claude-code on build-box automatically" proposes the token (you confirm, signed);
"which agents get asks automatically?" lists the tokens and their last fetch; "why hasn't claude-code on build-box
answered AK-0003?" says whether a token covers it, when it last fetched and whether the ask was delivered, with the
next step; "revoke inbox token XQ-1a2b3c" proposes the revoke.

```
rihmasto agent-delivery inbox-issue --agent claude-code --place build-box --project <project> \
    --person "Dana Example" --persona developer
rihmasto agent-delivery inbox-list
rihmasto agent-delivery inbox-revoke XQ-1a2b3c --person ... --persona ...
```

The ledger records `ask_inbox_issued`, `ask_inbox_revoked` and each fetch's counts, never a token or an ask's words.
<!-- <<< w5-agent-delivery-asks -->
