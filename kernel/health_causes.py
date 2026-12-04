"""Why a check is red or grey, in words a person can act on (FR-HLT1, FB-0016): each result's cause, what it
means, whether it is real, how far it reaches and the one fix.

The owner (FB-0016): Health listed failing checks, such as secret scans, without saying what they mean, whether
they are real, or how to fix them. Every recorded result is given a **cause** here, by rule from the result
itself (its verdict, its summary, its evidence and the cause a check names): a CI run that failed on GitHub, a
GitHub repository Rihmasto did not know, tests started from the wrong folder, a secret-scan hit judged a fixture.
Each cause has:

- ``title`` and ``means``: what happened, in plain words;
- ``realness``: ``real`` (a real failure: something in the project is broken), ``look`` (a person decides: a value
  that may be a real key), ``setup`` (Rihmasto could not measure it yet: a link, a folder, a tool; nothing in the
  project is known to be wrong) or ``noise`` (judged not a problem: a fixture, an example);
- ``fix``: what to do, and ``fix_kind`` when Rihma can do it on a confirmation (kernel/health_fixes.py);
- ``platform``: true when it is Rihmasto's own gap, not the project's.

``classify(project, row)`` names a result's cause (kernel/checks/store.py ``cause_of`` calls it on every run, so the
row and its ledger record carry it). ``project_rows`` reads a project's checks with their causes and the kinds its
target lacks; ``board`` groups every project's causes, worst first, with the projects each reaches (projects that
share one GitHub repository said once); ``headline`` says it in one line. Reading only.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

REALNESS = ("real", "look", "setup", "noise")
REALNESS_WORDS = {"real": "real failure", "look": "needs a look", "setup": "setup gap", "noise": "judged not real"}
TONE = {"real": "critical", "look": "warning", "setup": "nm", "noise": "good"}


@dataclass(frozen=True)
class Cause:
    """One reason a check is red or grey."""

    id: str
    title: str
    means: str
    realness: str
    fix: str
    fix_kind: str | None = None
    platform: bool = False

    def public(self) -> dict[str, Any]:
        return asdict(self) | {"realness_said": REALNESS_WORDS[self.realness], "tone": TONE[self.realness]}


_C = Cause
CAUSES: dict[str, Cause] = {c.id: c for c in (
    _C("ci_failing", "The automatic checks on GitHub are failing", "The latest run of the project's own automatic "
       "checks on its main line failed: a change accepted there is broken, or the checks themselves are.", "real",
       "Open the failing run on GitHub, or hand it to a coding agent with the run's evidence; run the check again once "
       "it is fixed."),
    _C("ci_repo_unknown", "Automatic checks not read: the GitHub project was not known",
       "Rihmasto reads a local copy of the project, so it did not know where on GitHub its automatic checks run. "
       "Nothing is known to be wrong with them.", "setup",
       "Rihma follows the project's folder to where it came from on GitHub and reads the checks there; when it is not "
       "on GitHub, name it (owner/name) in the check's settings.", "ci_read", True),
    _C("ci_no_access", "Automatic checks not read: no way to reach GitHub here",
       "Neither a GitHub token nor a signed-in GitHub CLI (gh) is available on this computer, or GitHub refused.",
       "setup", "Sign in the GitHub CLI on this computer (gh auth login), or set a token, then run the check again."),
    _C("ci_no_runs", "No finished run of the automatic checks", "GitHub has no finished run of the project's "
       "automatic checks on its main line: it may have none set up yet.", "setup",
       "Set up automatic checks for the project on GitHub, or turn this check off."),
    _C("secrets_real", "A saved password or key, confirmed real", "A person confirmed a value saved in the "
       "project's code is a real password or key.", "real", "Follow its rotation change, filed when it was confirmed "
       "real (Explain names it): replace it at its provider, take it out of the file, and remove it from the code's "
       "history."),
    _C("secrets_look", "A value that may be a real key", "The secret scan found values with no sign of being a "
       "fixture or an example: a person decides whether each is real.", "look",
       "Open the files: mark each a fixture (with why), or confirm it real, which starts its rotation."),
    _C("secrets_unjudged", "Secret hits counted before each was weighed", "This scan ran before Rihmasto weighed "
       "each hit, so test samples, documentation examples and local values were all counted as leaks.", "setup",
       "Run the secret scan again: each hit is judged by rule, and only values that may be real stay.",
       "secrets_rejudge", True),
    _C("secrets_noise", "Secret hits found not to be secrets", "Every hit is a test sample, a documentation example or "
       "a local development value, judged by rule or marked by a person.", "noise",
       "Nothing to do; the judged hits stay listed, and a mark can be revoked."),
    _C("scan_partial", "The secret scan skipped files", "Some files were too large or unreadable, so too few were "
       "checked to say pass or fail.", "setup", "Exclude the folders of large generated files from the scan, or "
                                             "ask IT to raise the size limit."),
    _C("tests_failing", "Tests fail", "The project's own tests ran and some failed.", "real",
       "Read the failing tests in the evidence and fix them, or hand them to a coding agent."),
    _C("tests_wrong_folder", "Tests run from the wrong folder", "The tests could not load the project's own "
       "code because they were started in the project's top folder, not in the folder its own automatic checks use. "
       "No test ran, so nothing is known to fail.", "setup",
       "Run the tests the way the project's own automatic checks do (their folder and command).",
       "use_project_runner"),
    _C("tests_missing_deps", "Tests need packages not installed here", "The tests could not be collected because a "
       "package they need is not installed on this computer. No test ran.", "setup",
       "Install the project's packages in the console, run the tests on the machine where they are installed, or "
       "import results from there."),
    _C("tests_imported_stale", "Imported test results are too old", "The latest test results were produced on "
       "another machine more than 14 days ago, so they no longer say how the code stands now.", "setup",
       "Import a newer results file, or run the tests here."),
    _C("tests_none_found", "No test command known", "No test command is stated and none was found by rule.", "setup",
       "Map the project's own test runner (its folder and command)."),
    _C("tests_none_ran", "No test ran", "The test command ran but collected no test.", "setup",
       "Check the test command and its folder; map the project's own runner."),
    _C("deps_vulnerable", "Dependencies with known vulnerabilities", "The check of the parts it uses found known "
       "vulnerabilities in packages the project uses.", "real",
       "Upgrade the packages named in the evidence, or record an accepted risk."),
    _C("deps_no_manifest", "No list of the parts it uses found", "No list of packages was found in the project or its "
       "package folders, so the audit had nothing to read.", "setup",
       "Add a lockfile, or disable the dependency audit for this project."),
    _C("tool_missing", "A tool the check needs is not installed", "The check's tool (pip-audit, npm, cargo-audit or "
       "osv-scanner) is not installed on this computer; Rihmasto installs nothing.", "setup",
       "Ask IT to install the tool named in the summary, then run the check again."),
    _C("no_code", "No code yet", "The project has no code attached, so there is nothing to check.", "setup",
       "Attach the project's code, or turn its checks off until it has code."),
    _C("not_run", "Enabled, never run", "The check is on but has not run yet.", "setup",
       "Run it now; it then runs on its schedule.", "run_never"),
    _C("target_gap", "A check its kind of project should have is off", "This kind of project should have this "
       "check, and it is not enabled.", "setup", "Enable it; it runs on its suggested schedule.", "enable"),
    _C("check_broke", "The check itself broke", "Rihmasto's own check failed while measuring: a Rihmasto bug, not "
       "the project's.", "setup", "Open its incident on Incidents and report it.", None, True),
    _C("failing", "The check failed", "The check itself says it failed; read its evidence.", "real",
       "Read the evidence, fix what it names, run the check again."),
    _C("not_measured", "The check could not measure", "The check could not say pass or fail; its summary says why.",
       "setup", "Do what the summary says, then run the check again."),
)}
CAUSES.update({r[0]: _C(r[0], r[1], r[2], r[3], r[4], r[5])   # a followed deployment's causes (FR-DPL2)
               for r in __import__("kernel.deploy_causes", fromlist=["ROWS"]).ROWS})
# The causes that open no incident: setup gaps and judged noise live on Health's cause board with their fix. The
# check breaking is Rihmasto's own bug, and a check that could not measure for a reason no rule names is unknown:
# both still open one.
SETUP = frozenset(c for c, v in CAUSES.items() if v.realness in ("setup", "noise")
                  and c not in ("check_broke", "not_measured"))


# -- naming a result's cause --------------------------------------------------------------------------------

# (kind or "*", verdict or "*", words in the summary or evidence, cause), first match wins
RULES: tuple[tuple[str, str, tuple[str, ...], str], ...] = (
    ("*", "*", ("itself broke",), "check_broke"),
    ("*", "not measured", ("has no code yet",), "no_code"),
    ("ci", "not measured", ("gh could not say", "repository is not known", "does not know which github"),
     "ci_repo_unknown"),
    ("ci", "not measured", ("not installed", "is not set", "could not be reached", "api answered"), "ci_no_access"),
    ("ci", "not measured", ("no finished run",), "ci_no_runs"),
    ("ci", "failed", (), "ci_failing"),
    ("secrets", "not measured", ("files checked",), "scan_partial"),
    ("tests", "not measured", ("no test command was found",), "tests_none_found"),
    ("tests", "not measured", ("no test ran (exit 5)",), "tests_none_ran"),
    ("dependencies", "not measured", ("no dependency manifest",), "deps_no_manifest"),
    ("dependencies", "not measured", ("is not installed",), "tool_missing"),
    ("dependencies", "failed", (), "deps_vulnerable"),
    ("*", "failed", (), "failing"),
    ("*", "not measured", (), "not_measured"),
)


def _kind(row: dict[str, Any]) -> str:
    return str(row.get("kind") or str(row.get("check") or "").split(":")[0])


def _text(row: dict[str, Any]) -> str:
    return (str(row.get("summary") or "") + "\n" + "\n".join(str(e) for e in row.get("evidence") or [])).lower()


def _tests_cause(project: Any, text: str) -> str | None:
    """A tests run where no test ran because collecting them failed: the wrong folder when the project's own CI
    or instructions state another folder or command, or a person mapped a runner in a folder of its own since;
    else packages missing here."""
    if "during collection" not in text:
        return None
    if "no module named" in text:
        from kernel import runner_record

        try:
            mapped = runner_record.chosen(project, runs="here") or {}
            if runner_record.proposal(project) or any(r.get("cwd") for r in mapped.get("roots") or []):
                return "tests_wrong_folder"
        except (AttributeError, OSError, ValueError, KeyError):    # a run's record read without its project
            pass
    return "tests_missing_deps"


def classify(project: Any, row: dict[str, Any]) -> str | None:
    """The cause of one recorded result, or None for a pass with nothing judged."""
    if row.get("cause") in CAUSES:
        return str(row["cause"])
    kind, verdict, text = _kind(row), str(row.get("verdict") or ""), _text(row)
    if verdict == "passed":
        return None
    special = _special(project, kind, verdict, text, row)
    if special:
        return special
    return next((cause for k, v, words, cause in RULES if k in ("*", kind) and v in ("*", verdict)
                 and (not words or any(w in text for w in words))), None)


def _special(project: Any, kind: str, verdict: str, text: str, row: dict[str, Any]) -> str | None:
    """A failed secret scan counted before hits were judged, or tests that never ran: causes the table cannot say."""
    if verdict != "failed":
        return None
    if kind == "secrets" and not row.get("judged"):
        return "secrets_unjudged"
    return _tests_cause(project, text) if kind == "tests" else None


def of(cause_id: str | None) -> Cause | None:
    return CAUSES.get(str(cause_id)) if cause_id else None


# A run's outcome by its cause's realness: one verdict for Health, incidents, run lanes, Swarm and Ask (SW-health-1)
OUTCOME = {"real": "failed", "look": "look", "setup": "not_measured", "noise": "ok"}


def run_outcome(row: dict[str, Any], project: Any = None) -> str | None:
    """How one check run ended, as Health reads it: ``failed`` only for a real failure; ``look`` when a person
    decides (a value that may be a real key), ``not_measured`` for a setup gap, ``ok`` for a pass or judged noise.
    ``row`` is a ``check_ran`` payload or a kept result; None when it carries no verdict."""
    verdict = str(row.get("verdict") or "").lower()
    if verdict in ("passed", "pass", "ok"):
        return "ok"
    if verdict not in ("failed", "fail", "not measured", "not_measured"):
        return None
    try:
        cause = of(classify(project, row))
    except (AttributeError, LookupError, OSError, TypeError, ValueError):
        cause = None
    if cause is None:
        return "failed" if verdict.startswith("fail") else "not_measured"
    return OUTCOME[cause.realness]


# -- a project's checks with their causes ----------------------------------------------------------------------

def _row_state(cause: Cause | None, verdict: str | None) -> str:
    """The scorecard state (kernel/scorecard.py) of a check from its cause."""
    if verdict is None:
        return "not_measured"
    if cause is not None and cause.realness == "noise":
        return "ok"
    if cause is None:
        return "ok" if verdict == "passed" else "not_measured"
    return {"real": "failing", "look": "look", "setup": "not_measured"}[cause.realness]


def check_row(project: Any, key: str, entry: dict[str, Any]) -> dict[str, Any]:
    """One enabled check: its last result, its cause and what that cause means, and its state."""
    from kernel.checks import store as cstore

    kind = str(entry.get("kind") or key.split(":")[0])
    last = rows[-1] if (rows := cstore.results(project, key, 1)) else None
    paused = entry.get("paused") or None         # a paused check keeps its last result and cause, said paused
    if last is None:
        return {"check": key, "kind": kind, "last": None, "verdict": None, "judged": None, "paused": paused,
                "cause": CAUSES["not_run"].public(), "state": "not_measured"}
    cause_id = classify(project, {"kind": kind, "check": key, **last})
    judged = last.get("judged") if isinstance(last.get("judged"), dict) else None
    if kind == "secrets" and judged:
        cause_id, judged = _marked_since(project, last, cause_id, judged)
    cause = of(cause_id)
    return {"check": key, "kind": kind, "last": last, "verdict": last.get("verdict"), "paused": paused,
            "cause": cause.public() if cause else None, "state": _row_state(cause, last.get("verdict")),
            "judged": judged}


def _marked_since(project: Any, last: dict[str, Any], cause_id: str | None,
                  judged: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
    """A secret scan's cause and tally with the marks people gave since it ran (one shared reader of the hits)."""
    from kernel.checks import secret_hits

    now = secret_hits.read(project)
    if not now["hits"]:
        return cause_id, judged
    t = now["tally"]
    if t["real"] or t["look"]:
        return ("secrets_real" if t["real"] else "secrets_look"), t
    return ("secrets_noise" if last.get("verdict") == "failed" else cause_id), t


def has_code(project: Any) -> bool:
    """Whether the project has code to check: an attached repository, or Rihmasto's own repository of it."""
    return bool((project.meta.get("attached") or {}).get("repo")) or project.path("repo.git").is_dir()


def project_rows(project: Any) -> list[dict[str, Any]]:
    """Every enabled check with its cause, then each kind the project's target lacks (a gap). A project with no code
    has no gaps (nothing could run); with no check either, it has one row: no code yet."""
    from kernel.checks import store as cstore
    from kernel.checks.recommend import for_project

    on = cstore.enabled(project)
    rows = [check_row(project, key, entry) for key, entry in sorted(on.items())]
    if not has_code(project):      # nothing could run: no gaps to fill; with no check either, one row says so
        return rows or [{"check": "code", "kind": "code", "last": None, "verdict": None, "judged": None,
                         "cause": CAUSES["no_code"].public(), "state": "not_measured"}]
    for kind in for_project(project, on)["missing"]:
        rows.append({"check": kind, "kind": kind, "last": None, "verdict": None, "judged": None,
                     "cause": CAUSES["target_gap"].public(), "state": "gap"})
    return rows


# -- across projects -------------------------------------------------------------------------------------------

def _said(row: dict[str, Any]) -> str:
    if row["state"] == "gap":
        return f"{row['kind']} is not enabled"
    last = row.get("last") or {}
    return str(last.get("summary") or "enabled, not run yet")[:240]


def _member(project: Any, row: dict[str, Any]) -> dict[str, Any]:
    last = row.get("last") or {}
    from kernel.scorecard import href

    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "check": row["check"],
            "said": _said(row), "repo": last.get("repo"), "at": last.get("at"), "judged": row.get("judged"),
            "href": href(project.pid, "checks", explain=row["check"])}


def board(factory: Any) -> list[dict[str, Any]]:
    """Every project's causes, grouped: worst realness first, then the most projects. Each group says the projects
    it reaches and the GitHub repositories shared by several of them (one repository, counted once)."""
    groups: dict[str, dict[str, Any]] = {}
    for project in factory.projects():
        if project.pid.startswith("_"):
            continue
        for row in project_rows(project):
            cause = row.get("cause")
            if not cause or (row["state"] == "ok" and cause["realness"] != "noise"):
                continue
            g = groups.setdefault(cause["id"], {"cause": cause, "members": []})
            g["members"].append(_member(project, row))
    out = []
    for g in groups.values():
        repos: dict[str, list[str]] = {}
        for m in g["members"]:
            if m["repo"]:
                repos.setdefault(m["repo"], []).append(m["project"])
        out.append(g["cause"] | {"projects": g["members"], "count": len({m["project"] for m in g["members"]}),
                                 "shared": {r: ps for r, ps in repos.items() if len(ps) > 1},
                                 "hits": _hits(g["members"])})
    return sorted(out, key=lambda g: (REALNESS.index(g["realness"]), -g["count"], g["id"]))


def _hits(members: list[dict[str, Any]]) -> dict[str, int]:
    """The secret hits of a group, each repository's counted once (three copies of one repository: one set). Real
    and look count distinct values (a line repeated in each copy of a part is one value, as the scan says it);
    ``repeats`` is how many more hits those values have in copies, there only when some do."""
    seen: set[str] = set()
    total, raw = {"real": 0, "look": 0, "noise": 0}, 0
    for m in members:
        j = m.get("judged") or {}
        key = m.get("repo") or m["project"]
        if not j or key in seen:
            continue
        seen.add(key)
        total["noise"] += int(j.get("noise") or 0)
        for k in ("real", "look"):
            total[k] += int(j.get(f"{k}_distinct", j.get(k)) or 0)
            raw += int(j.get(k) or 0)
    repeats = raw - total["real"] - total["look"]
    return total | ({"repeats": repeats} if repeats > 0 else {})


def headline(groups: list[dict[str, Any]]) -> dict[str, Any]:
    """The factory's health in one line, split by realness: what is real, what needs a look, what is setup Rihma
    can fix and how many hits were judged not secret."""
    n = {r: sum(g["count"] for g in groups if g["realness"] == r) for r in REALNESS}
    look = sum(g["hits"]["look"] for g in groups if g["id"] == "secrets_look") or n["look"]
    fixable = sum(g["count"] for g in groups if g["realness"] == "setup" and g.get("fix_kind"))
    noise = sum(g["hits"]["noise"] for g in groups)
    said = [_count(n["real"], "real failure", "real failures"),
            _count(look, "value needs a look", "values need a look"),
            _count(n["setup"], "setup gap", "setup gaps") + (f" ({fixable} Rihma can fix)" if fixable else ""),
            _count(noise, "secret hit judged not secret", "secret hits judged not secret")]
    parts = [p for p, k in zip(said, (n["real"], look, n["setup"], noise), strict=True) if k]
    line = " · ".join(parts) if parts else "nothing is red or grey: every enabled check measured and passing"
    return {"line": line, "real": n["real"], "look": look, "setup": n["setup"], "fixable": fixable, "noise": noise}


def _count(n: int, one: str, many: str) -> str:
    """'1 real failure', '2 real failures'."""
    return " ".join((str(n), many if n != 1 else one))


__all__ = ["CAUSES", "Cause", "OUTCOME", "REALNESS", "REALNESS_WORDS", "SETUP", "board", "check_row", "classify",
           "has_code", "headline", "of", "project_rows", "run_outcome"]
