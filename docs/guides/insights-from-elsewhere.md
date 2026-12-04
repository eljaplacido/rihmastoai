# Insights from elsewhere: feeds, vetting and the push door

Analyses and improvement ideas are often made outside Rihmasto: another assistant writes notes, a research job
writes a folder of findings, a monitoring system keeps a list of what it noticed. **Insights from elsewhere**
brings them into a project through one generic contract, so that a person can vet each one and turn it into a
change. No tool is required. All a source has to do is write Markdown or JSON.

Open **Insights** for all projects, or a project's **Insights** tab. The card **Insights from elsewhere** sits at
the top. Ask Rihma does the same things in your own words ("what came in from elsewhere?", "import the notes
folder", "file IN-0003 and IN-0004 as questions"). So does the command line: `rihmasto insights-in`.

## The one record shape

An insight is a Markdown file with front matter, a line of a JSON Lines file, or an item of a JSON list:

```markdown
---
title: Cache the price list
kind: idea            # idea, finding, risk, question or note
project: Webshop      # only read by a feed for all projects
source: research-job  # the tool that made it
author: nightly run
id: r-17              # the source's own id: an edit keeps the same item
url: https://example.com/notes/r-17
---
The price list is read from disk on every request; keep it in memory for a minute.
```

```json
{"title": "Retry the order sync", "text": "The sync gives up after one try.", "kind": "finding", "id": "r-18"}
```

Every insight has a text: its body, or a `text`, `body` or `description` field. A key Rihmasto does not know is
dropped and counted. A nested value, a line that is not an object, a line with no text and a file that is not
Markdown, JSON Lines or JSON are skipped, each with why and its line. Secrets in the text are masked before
anything is kept. A link loses any user name and password. The project's ledger records ids and counts only:
never a path, an address or the insight's words.

## Where insights come from

| Kind | What it reads | Who may add it |
|---|---|---|
| **A folder on this machine** | the Markdown and JSON files under it, never written to | anyone who may read that folder in the cockpit |
| **A folder on a listed machine** | the same over ssh: sftp lists and fetches only, with your own ssh configuration | a developer or IT (a per-project use of a registered machine) |
| **A git repository** | one shallow fetch into a fetch-only mirror in Rihmasto's own records, never your checkout | over ssh to a listed machine: a developer or IT; over https to a public host: anyone who may read folders |
| **Another tool's address** | one https GET, no redirect followed; a token named by an environment variable `RIHMA_FEED_<NAME>`, read when the request is made, sent only to the feed's host | the machines list's editors: IT in a team, a developer too when working alone |
| **A tool pushes with a token** | the tool POSTs to the cockpit's intake door, below | the machines list's editors, as above |
| **Pasted** | Markdown or JSON Lines a person pastes | anyone who may file a change |
| **An agent's offer** | one insight a coding agent offers over MCP | the agent, for the MCP server's person |

Each read is bounded: at most 8 MB fetched, 256 KB per file and a timeout. A value you type can never become an
option, a command or another transport. Paths with a quote, a newline, a backslash, `!`, a glob character or a
leading `-` are refused, and so are addresses such as `ext::`, `file://` and `fd::`. An https address that
resolves to a private or link-local address is refused unless it belongs to a listed machine. Rihmasto then
connects to the very address it checked, so a name cannot point somewhere else a moment later, and a git fetch over
https follows no redirect.

An https feed's token comes from an environment variable named `RIHMA_FEED_<NAME>` (for example
`RIHMA_FEED_NOTES`). No other variable can be named, so a feed can never send the cockpit's own secrets (a sign-in
proxy's secret, a GitHub token, a model key) to an outside host. The token goes only to the host the feed was added
for. The feed's line says which variable it sends and to which host.

A feed set up on **Rihmasto's own records** is a feed for all projects. Each of its insights goes to the project
it names. One that names no project, an unknown one or an archived one waits **unrouted** with why, until a
person sends it to a project. In the project, such an item names its feed `_factory:IF-<n>` and is labelled
"(for all projects)", so it is never taken for the project's own `IF-<n>`.

## A source that cannot be read now

When a folder is gone, a machine refuses the key, a host key is unknown, a request times out or `sftp` is not
installed, the source says **not read now** with the verdict of the connection test, how to fix it for that
machine's system, and an ask drafted for that machine's agent that you can send. The previous read's time and
counts stay. Nothing is counted as zero, and the daily read's outcome is **not measured**, never failed.

Each feed that reads a source is read once a day by its own automation, `collect_insights` (Automations shows
it). **Read now** reads it at once. **Stop** pauses the automation and keeps the items. Adding the same source again
resumes the same feed.

## Vetting

Every insight arrives **unvetted**. Rihmasto de-duplicates it first:

- the same content read again adds nothing;
- an edit at the source updates the item in place while it is unvetted, or marks it **changed since accepted**;
- the same content from a second feed is one item that names both feeds;
- something already dismissed stays dismissed, wherever it comes from again;
- a re-worded twin of an item, or of an open change card, is marked **likely duplicate of** it.

Tick the items and use the bar that appears:

- **Accept as changes** files each as a change card through the same path as any filed change. Its text starts
  `[insight IN-… via IF-…]` and names its source, and it is triaged by rule. IT's acceptance is an
  infrastructure change.
- **Accept as questions** files each as a question.
- **Dismiss** takes a reason (not now, duplicate, wrong project, not true, other) and an optional note.

A project keeps at most 5 000 insights. Dismissed ones fall out first. When the rest fill it, a read keeps what
fits and says how many it did not keep, and a push (429), a paste or an agent's offer is refused with that reason,
until a person vets what is there.

An accepted item shows its card's present state. **Decide what matters** shows one row per feed with unvetted
insights. Each row gives the count, the oldest wait and Rihma's proposal to dismiss the likely duplicates. Nothing
is held while insights wait.

## The push door

A tool on another machine (a research job, a CI step) can push insights to the cockpit's one intake door:

1. Add a source of kind **A tool pushes with a token**, then **Make a token**. The token starts with `xi_` and is
   shown **once**. Only its hash is kept. It is scoped to one project and one feed, expires (90 days by default)
   and can be revoked at once. Stopping the feed revokes its tokens.
2. The tool POSTs JSON (one insight or a list of up to 100) or Markdown with front matter:

```sh
curl -X POST https://cockpit.example.com/i/v1/insights \
  -H "X-Rihmasto-Token: $RIHMA_INSIGHT_TOKEN" -H "Content-Type: application/json" \
  --data '[{"title": "Cache the price list", "text": "Keep it in memory for a minute.", "id": "r-17"}]'
```

The answer is `202` with the new, updated, duplicate and refused counts, each refusal by its index. A POST to
`/i/v1/insights/status` lists that feed's items with their state and card. The token travels only in
`X-Rihmasto-Token`. An `Authorization` header is ignored. The door refuses a wrong or missing token (401), a
revoked or expired one, a stopped feed's one, a foreign Origin or the change module turned off (403), a body over
64 KB (413), form data (415), more than 100 items (400), more than 30 requests a minute (429) and a GET (405).
Nothing is written on a refusal. To receive pushes from another machine, start the cockpit with
`--public-origin`.

## Coding agents over MCP

Rihma's MCP server adds two tools. `rihma_insights_in` reads what came in: titles, states and attribution. It
returns the body only of an item a person accepted, never of an unvetted or dismissed one. `rihma_insight_offer` files one insight, unvetted, through the project's agent
feed, signed as the agent for the server's person. It is refused where the change module is off and after 30
offers per agent per hour. No MCP tool accepts, dismisses or routes. A person vets. See [MCP](../mcp.md).

## The command line

```sh
rihmasto insights-in list <pid>                       # counts, sources and items (--json)
rihmasto insights-in feeds <pid>
rihmasto insights-in add <pid> --kind folder --path ./notes --person "Dana" --persona developer
rihmasto insights-in read <pid> IF-1 --person "Dana" --persona developer
rihmasto insights-in import <pid> --file insight.md --person "Dana" --persona developer
rihmasto insights-in accept <pid> IN-0001 IN-0002 --as change --person "Dana" --persona business_owner
rihmasto insights-in dismiss <pid> IN-0003 --reason duplicate --person "Dana" --persona developer
rihmasto insights-in route IN-0004 --to <pid> --person "Dana" --persona developer
rihmasto insights-in token <pid> IF-3 --person "Ilkka" --persona it      # shown once
rihmasto insights-in revoke <pid> IF-3 XI-… --person "Ilkka" --persona it
rihmasto insights-in stop <pid> IF-1 --person "Dana" --persona developer
```

`_factory` in place of a project id means the feeds for all projects. Every write is signed. A refusal is one
line and exit code 2. With the change module turned off the writes are refused, and the reads still work.

## See also

- [Insights](insights.md): the figures, the lenses and now vs should.
- [Machines and asks](machines-and-asks.md): the machines list, Test connection and asks to another agent.
- [Access](access.md): who may do what.
