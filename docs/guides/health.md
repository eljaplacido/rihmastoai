# Health by cause: what a failure means, whether it is real, and its fix

A red check that does not say what it means is noise. Health (FR-CHK1) now says, for every check of every
project that is not passing (FR-HLT1):

- **what it means**, in plain words;
- **whether it is real**: a *real failure* (something in the project is broken), a value that *needs a look*
  (a person decides), a *setup gap* (Rihmasto could not measure it yet: a link, a folder, a tool; nothing in
  the project is known to be wrong) or *judged not real* (a test fixture, a documentation example);
- **how far it reaches**: the GitHub repository and the projects that share it, where the hits sit (tests,
  docs, CI, config, source), a confidential project;
- **the fix**: what to do, and a button when Rihma can do it for you on one confirmation.

## The Health page

- **The headline** splits the factory by realness, for example *1 real failure · 2 values need a look · 20 setup
  gaps (18 Rihma can fix) · 78 secret hits judged not secret*. Each tile jumps to its causes.
- **What is really broken** lists only the real failures, each linking to its Explain.
- **Causes, worst first** groups every project's problems by cause: a bar for how many projects it reaches, what
  it means, its fix, a button per fix (**Apply to N** signs once for every project it fits; each project is
  still checked on its own and any can be left out), **Ask Rihma**, and the projects it reaches with an
  **Explain** each. Projects that are copies of one GitHub repository are said once, and their hits counted once.
- **The Health map** shows every project against the checks its kind of project should have, one cell per
  check: ok (with how many hits were judged), failing, needs a look, not measured (hatched, with why) or missing
  (dashed). Press a cell for its Explain. The same is shown as a table under it.

## A project's Health tab

The **now against what it should have** strip shows the project's checks as tiles; each check below carries its
cause line and an **Explain** button. A link such as `#/p/<project>/checks?explain=secrets` opens Explain on
that check, which is what Ask Rihma's "Take me there" uses.

## Explain

The drawer shows what it means and what to do, how far it reaches, and how the check ran (when, by whom, where,
the folder, the repository it read). For the secret scan it shows every hit by file with the rule's reason, a
bar of real / needs a look / judged by rule / marked by a person, and two buttons: **Mark ticked as fixtures**
(a reason is required and kept) and **Confirm ticked real** (which keeps the value in front of people until it
is rotated). A mark covers only the lines found now: a value added to the file later is judged again. The
Assessment page reads the same marks (`assessments/marks.json`, ledger `assessment_secret_marked`), so the two
pages always agree. For the tests it shows where they run now and what the project's own CI states. For CI it
lists the runs it read.

## What the scan read

The secret scan's Explain also shows **What the scan read**: how many files of how many it read, as a meter, and
the rule in words: a scan that read 95% of the files or more gives a verdict and names every file it skipped;
less is *not measured* (cause `scan_partial`), never passed and never failed for what it did not read. A real or
look hit still fails at any coverage. The skipped files are listed grouped by folder, the folder with the most
first, each with why (binary, does not parse, too large, nested too deeply, a folder that could not be listed); a
part's files are named with the part. Up to 200 are kept with the total. Ask Rihma answers "which files did the
scan skip?", "why is the secret scan not measured?" and "how much did the scan read?" from the same record,
by rule, and proposes running the scan again (signed). The 95% rule is platform-wide; what a project's scan
skipped is its own.

## How hits are judged

By rule, on the hit's own line: a red-team fixture's canary marker in the test suite, AWS's documented example
key, a password for a database on the same machine in tests, docs, CI or config, a placeholder address in tests or
docs, a secret detector's own test file, a credentials file inside the test suite, an obviously fake value, a
URL path, documentation. A real-shaped key in source code always stays *needs a look*: only a person demotes it.
The scan fails only when a hit is real or needs a look; every judged hit is kept whole in
`checks/hits/secrets.json`, with the scanner's masked evidence, never the value.

## CI, tests and dependencies

- **CI** is read from the GitHub repository behind the project: its folder is followed to its own origin, so a
  local copy of a GitHub repository reads GitHub's runs. An ssh origin or a folder with no remote is *not
  measured* saying why (name the repository as `owner/name` in the check's settings). The runs read are kept on
  the result, where Automations and the agent swarm read them.
- **Tests** that could not be collected ran no test, so they are *not measured*, never failed: *tests run from
  the wrong folder* (the project's own package sits in a nested folder; Rihma maps the project's own runner from
  its CI) or *tests need packages not installed here*.
- **The dependency audit** reads each package folder up to three levels down, not only the repository's root.

## Incidents

A setup gap or judged noise opens no incident: it is on the cause board with its fix. A real failure still opens
one, and the check breaking (a Rihmasto bug) still does.

## Ask Rihma

- "Why is the secret scan failing?", "Is that real?", "What does this mean?" on a project: each problem's cause,
  meaning and fix, the fix proposed, and Take me there opens Explain.
- "Is anything real or just noise?", "Fix my health" across your projects: the headline, the top causes and
  Health's fixes proposed to apply.
- "Mark settings.py as a fixture because it is a course demo key", or "mark settings.py real": the mark proposed
  for you to confirm (a fixture needs a reason).

Who may: a mark is given by a developer, IT, compliance, operations or a product owner; a fix runs each
project's own route with that route's rights.

<!-- Per-area blocks (C23): each build area writes only between its own two markers. -->

<!-- >>> run -->
### Followed deployments

Each followed deployment is a check of kind `deployment` (`deployment:<name>`): **Is each deployment up and
current?** Its causes are `deploy_down`, `deploy_failed` and `deploy_behind` (real) and `deploy_offline_here`,
`deploy_private_unreachable`, `deploy_not_read` and `deploy_not_followed` (setup gaps: no incident). See
[Following deployments](following-deployments.md).
<!-- <<< run -->

<!-- >>> conn -->
**Test an address before you enable a check.** In the check builder, a URL, an API address, targets, hosts and an
endpoint each have **Test connection** beside them: one read-only GET or TCP connect that says Works, Needs a fix or
Not measured. See [Test connection wherever a connection is typed](machines-and-asks.md#test-connection-wherever-a-connection-is-typed).
<!-- <<< conn -->

<!-- >>> health -->
### Acting from Health

- **Confirm real starts a rotation.** Confirming a secret-scan hit real (on Health's Explain or the Assessment)
  files one change card per file: *Rotate the password or key found in `<file>` (lines ...)*, naming the file,
  its lines and the scanner's rule, never the value. A second confirmation points at the same open card. Explain's
  **Rotations** lists each card; it reads *rotated* once the card is decided and a scan finds no value on those
  lines. Ledger: `secret_rotation_started`.
- **Leave a path out of the secret scan, with why.** On the secret scan's Explain, **Left out of the scan** takes a
  file or folder and a reason; each folder of **What the scan read** has **Leave this folder out**. A developer,
  IT, compliance, operations or a product owner does it, signed. The next scan does not read it and its evidence
  says *left out of the scan: `<path>` (by `<person>` as `<persona>` on `<day>`: `<why>`)*, so nothing is hidden
  silently; **Read it again** revokes it. The whole tree, `..` and absolute paths are refused. Kept in the
  project's `checks/secret_excludes.json`; ledger `secret_scan_excluded`, `secret_scan_exclusion_revoked`,
  `check_folder_excluded`, `check_folder_included`. Per project.
- **Read CI from the right repository.** When no GitHub repository is followed from the project's folder, the CI
  check's Explain lists the repositories the signed-in GitHub command line sees that have the project's name
  (its organisations' too; archived ones skipped). One exact match is proposed (**Read CI from owner/name**),
  several are listed and never guessed, and one can be typed as `owner/name`. The check is enabled again with it
  (its schedule kept), signed, recorded as `check_repo_set`, and runs once. Health's fixes offer the match too.
  Nothing about the account is kept on disk: the list is held in memory for a few minutes.
- **Imported test results reach Health.** Importing a results file produced on another machine (the project's own
  sources, Import results, or `rihmasto sources import`) records it on the tests check (turning one on to read
  imported results when none is), with the machine and when it was produced. A scheduled run never writes a local
  *not measured* over it. Results older than 14 days are *not measured* (cause `tests_imported_stale`), never
  failed.
- **Open in IDE.** Each file in Explain has **Open in VS Code** (or Cursor, chosen once on this computer, kept in
  this browser only), opening the file at its line from your own folder. A file not on this machine has no link.
- **Health over 30 days.** A project's Health tab charts each day's checks: passed, failing for real, to look at,
  and not measured (hatched: never counted as failed or zero), each check carrying its last result until it runs
  again; the events that moved it (a check turned on or off, a secret marked, a path left out, a rotation, an
  incident, a batch) each link their ledger record; **Target met: n of m** counts the checks suggested for the
  project's kind (a game includes licences; knowledge and tooling only the secret scan) that pass now. Press a
  day to explain its worst check. The Health map shows each project's real problems as a sparkline.
- **Run checks as one job.** **Run all checks now** and **Enable & run recommended** on a project, **Run again (N)**
  on a cause's row, and **Run every failing check again** or **Run every project's checks** on the Health page
  each start one batch (`POST /api/checks/run`), followed inline and on **Jobs** item by item, where Stop is. A
  project the signer may not run is that item failed with why, and the others run. One `checks_batch_ran` record
  ends it on Rihmasto's ledger.
- **Hand a failure to a coding agent.** A failing check's Explain has **Hand to a coding agent**: the hand-off
  brief gains the check's own section (the failing check, why it fails, where as `file:lines` with the rule's
  reason, the fix, how to verify) and the ledger's `agent_handoff` names the check. A passing check is refused.
  In a terminal: `rihmasto handoff <project> --check secrets`.

Ask Rihma, by rule: "leave tests/fixtures out of the secret scan because they hold made-up keys", "what is left
out of the secret scan?", "stop excluding tests/fixtures", "which secrets are being rotated?", "why is CI not
measured?", "read CI from acme/shop", "CI of all projects", "is Health using my imported results?", "leave vendor
out of the secrets check because ...", "open app/settings.py:3 in VS Code", "how has health changed this month?",
"is it getting better?", "run the failing checks again", "run all checks on Shop", "re-run CI on every project",
"how is the check run going?" and "hand the secrets failure to Claude Code". Each proposes the same signed request
its control sends, or says why it cannot.
<!-- <<< health -->
