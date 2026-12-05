# Cloud agents: what agents did away from this computer, and whose turn it is

Some agents never run on your computer: the GitHub Copilot coding agent, Codex in the cloud, Claude Code on the
web, Devin, dependency bots, a scheduled agent in CI. What they leave behind is on the code host: a pull request, a
pushed branch, a commit. Open a project, then **Agents → Cloud agents** (`#/p/<project>/cloud`). It answers three
questions for the project: what did the agents do, what state is each output in, and whose turn is it.

## What you see

- **The head**: the next step in one sentence, **Read now**, **Follow every 15 minutes** (shown only while no
  automation follows the project; it shows the automation first and sets it up when you confirm) and **Ask Rihma**.
- **Key figures**: outputs in the window, how many wait on you, how many wait on the agent, how many failed CI, how
  many were merged. A figure that needs GitHub and could not be read says *not measured* (hover it for the reason),
  never 0. Each figure jumps to its list.
- **Needs you**: the outputs whose turn is yours (a review, a merge), then those whose CI failed, each with **Open
  on GitHub**, **Reply** and **Seen** (Seen marks the output's record reviewed, as on the Review).
- **Outputs**: one row per pull request, pushed branch or commit, newest first, with:
  - the agent and **why Rihmasto thinks it is that agent** (the rule that matched: a bot account, a trailer such
    as `Co-Authored-By: Claude`, a session link in a commit or a pull request, a label, a branch prefix, or an
    identity you declared), and whether that is *certain* or *(inferred)*;
  - its state in one word: draft, CI running, CI failed, waits for your review, changes requested, approved,
    merged, closed, pushed, committed;
  - whose turn it is (yours or the agent's) and a link to the pull request on GitHub (opens a new tab).
  A commit of a pull request is folded into that pull request. A person's own commits are never listed.
- **Can't see**: what could not be read, each with its reason and the fix (install the GitHub CLI; `gh auth login`
  on this machine, then **Test connection: GitHub**, which tests and shows the verdict in place; **Sync now** for a
  project whose copy is behind; a GitLab origin, whose merge requests are not read yet; a project not on this
  computer). Branches that look like an agent's but matched no rule offer **Declare an identity**. Commits and
  branches are still read from git, "as of the last fetch". When pull requests could not be read this comes first
  and the view never says "no agent output"; a project with no repository Rihmasto can read says so, with Test
  connection.
- **Who counts as an agent**: the shipped rules, the identities declared for this project and those declared for
  all projects, each saying its scope. You can declare your own and say a shipped one is not an agent here.

Click a row to open its drawer: what it is, its CI and review, its trail (what was recorded, what was posted in the
agent channel, the replies you sent), **Seen**, **Ask Rihma** and **Reply to the agent**.

## How Rihmasto reads it

- **Git**: from the project's working copy (or mirror) only, from the refs already fetched (`refs/remotes/origin/*`).
  Read now fetches first, bounded in time.
- **GitHub**: through your own `gh`, as you, read-only: prompts off, no token from Rihmasto's environment, every
  call bounded in time, the repository passed as one `--repo=owner/name` argument and every value after `--`. A
  value from an answer that does not look plain (a branch named like an option, a number that is not a number) is
  dropped and counted under Can't see.
- Titles are masked before they are shown or kept; bodies and comments are never kept; the ledger holds ids (the
  pull request's number, the commit), the agent, the rule, the state and the signer, never a title, an email, a
  GitHub login or an address: the pull request's link is rebuilt from the repository and its number.

## People in the loop

- **Read now** (or the automation **Follow the cloud agents**, every 15 minutes) records what is new or changed:
  `cloud_output_seen`, `cloud_output_changed`. Nothing changed, nothing recorded.
- **Agent channel**: one post when an output is new or whose turn changes, naming the agent, the pull request, the
  state and the turn. An `@` in a title mentions nobody.
- **Review**: *From agents* lists the period's outputs and, first, every output still waiting on a person. **Seen**
  records that you looked.
- **Swarm**: a band *Cloud and remote agents* with a lane per agent, and in *Needs you*: "waiting on you" (Open)
  and "waiting on the agent" (Reply).
- **Agent activity** (`#/agents`): what waits on you from every project's cloud agents, read from what the last
  follow kept, and who counts as an agent for all projects. A project whose last follow could not read GitHub says
  *not measured* with the reason, never 0. Each follow refreshes what it keeps of every output (title, last commit,
  last comment), so the Review and the Swarm never read a stale one.

## Reply to the agent

On a pull request, **Reply to the agent** says first where your words go:

- **A home that is yours alone, with `gh` signed in**: posted as a comment on the pull request, as you, through
  stdin (never on a command line). It is filed as an ask to the agent (for example `claude-code-cloud`), delivered
  by comment, and the output turns to the agent's turn at once. When the agent pushes or comments again, the next
  follow answers the ask. "Yours alone" means solo mode, no IT access file, one person in the team and, when the
  home was set up with a name, you are that person.
- **A team, IT's access file, another person, or `gh` signed out**: nothing is sent: Rihmasto never comments under
  the GitHub sign-in of the computer it runs on for someone else. The ask waits as *delivered (copy)* with your
  words and the pull request's address to paste yourself; its reply link answers it like any other ask.

## Who counts as an agent

Declare a login, label, trailer, branch prefix, session link or workflow as an agent, **for this project** or **for
all projects**. The developer and IT personas (and the AI architect and operations) keep these rules; a product owner
asking is told who may. Saying a shipped rule is "not an agent here" (for example dependabot) is per project.

## Ask Rihma

Answered by rule from the same view, the next step first:

- "what did the cloud agents do on Webshop today?", "which agent PRs wait for my review?"
- "is CI green on PR 14?" (a number not in the last 7 days is said so, never another pull request), "why don't I
  see the cloud agents?"
- With no project open, across every project.

Each write is one proposal you confirm, signed: "treat the label ai-generated as an agent here", "treat nightly-bot
as an agent for all projects", "follow the cloud agents every 15 minutes", "read the cloud agents now", "tell the
agent on PR 12 to add tests".

## Command line and MCP

```
rihmasto cloud list <project> [--window 24h|7d|30d]
rihmasto cloud waiting
rihmasto cloud show <project> <output>
rihmasto cloud follow <project> --person NAME --persona developer
rihmasto cloud identities [<project>]
rihmasto cloud declare [<project>] [--platform] --name N --login L --person NAME --persona developer
rihmasto cloud forget [<project>] [--platform] --name N --person NAME --persona developer
rihmasto cloud ignore <project> --name dependabot [--off] --person NAME --persona developer
rihmasto cloud reply <project> <output> --text "..." [--draft] --person NAME --persona developer
```

A refusal is one line and exit code 2. Over MCP: `rihma_cloud_outputs`, `rihma_cloud_waiting` (reads) and
`rihma_cloud_follow` (a write, refused where the route would be). No MCP tool comments on a pull request.

## Routes

`GET /api/projects/<id>/cloud`, `.../cloud/output?id=`, `.../cloud/identities`, `.../cloud/reply-preview?output=`,
`GET /api/cloud`; `POST .../cloud/follow`, `.../cloud/identities`, `.../cloud/identities/remove`,
`.../cloud/identities/ignore`, `.../cloud/reply`. Reads need no approval; writes are signed with a person and a
persona and recorded in the ledger.
