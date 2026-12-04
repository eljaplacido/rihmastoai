# Following deployments: where it already runs

Many projects already run somewhere Rihmasto did not put them: a website deployed by a GitHub Actions
workflow, a GitHub Pages site, a container on a build server, a service on a machine in the office.
Rihmasto **follows** each such place, read-only: it checks the address answers, reads which commit or
version runs there and since when, says how far that is from the code line, and notices failed deploys.
It never deploys, restarts or changes anything there.

A followed deployment belongs to one project (the view says **This project**). The machines an SSH
reader may use are the platform's list (Settings, **Machines**), the same for every project.

## Follow one

On the project's **Destinations** tab, the **Followed deployments** panel sits under the head:

1. Press **Follow a deployment** (or **Follow this** on one of Rihmasto's suggestions, filled in).
2. Give it a **name** (lower-case, such as `web-prod`), its **environment** (production, staging,
   preview, pages) and, if it has one, the **address** to check it is up. An address on a private
   network (a machine in the office, `localhost`) is followed only when you tick **On a private
   network**: it is then read only from a machine on that network. The rule holds on what a name
   **resolves to** as well: a public-looking name that leads to a loopback, private, link-local or
   cloud metadata address is not read (not measured, with why) unless the deployment is marked
   private, and an IPv4 address written short, octal or hex (`127.1`, `0x7f.0.0.1`) is refused. The
   certificate's expiry is read through the same rule.
3. Add up to four **readers** of which version runs there (**Add a reader**; an address alone is enough,
   and a reader row left on *Choose a reader…* is not saved):

| Reader | Reads | Needs |
|---|---|---|
| GitHub Deployments | the newest deployment to a GitHub environment and its status | your own `gh` sign-in |
| GitHub Actions workflow | the deploy workflow's runs: the last good commit, the failed runs | your own `gh` sign-in |
| GitHub release | the latest (or a named) release and its commit | your own `gh` sign-in |
| GitHub Pages build | the latest Pages build, built or errored | your own `gh` sign-in |
| Version address | a JSON or text address the site serves (`commit`, `sha`, `build.commit`, a version) | nothing |
| A read-only command over SSH | `git_head` (a checkout's commit), `docker` (a container's image and state), `systemd` (a unit's state), `version_file` (a VERSION file) on a registered machine | your own SSH config; a developer or IT adds it |

4. Choose how often it is read (every 15 minutes by default, or only when asked) and **Follow it**.

The repository of a GitHub reader is taken from the project's own origin when you leave it empty.
Rihmasto keeps **no credentials**: GitHub readers use your `gh` sign-in, SSH readers your SSH config
(`BatchMode`, a known host key, no agent forwarding). A reader setting named like a token or a password,
an address with a user and password or a query string, and a value starting with `-` are refused with
what to give instead.

Who may: a developer, IT, operations or the product owner follows and stops following. An SSH reader
runs a command on another machine, so only a developer or IT adds one. Reading needs no approval.

Only a commit hash (7 to 40 hex characters) is ever kept as a deployed commit: a container's revision
label or a version address that says anything else gives no commit, so no such text reaches git, the
record of deploys seen or the ledger. The `docker` reader reads both of a container's log streams; on a
Windows machine it runs `docker logs` inside `cmd /c`, so it works whether that machine's ssh shell is
cmd or Windows PowerShell.

## What each card says

Each followed deployment is a card in the panel and a row in the **Deployed** group of the map:

- its **state**: *Configured* (not read yet), *Healthy*, *Failing* or *Not measured*;
- its **tier** (dev, test, prod) from the environment's name;
- **Up**: the status, how fast, and the days left on its certificate;
- **Runs**: the commit or version, when it was deployed (or first seen), and the reader that said so;
- **drift**: same as the code line, *N behind*, *ahead* or *diverged*, from the project's own copy of the
  code (or GitHub's compare when there is none here);
- the latest **failed deploys** and, for an SSH reader, the number of error lines in the last 24 hours
  with the last three, every secret masked.

**Not measured** is drawn hatched with its reason and the steps to fix it (sign in to `gh`, accept the
machine's host key, the machine is asleep). It never counts as down and opens no incident. When a
machine with an agent cannot be read, **Send to the agent on …** puts the drafted ask, on your Confirm.

**Check now** reads one deployment; **Check all followed** reads every one with live progress. A
machine that did not answer a moment ago is skipped by the scheduled read, but a person's **Check now**
(here, Ask Rihma's Confirm, `rihmasto deployments check` or an agent's signed `rihma_running_check`)
tries it again at once. Destinations' own **Check now** checks the roads and then the followed
deployments, each with its own rights: when the followed part is not yours, it says so in words and
the roads' result stays said.

Under **Followed deployments**, Rihmasto's **suggestions** come from the project's deploy workflows and,
through your `gh` sign-in, its GitHub Pages site and environments. When `gh` is not installed or not
signed in, the strip says so (`gh auth login`) and still offers what the project's own files show;
**Look again** asks GitHub afresh. In **Edit**, clearing the address removes it.
**What changed** lists the commits on the code line not deployed there yet, the feedback fixed in them,
and what the next tier lacks (what is in staging but not in production). **Edit** opens the form;
**Stop following** (asked twice) switches its check off and keeps every past reading.

## Health, incidents and events

Each followed deployment is one Health check, `deployment:<name>`, so its schedule, history and Explain
drawer are Health's. The verdict, by rule:

| Verdict | When | Cause |
|---|---|---|
| Failed | the address does not answer as expected (another status, too slow, a certificate about to end, no answer) | `deploy_down` |
| Failed | the latest deploy failed (the previous version may still answer: the summary says so) | `deploy_failed` |
| Failed, needs a look | further behind the code line than **Fail when behind more than** allows | `deploy_behind` |
| Passed | it answers, or the latest deploy succeeded |  |
| Not measured | this machine is offline, the address is private and not reachable from here, or no reader could read | `deploy_offline_here`, `deploy_private_unreachable`, `deploy_not_read` |

A failure opens one incident (classed *A followed deployment is failing*, with **Open Destinations**)
that the next passing run closes. Becoming failing posts once in the project's agent channel (thread
`deployments`) and is recorded as `destination_failing`; recovering as `destination_recovered`. A new
deploy seen there is `deployment_seen`, which an automation can start on. The ledger names the
deployment, its environment and tier, the readers' kinds and who acted: never the address, the
repository, a path or a log line.

The governance trace's **Running** hop reads the followed deployments: "Running in production since …"
when the deployed commit contains the fix, or "Fixed, not live yet" with the drift. When that cannot be
told (no copy of the code here, or a deployment that gives only a version), the hop is **not measured**
with why, never "not live yet". The scorecard's
**Where it runs, followed** column says each project's state, and a project that follows nothing but
deploys from a workflow gets the fix **Follow where it already runs**.

## Ask Rihma

- "what is deployed where?" (with no project open: every project), "is production up?", "why is
  production failing?", "what changed since the last deploy?", "is my fix live?", "when did production
  last deploy?", "what is in staging but not in production?";
- "follow our deployment" proposes what Rihmasto found (to a persona who may follow; others hear whose
  act it is), "follow the site at https://www.example.org/ as production", "stop following web-prod",
  "check the deployments now". Each proposal is sent, signed, only on your Confirm.

## The command line

```
rihmasto deployments list [<pid>] [--json]
rihmasto deployments show <pid> <name> [--json]
rihmasto deployments follow <pid> <name> --environment production --url https://www.example.org/ \
    --reader gh_actions:workflow=deploy.yml --person "Dana Developer" --persona developer
rihmasto deployments check <pid> [<name>] --person "Dana Developer" --persona developer
rihmasto deployments changes <pid> <name> [--commit <sha>] [--json]
rihmasto deployments suggest <pid> [--json]
rihmasto deployments unfollow <pid> <name> --person "Dana Developer" --persona developer
```

A refusal is one line on standard error and exit code 2.

## For agents (MCP)

`rihma_where_running` (what is deployed where, one project or all), `rihma_running_changes` (what is
not deployed yet, and whether a commit is live there: "is my fix deployed?"), `rihma_running_check`
(read one now, signed as the server's operator) and `rihma_running_follow` (GitHub and version address
readers only: an SSH reader and a private address are added by a person). See [MCP](../mcp.md).

## Files

`<project>/deployments.json` holds the followed deployments; `<project>/ops/deployments_seen.jsonl` the
deploys seen; the readings are the check's results (`<project>/checks/results.json`).
