# Live sync alerts and the portfolio

Two read-only views that answer "what is out of sync, where?" and "which project needs attention, and how fresh is
what I know?". Both are the same in the cockpit and in Ask Rihma, by rule, from the records; neither runs anything
until a person confirms.

## The bell: live sync alerts

The bell in the top bar, on every page, lists what is out of sync between the IDE, CI and checks, deploy, people in
the loop and missing viewpoints:

| Kind | An alert when | Severity |
|------|---------------|----------|
| Deploy sync | an environment on the project's delivery plan, or a deployment Rihmasto follows, is failing (its last probe or check failed, an incident is open there, or a newer release failed there) | critical, blocks work |
| Deploy behind code | an environment runs an older release than the project's latest one | warning |
| CI/CD & Health | a check is failing, or CI is found with no checks | as the check says |
| IDE & WIP sync | uncommitted work in progress | warning |
| People in the loop | open asks, the ones that block work apart | as the ask says |
| Missing lens | open decisions missing a viewpoint | warning |

An environment whose health was not measured, one only planned or configured, and a project with no roads give no
alert: not measured is never a failure. The alerts are grouped per project, worst first, then by count, then by
title. The **Project** select names every project with alerts, even when the list shows only its first 30; choosing
one reads its alerts. The kind chips keep one kind. Inside a project the bell shows only that project's alerts.
**Investigate now** reads the project's sync again and records who asked (signed). A row's **Ask Rihma** asks
"Sync alerts for <project>", answered by rule.

### Told, not only shown

The checks ticker compares the alerts every five minutes (the first time five minutes after the cockpit starts) with
those seen last (`ops/sync_alerts_seen.json`, in Rihmasto's own records of the project): a new critical or warning
alert is logged once as `sync_alert_raised`, a gone one once as `sync_alert_cleared`, with ids only (kind, severity,
environment), typed `rihma.sync.alert_raised` and `rihma.sync.alert_cleared` for relay webhooks. Blocker-only: a
**critical** one is also pushed, with one link to its place, to the Teams, Slack and email subscriptions that serve
one of its personas (and the project, when they name projects), and to the Telegram group when IT configured it;
each push is logged `sync_alert_pushed`. A warning is never pushed. While an autopilot run holds the project in its
sandbox, only the subscriptions IT marked as sandbox receivers are told; the others and Telegram are logged `held`,
as the relay holds the project's events. A send that breaks (the network, a broken answer) is logged as failed and
the alert is not raised again next round. Which sinks exist is platform-wide (IT sets them in the relay); which
projects a sink serves is per project.

### Ask Rihma

"What are my sync alerts?", "alerts for Shop", "is Shop in sync?", "what is out of sync?", "which project has the
most alerts?", "show only CI alerts", "is production behind?", "what is failing where?". The answer says the alerts
(per project, worst first), when they were read and the next step (the first critical alert's place), and proposes
Investigate now. Across projects each project's count is over all its alerts, also past the bell list's first 30,
and the projects past it are named too. Asking to set up, log or record an alert is another answer's question, and so
is "is it in sync with origin?" (whether its code is up to date), a coding agent's sync, the Board's or a vault's.

## The portfolio

Home's **Portfolio** widget (on the business and operations lenses by default; add it to any) lists every project you
may see, one row each, worst first: failing, then stale or never scanned, then gaps, then the rest.

- **Activity (14 days)**: the last scan's commits (or files changed) per day, summed over the folders it read, as a
  sparkline; hatched *not measured* when it was never scanned, never zeros.
- **Last scan**: its age in days; *stale* (a warning) when over 7 days old, or when a person acted on the project
  after it (a signed record newer than the scan).
- **Open work**: the scan's cards not done, linked to the Board.
- **Status per area**: the scorecard's own cells, each opening its evidence.

**Scan the N stale projects** scans every stale row: Rihma's scan fix (`status.scan`) takes the projects never
scanned or over a week old, with one signature, and each project stale because a person acted after its scan is
scanned on its own; it writes nothing into their folders. The list view shows the top five. The 7-day rule is
platform-wide; what is shown is each project's own.

Ask Rihma: "which project needs attention first?", "show the portfolio", "which projects are stale?", "how fresh is
what I know?". The answer gives the same rows, worst first, with why, and proposes the scan, signed.

## Routes

- `GET /api/investigate/sync`, `GET /api/projects/<pid>/investigate/sync`: the alerts, with `by_project` (every
  project with alerts, counted before the list is cut).
- `POST /api/projects/<pid>/investigate/sync`: investigate now, signed.
- `GET /api/portfolio?persona=`: the portfolio rows, kept a minute and read again at once after a scan or a signed
  record (`fresh=1` reads it now).

## Deploy, GitHub and database alerts (FR-SYA1)

Beside the IDE, CI and people-in-the-loop alerts, the bell raises three more kinds, each from records Rihmasto
already keeps and each with its own next step beside Open and Ask Rihma:

| Kind | Raised when | Next step |
|---|---|---|
| Deploy | the latest release failed or was rolled back (critical, blocking, only in production); a chosen road is not ready; an incident is open | Open the release, Open the road |
| GitHub | a GitHub connection test failed or its token is refused; the CI check could not read GitHub (info: not measured) | Test connection |
| Database | the latest test of a data connection failed, or the Database check failed | Test connection |

Nothing is raised for what is not set up, and a later passing test or done release clears the alert.
