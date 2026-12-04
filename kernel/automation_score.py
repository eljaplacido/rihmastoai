"""Automations' scorecard and Rihma's ranked suggestions (FR-AUM1, on kernel/scorecard.py and kernel/fixes.py): does
each project run by itself what it should, and what would Rihma set up next?

The columns are the jobs a project wants done without anyone remembering to (``JOBS``): watch its new commits, run
its tests on each commit, run its tests on a schedule, scan for secrets, read its own CI, re-read it for alignment
when it changes, make a failure reach a person, and summarise its week, and, for a project whose release runs in
production (or that has Health's probe check), probe its production (that column shows only when some project has
production, and reads not applicable on the others). Each cell says what covers the job now:

- an automation (kernel/automations.py): ok, failing, not measured (it said done and measured nothing) or paused,
  from its last run; set and waiting for its first trigger reads ok, "set, waiting", never "never ran";
- a Health check (secret scan, its own CI, scheduled tests): the state **Health** gives it, with Health's own fix
  (kernel/health_causes.py, kernel/health_fixes.py): Health owns the checks, their causes and their fixes, and this
  area never proposes a second fix for them;
- else **suggested**, with the suggestion that would cover it (kernel/automation_suggest.py, its evidence rules in
  kernel/automation_suggest_more.py), **unavailable** with why (it needs something first), **missing**, or **not
  applicable** with why (no repository, no checks...). A suggestion a person dismissed reads not applicable, with
  who dismissed it.

The fixes (``provide``, the ``automations`` area of Rihma suggests) are those suggestions, one fix per suggestion
across every project it fits, ranked by evidence: P1 when a check fails for a real reason and no automation tells
anyone (a real failing streak, or the CI check failing with nothing to tell of it), P2 when the project's records
show the gap matters now (commits nothing watches, production unprobed), P3 otherwise (a weekly summary and the
local model alert always). Each is applied with ``accept_suggestion`` on each project, signed once, through Rihma
suggests, the coverage drawer or Ask Rihma, and dismissed everywhere with ``dismiss_suggestion``
(kernel/fixes_dismiss.py). Groups of related projects (kernel/project_groups.py) join the same list. Reading only.
"""

from __future__ import annotations

import dataclasses
import re
from typing import Any

from kernel import fixes as kfixes
from kernel.alignment_suggest import plural as _plural
from kernel.scorecard import Cell, Column, Provider, href

AREA = "automations"
PERSONAS = ("business_owner", "product_owner", "developer", "it", "operations")
JOBS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("watch", "Watch new changes","new commits become a summary in Review and the timeline", PERSONAS),
    ("tests_on_commit", "Tests on each change","its own tests run when new commits land", ("developer", "it")),
    ("scheduled_tests", "Scheduled tests", "its tests run on a schedule even when nothing is pushed",
     ("developer", "operations")),
    ("secret_scan", "Secret scan", "passwords and keys left in its code are looked for daily (Health's check)",
     ("it", "developer")),
    ("own_ci", "Its own automatic checks read","the project's own automatic checks are read (Health's CI check)",
     ("developer", "it")),
    ("alignment", "Alignment on change", "its specs and tests are re-read when it changes", ("product_owner",)),
    ("failure_to_person", "A failure reaches a person", "a failed check or gate is told to someone", PERSONAS),
    ("weekly_summary", "Weekly summary", "its activity by area is summarised every week", ("business_owner",
                                                                                          "product_owner")),
    ("production_probe", "Production probed", "its production is probed on a schedule, and a failing probe opens an "
     "incident", ("operations", "it", "business_owner")),
)
# Which suggestion covers which job (kernel/automation_suggest.py and _more ids).
SUGGESTS = {"watch_commits": "watch", "tests_on_commit": "tests_on_commit", "game_nightly": "scheduled_tests",
            "ml_weekly_eval": "scheduled_tests", "align_on_change": "alignment", "check_failed": "failure_to_person",
            "failing_streak": "failure_to_person", "weekly_summary": "weekly_summary",
            "probe_production": "production_probe", "harness_nightly": "scheduled_tests",
            "ci_failed_notify": "failure_to_person"}
FAILURE_EVENTS = {"check_ran", "check_ran_failed", "check_failed", "gate_failed", "probe_failed", "release_failed",
                  "watch_check_failed", "characterised", "destination_failing"}
TELLS = {"notify", "signal", "change"}
_HEALTH_KIND = {"secret_scan": "secrets", "own_ci": "ci", "scheduled_tests": "tests", "production_probe": "probe"}
RELEASED = {"promoted", "release_done", "delivered"}     # a release reached production: a probe may follow it
PROBE = "production_probe"


def probed(project: Any) -> bool:
    """Whether the project's production is a job here: a release of it runs in production, or Health's probe check
    is on it."""
    from kernel.checks import store as cstore

    try:
        if any(k.split(":")[0] == "probe" for k in cstore.enabled(project)):
            return True
        return bool(scan(project)["facts"].get("production"))
    except (OSError, ValueError, KeyError):
        return False


def columns(project: Any) -> list[Column]:
    if project.pid.startswith("_"):
        return []
    return [Column(k, label, why, personas) for k, label, why, personas in JOBS if k != PROBE or probed(project)]


def _tests(x: dict[str, Any]) -> bool:
    return x["kind"] == "command" or (x["kind"] == "run_check" and x.get("check") == "tests")


# Which automation does each job: (its trigger kind, or None for any) and a test of its action and trigger.
COVERS: dict[str, tuple[str | None, Any]] = {
    "watch": ("repo", lambda t, x: x["kind"] == "watch" and x.get("what", "commits") == "commits"),
    "tests_on_commit": ("repo", lambda t, x: _tests(x)),
    "scheduled_tests": ("schedule", lambda t, x: _tests(x)),
    "alignment": (None, lambda t, x: x["kind"] == "align_scan"),
    "failure_to_person": ("event", lambda t, x: x["kind"] in TELLS
                          and bool(set(t.get("types") or []) & FAILURE_EVENTS)),
    "weekly_summary": ("schedule", lambda t, x: x["kind"] == "ask"
                       or (x["kind"] == "watch" and x.get("what") == "areas")),
    PROBE: (None, lambda t, x: x["kind"] == "probe" and x.get("environment") in (None, "", "production")
            and (t["kind"] == "schedule" or (t["kind"] == "event" and bool(set(t.get("types") or []) & RELEASED)))),
}


def _covers(job: str, a: dict[str, Any]) -> bool:
    trigger, test = COVERS.get(job, ("-", None))
    return test is not None and trigger in (None, a["trigger"]["kind"]) and bool(test(a["trigger"], a["action"]))


def _automation_cell(project: Any, found: list[dict[str, Any]]) -> Cell:
    from kernel import automation_map as amap
    from kernel import automations_run as arun

    rows = [(a, amap.automation_health(a, arun.state_of(project.factory, a["id"]).get("last"))) for a in found]
    rank = ("failing", "not_measured", "paused", "waiting", "ok")
    a, health = min(rows, key=lambda r: rank.index(r[1]))
    state = {"failing": "failing", "not_measured": "not_measured", "paused": "paused"}.get(health, "ok")
    more = f" +{len(found) - 1}" if len(found) > 1 else ""
    label = a["id"] + more + (", waiting" if health == "waiting" else "")
    last = arun.state_of(project.factory, a["id"]).get("last") or {}
    why = {"waiting": f"{a['id']} ({a['name']}) is set and waits for its trigger",
           "paused": f"{a['id']} is paused: {a.get('paused_why')}",
           "not_measured": f"{a['id']} ran and measured nothing: {last.get('detail') or last.get('verdict')}",
           "failing": f"{a['id']} failed its last run: {last.get('detail') or last.get('outcome')}"}.get(
        health, f"{a['id']} ({a['name']}) covers it; its last run was {last.get('outcome')}")
    return Cell(state, label=label, why=why, evidence_href=href(project.pid, "automations", item=a["id"]))


def _health_cell(project: Any, job: str, ctx: dict[str, Any]) -> Cell | None:
    """The cell of a job Health's check does: Health's state and Health's fix, or None when the check is off."""
    kind = _HEALTH_KIND[job]
    row = next((r for r in ctx["health_rows"] if r["kind"] == kind), None)
    if row is None:
        return None
    from kernel import health_fixes

    fix = health_fixes.fix_for(project, row, ctx["health_fixes"])
    cause = row.get("cause") or {}
    state = row["state"] if row["state"] != "gap" else "gap"
    if state == "gap":
        return Cell("gap", label="off", why="Health: this kind of project should check this, and it is off",
                    evidence_href=href(project.pid, "checks"), fix=fix)
    last = row.get("last") or {}
    why = (f"Health: {cause.get('title')}. {cause.get('fix') or ''}" if cause else
           f"Health's {row['check']} check: {str(last.get('summary') or 'passed')[:200]}")
    label = {"ok": "ok", "failing": "failing", "look": "needs a look", "not_measured": "not measured"}.get(state, state)
    return Cell(state, label=label, why=why, evidence_href=href(project.pid, "checks"), fix=fix)


def _suggested(project: Any, job: str, ctx: dict[str, Any]) -> Cell | None:
    for s in ctx["suggestions"]:
        if SUGGESTS.get(s["id"]) != job:
            continue
        if s["state"] == "offered":
            ci = _push_ci(project) if job == "tests_on_commit" else 0
            more = (f" (its {_plural(ci, 'CI workflow')} start on a push and may run its tests on GitHub; Rihmasto "
                    "reads none of their results until Health's CI check is on)") if ci else ""
            return Cell("suggested", label="suggested", why=f"Rihma suggests: {s['label']}: {s['reason']}{more}",
                        evidence_href=href(project.pid, "automations"), fix=f"automations.{s['id']}")
        if s["state"] == "unavailable":
            return Cell("unavailable", why=f"{s['label']}: {s.get('why')}",
                        evidence_href=href(project.pid, "automations"))
        if s["state"] == "dismissed":
            by = s.get("dismissed") or {}
            return Cell("na", why=f"{s['label']}: dismissed by {by.get('by', 'someone')} on "
                                  f"{str(by.get('at') or '')[:10]}: not wanted here")
    return None


NOT_APPLICABLE = {
    "watch": "no repository of its own to watch", "tests_on_commit": "no repository, or no test command known yet",
    "scheduled_tests": "no repository with tests to run", "secret_scan": "no code attached to scan",
    "own_ci": "no CI workflow found in its folders", "alignment": "its repository has no specs or tests of its own "
    "to re-read", "failure_to_person": "nothing checks it on a schedule yet, so nothing can fail",
    "weekly_summary": "too little history yet to summarise", PROBE: "nothing of it runs in production yet"}


def _partly(project: Any, job: str, found: list[dict[str, Any]], ctx: dict[str, Any]) -> Cell | None:
    """A failure reaches a person only for some checks: every notifier is guarded to one check (the CI-failed
    notifier tells of ``ci`` alone), and other checks run with no one told of them. Not ok: what would cover them is
    suggested, or it needs a look."""
    from kernel.automation_suggest_family import only_check

    only = {only_check(a) for a in found}
    if job != "failure_to_person" or not found or None in only:
        return None
    untold = [k for k in ctx["facts"].get("checks") or [] if k not in only]
    if not untold:
        return None
    said = (f"only the {', '.join(sorted(str(o) for o in only))} check is told now ({', '.join(a['id'] for a in found)}); a "
            f"failure of {', '.join(untold)} reaches no one")
    got = _suggested(project, job, ctx)
    if got is not None and got.state == "suggested":
        return dataclasses.replace(got, label="partly", why=f"{said}. {got.why}")
    return Cell("look", label="partly", why=said, evidence_href=href(project.pid, "automations"))


def _cell(project: Any, job: str, ctx: dict[str, Any]) -> Cell:
    found = [a for a in ctx["automations"] if _covers(job, a)]
    partly = _partly(project, job, found, ctx)
    if partly is not None:
        return partly
    if found:
        return _automation_cell(project, found)
    if job in _HEALTH_KIND:
        got = _health_cell(project, job, ctx)
        if got is not None:
            return got
    got = _suggested(project, job, ctx)
    if got is not None:
        return got
    return _uncovered(project, job, ctx)


def _uncovered(project: Any, job: str, ctx: dict[str, Any]) -> Cell:
    """A job nothing covers and nothing is suggested for: missing, unavailable with what it needs, or n/a with why."""
    facts = ctx["facts"]
    if job == "own_ci" and ctx["ci_files"]:
        return Cell("gap", count=ctx["ci_files"], label=f"{ctx['ci_files']} not read",
                    why=f"its folders hold {_plural(ctx['ci_files'], 'workflow')} of automatic checks on GitHub, and "
                        "Health does not read their results: turn that check on on Health",
                    evidence_href=href(project.pid, "checks"))
    if job == "tests_on_commit" and facts.get("repository") and not facts.get("tests"):
        return Cell("unavailable", label="no test command",
                    why="its repository states no test command Rihmasto knows: map the project's own test runner on "
                        "Health, then Rihma suggests running it on each change",
                    evidence_href=href(project.pid, "checks"))
    if job == "watch" and facts.get("repository"):
        return Cell("na", why="watching new commits is for an adopted project; an attached repository's new work is "
                              "judged by its gate (Rihma suggests a nightly gate where it fits)")
    return Cell("na", why=NOT_APPLICABLE[job])


def context(project: Any) -> dict[str, Any]:
    """What the cells read once per project: the automations reaching it, Health's rows and fixes, the
    suggestions, and its CI files."""
    from kernel import automation_map as amap
    from kernel import automations as au
    from kernel import health_causes as hc
    from kernel import health_fixes

    autos = [a for a in au.automations(project.factory) if au.in_scope(project, a["scope"])]
    got = scan(project)
    return {"automations": autos, "health_rows": hc.project_rows(project),
            "health_fixes": health_fixes.provide(project.factory, project), "suggestions": got["suggestions"],
            "facts": got["facts"], "ci_files": len(amap.project_items(project)["ci"])}


# The words every reader knows, for the few a business owner would meet unexplained (cockpit/static/words.js JARGON):
# the cells and the fixes are read by every persona, as Health's are.
PLAIN = ((r"\brepositories\b", "code bases"), (r"\brepository\b", "code"), (r"\b1 commit\(s\)", "1 change"),
         (r"\bcommit\(s\)", "changes"), (r"\bcommits\b", "changes"), (r"\bcommit\b", "change"),
         (r"\bgates\b", "checks"), (r"\bthe gate\b", "its check"), (r"\bgate\b", "check"),
         (r"\bCI workflows\b", "workflows of automatic checks"), (r"\bCI workflow\b", "workflow of automatic checks"),
         (r"\bCI\b", "automatic checks"))


def plain(text: str) -> str:
    """A sentence in words every reader knows: changes for commits, code for a repository, checks for the gate."""
    for pattern, word in PLAIN:
        text = re.sub(pattern, word, text)
    return text


def _probed_anywhere(factory: Any) -> bool:
    return any(probed(p) for p in factory.projects() if not p.pid.startswith("_") and not p.meta.get("archived"))


def cells(project: Any) -> dict[str, Cell]:
    ctx = context(project)
    out = {k: _cell(project, k, ctx) for k, _, _, _ in JOBS if k != PROBE}
    if probed(project):
        out[PROBE] = _cell(project, PROBE, ctx)
    elif _probed_anywhere(project.factory):      # the column shows for another project: here it does not apply
        out[PROBE] = Cell("na", why=NOT_APPLICABLE[PROBE])
    return {k: dataclasses.replace(c, why=plain(c.why), label=plain(c.label)) for k, c in out.items()}


PROVIDER = Provider(area=AREA, title="Automations", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "automations"), personas=PERSONAS)


# -- the suggestions, ranked by evidence ----------------------------------------------------------------------

_scans: dict[tuple[str, ...], dict[str, Any]] = {}


def _stamp(path: Any) -> str:
    try:
        return str(path.stat().st_mtime_ns) + ":" + str(path.stat().st_size)
    except OSError:
        return "-"


def scan(project: Any) -> dict[str, Any]:
    """The project's suggestions (kernel/automation_suggest.py ``scan``), read again only when its records or the
    automations changed."""
    from kernel import automation_suggest

    factory = project.factory
    key = (str(factory.home), project.pid, _stamp(factory.home / "automations" / "automations.json"),
           _stamp(project.path("ledger.jsonl")), _stamp(project.path(automation_suggest.FILE)),
           _stamp(project.path("checks", "results.json")))
    if key not in _scans:
        if len(_scans) > 200:
            _scans.clear()
        _scans[key] = automation_suggest.scan(factory, project.pid)
    return _scans[key]


def _real_failures(project: Any) -> int:
    """How many of its checks fail for a real reason, as Health judges them (a setup gap is Health's, not a
    failure to tell anyone about)."""
    from kernel import health_causes as hc

    return sum(1 for r in hc.project_rows(project) if r["state"] == "failing")


def _push_ci(project: Any) -> int:
    """How many of the project's CI workflows start on a push or a pull request (they may run its tests there)."""
    from kernel import automation_map as amap

    try:
        return sum(1 for w in amap.project_items(project)["ci"] if w["trigger"]["kind"] == "push_pr")
    except (OSError, ValueError, KeyError):
        return 0


def _failing_run(project: Any, facts: dict[str, Any]) -> tuple[str, int]:
    """The check failing for a real reason with the most failed runs in a row, and that count."""
    real = {k: v["runs"] for k, v in (facts.get("streaks") or {}).items() if v.get("real")}
    if real:
        return max(real.items(), key=lambda kv: kv[1])
    from kernel import health_causes as hc
    from kernel.checks import store as cstore

    row = next((r for r in hc.project_rows(project) if r["state"] == "failing"), None)
    if row is None:
        return "a", 0
    n = 0
    for r in reversed(cstore.results(project, row["check"], 10)):
        if r.get("verdict") != "failed":
            break
        n += 1
    return row["check"], max(n, 1)


def _nobody_told(project: Any, check: str | None) -> bool:
    """No automation reaching the project tells anyone of this check's failure: one guarded to another check (the
    CI-failed notifier tells of ``ci`` alone) does not count."""
    from kernel import automations as au
    from kernel.automation_suggest_family import only_check

    return not any(au.in_scope(project, a["scope"]) and a.get("state") == "active" and _covers("failure_to_person", a)
                   and only_check(a) in (None, check) for a in au.automations(project.factory))


def _urgent(project: Any, s: dict[str, Any], facts: dict[str, Any]) -> tuple[str, str] | None:
    """P1: a check fails for a real reason and no automation tells anyone; or the CI check fails, untold."""
    from kernel.automation_suggest_family import ci_key

    title = facts.get("title") or project.pid
    if s["id"] in ("check_failed", "failing_streak") and _real_failures(project):
        check, n = _failing_run(project, facts)
        if _nobody_told(project, check):
            return "P1", (f"{title}: {_real_failures(project)} check(s) failing for a real reason (Health): the "
                          f"{check} check failed {_plural(n, 'run')} in a row, and no one is told")
    ci = ci_key(facts.get("checks"))
    if s["id"] == "ci_failed_notify" and facts.get("ci_verdict") == "failed" and _nobody_told(project, ci):
        return "P1", f"{title}: its automatic checks on GitHub fail now (as Health read them), and no one is told"
    return None


def rank(project: Any, s: dict[str, Any], facts: dict[str, Any]) -> tuple[str, str]:
    """A suggestion's priority on a project and its evidence in one line with numbers. Tests on each commit is
    P2 only where nothing runs on a push: a project whose CI starts on a push may run its tests there already."""
    urgent = _urgent(project, s, facts)
    if urgent is not None:
        return urgent
    n = facts.get("commits_30d")
    title = facts.get("title") or project.pid
    landed = f"{title}: {_plural(n or 0, 'commit')} in 30 days"
    if s["id"] == "watch_commits":
        return ("P2" if (n or 0) >= 10 else "P3"), f"{landed}, nothing watches them"
    if s["id"] == "tests_on_commit":
        ci = _push_ci(project)
        if ci:
            return "P3", (f"{landed}; its {_plural(ci, 'CI workflow')} start on a push and may run its tests on "
                          "GitHub, but Rihmasto runs none of its own and reads no result when they land")
        return ("P2" if (n or 0) >= 10 else "P3"), f"{landed} ran no test on landing"
    if s["id"] in ("check_failed", "failing_streak"):
        failed = _real_failures(project)
        return (("P2", f"{title}: {failed} check(s) failing for a real reason (Health), and no one is told") if failed
                else ("P3", f"{title}: {s['reason']}"))
    if s["id"] == "probe_production":
        return "P2", f"{title}: a release runs in production and nothing probes it"
    return "P3", f"{title}: {s['reason']}"


def _writes(pid: str) -> list[str]:
    return ["automations/automations.json (a new automation, in your name)",
            f"projects/{pid}/automation_suggestions.json (accepted)",
            f"projects/{pid}/ledger.jsonl (automation_suggestion_accepted)"]


def provide(factory: Any, project: Any = None) -> list[kfixes.Fix]:
    """Every offered suggestion as a fix, one per suggestion across the projects it fits, best priority first."""
    from kernel.health_causes import has_code

    groups: dict[str, dict[str, Any]] = {}
    for p in [project] if project is not None else list(factory.projects()):
        if p.pid.startswith("_"):
            continue
        try:
            got = scan(p)
        except (OSError, ValueError, KeyError):
            continue
        code = has_code(p)
        for s in got["suggestions"]:
            if s["state"] != "offered":
                continue
            prio, said = rank(p, s, got["facts"])
            if prio == "P3" and not code:
                continue          # an improvement waits until the project has code: before that it is only noise
            g = groups.setdefault(s["id"], {"label": s["label"], "rows": [], "priority": "P3"})
            g["rows"].append((p.pid, said))
            g["priority"] = min(g["priority"], prio)
    out = []
    for sid, g in groups.items():
        pids = [pid for pid, _ in g["rows"]]
        said = "; ".join(x for _, x in g["rows"][:3]) + (f"; and {len(pids) - 3} more" if len(pids) > 3 else "")
        out.append(kfixes.Fix(id=f"automations.{sid}", area=AREA, kind=sid, title=plain(g["label"]),
                              op="accept_suggestion", projects=pids, args={pid: {"suggestion": sid} for pid in pids},
                              priority=g["priority"], cause=f"automation_gap:{SUGGESTS.get(sid, sid)}",
                              writes={pid: _writes(pid) for pid in pids}, dismiss="dismiss_suggestion",
                              evidence={"said": plain(said), "count": len(pids), "href": "#/automations"}))
    out += _groups(factory, project)
    return sorted(out, key=lambda f: (f.priority, -len(f.projects), f.id))


def _groups(factory: Any, project: Any) -> list[kfixes.Fix]:
    """Related projects under one watch (kernel/project_groups.py), in the same list."""
    from kernel import project_groups

    try:
        return project_groups.fixes(factory, project)
    except (OSError, ValueError, KeyError):
        return []


kfixes.register(AREA, provide)

__all__ = ["AREA", "JOBS", "PROVIDER", "SUGGESTS", "cells", "columns", "context", "provide", "rank", "scan"]
