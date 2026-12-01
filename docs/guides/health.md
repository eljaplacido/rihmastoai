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
