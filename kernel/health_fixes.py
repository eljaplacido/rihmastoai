"""Health's fixes (FR-HLT1, with FR-FIX1): what Rihma proposes and does, on a confirmation, for each cause it can fix,
and the Explain drawer's read model.

Registered with kernel/fixes.py as the ``health`` area, so Rihma suggests, Ask Rihma's "what should I fix first?"
and Health's cause board offer the same fixes, applied to every project they fit with one signature:

- ``health.ci.read``: CI was not read because Rihmasto did not know the GitHub repository, and Rihma now finds it
  by following the project's folder to its origin (kernel/checks/repo_of.py): run the CI check again there;
- ``health.secrets.rejudge``: secret hits counted before each was judged: run the scan again so each is judged;
- ``health.tests.runner``: tests that ran from the wrong folder, or otherwise than the project's own CI states:
  map the project's own runner (``map_runner``, kernel/runner_record.py ``proposal``);
- ``health.tests.rerun``: the runner was mapped since the tests last ran: run them the new way;
- ``health.run.never``: checks enabled and never run: run them;
- ``health.enable.<kind>``: a check the project's kind should have is off: enable it on its suggested schedule.

A cause no fix covers (a value that may be a real key, failing tests) is a person's call: the drawer and Ask Rihma
say what to do. ``explain(project, key)`` is that drawer's read model: what it means, whether it is real, its blast
radius, the hits by file, the runner's roots, how it ran and the fixes that fit. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel import fixes as kfixes
from kernel import health_causes as hc

AREA = "health"
# Each kind of check in plain words, for the fixes' titles a business owner reads too (cockpit/static/health.js
# CHECK_PLAIN says the same on the page).
PLAIN = {"ci": "automatic checks on each change", "tests": "its own tests", "dependencies": "known weaknesses in the "
         "parts it uses", "secrets": "passwords or keys left in the code", "licences": "licences of the parts it uses",
         "probe": "whether it is online", "destinations": "where it runs", "executions": "whether its scheduled jobs "
         "ran", "security_gate": "the security check on new code", "sbom": "a list of the parts it uses"}


def _fix(fid: str, kind: str, title: str, op: str, rows: list[tuple[str, dict[str, Any], list[str]]], *,
         said: str, priority: str, cause: str, href: str = "#/health") -> kfixes.Fix | None:
    if not rows:
        return None
    return kfixes.Fix(id=fid, area=AREA, kind=kind, title=title, op=op, projects=[p for p, _, _ in rows],
                      args={p: a for p, a, _ in rows}, priority=priority, cause=cause,
                      evidence={"said": said, "count": len(rows), "href": href},
                      writes={p: w for p, _, w in rows})


def _results(pid: str) -> list[str]:
    return [f"projects/{pid}/checks/results.json", f"projects/{pid}/ledger.jsonl (check_ran)"]


def _ci_read(project: Any, row: dict[str, Any]) -> tuple[str, dict[str, Any], list[str]] | None:
    from kernel.checks.repo_of import repo_of

    try:
        slug = repo_of(project).get("slug")
    except (OSError, ValueError, KeyError):
        return None
    if not slug:
        return None
    return project.pid, {"check": row["check"], "repo": slug}, _results(project.pid)


def _ci(project: Any, row: dict[str, Any], buckets: dict[str, list[Any]]) -> None:
    """CI not read: the repository followed from its folder; else the one GitHub shows by the project's name, as
    read in the last few minutes (kernel/checks/ci_repo_match.py; never a call to GitHub from here)."""
    got = _ci_read(project, row)
    if got:
        buckets["ci"].append(got)
        return
    from kernel.checks import ci_repo_match

    found = ci_repo_match.matches(project, look=False)
    if found.get("proposed"):
        buckets["match"].append((project.pid, {"check": row["check"], "repo": found["proposed"]},
                                 [f"projects/{project.pid}/checks.json", f"projects/{project.pid}/ledger.jsonl "
                                  "(check_repo_set)"]))


def _runner(project: Any) -> tuple[str, dict[str, Any], list[str]] | None:
    from kernel import runner_record

    try:
        got = runner_record.proposal(project)
    except (OSError, ValueError, KeyError):
        return None
    if not got:
        return None
    return project.pid, got, [f"projects/{project.pid}/test_runner.json",
                              f"projects/{project.pid}/assessments/runner.json"]


def _mapped_since(project: Any, row: dict[str, Any]) -> bool:
    from kernel import runner_record

    rec = runner_record.chosen(project, runs="here")
    return bool(rec and str(rec.get("at") or "") > str((row.get("last") or {}).get("at") or ""))


def _collect(project: Any, buckets: dict[str, list[Any]]) -> None:
    """Sort one project's checks into the fixes that fit them."""
    from kernel.checks import catalogue

    for row in hc.project_rows(project):
        cid = (row.get("cause") or {}).get("id")
        pid = project.pid
        if cid == "ci_repo_unknown":
            _ci(project, row, buckets)
        elif cid == "secrets_unjudged":
            buckets["rejudge"].append((pid, {"check": row["check"]}, _results(pid)))
        elif row["kind"] == "tests" and cid in ("tests_wrong_folder", "tests_none_found", "tests_none_ran",
                                                "tests_failing"):
            got = _runner(project) if cid != "tests_failing" else None
            if got:                    # the project's own CI says otherwise than the runner Rihmasto has: map it
                buckets["runner"].append(got)
            elif _mapped_since(project, row):
                buckets["rerun"].append((pid, {"check": row["check"]}, _results(pid)))
        elif cid == "not_run":
            buckets["never"].append((pid, {"check": row["check"]}, _results(pid)))
        elif cid == "target_gap":
            known = catalogue().get(row["kind"])
            buckets.setdefault(f"enable:{row['kind']}", []).append(
                (pid, {"check": row["kind"], "every": (known.every if known else None) or "1d"},
                 [f"projects/{pid}/checks.json", f"projects/{pid}/ledger.jsonl (check_enabled)"]))


def provide(factory: Any, project: Any = None) -> list[kfixes.Fix]:
    """Health's fixes now, on one project or on every project."""
    buckets: dict[str, list[Any]] = {"ci": [], "match": [], "rejudge": [], "runner": [], "rerun": [], "never": []}
    for p in [project] if project is not None else list(factory.projects()):
        if p.pid.startswith("_"):
            continue
        _collect(p, buckets)
    slugs = ", ".join(sorted({a["repo"] for _, a, _ in buckets["ci"]})[:3])
    made = [
        _fix("health.secrets.rejudge", "secrets_rejudge", "Look again at the passwords and keys found", "run_check",
             buckets["rejudge"], said=f"{len(buckets['rejudge'])} project(s) count every password-like hit as a leak; "
             "a new scan weighs each, so test samples, examples and local values stop failing", priority="P2",
             cause="secrets_unjudged"),
        _fix("health.ci.read", "ci_read", "Read the automatic checks from GitHub", "run_check", buckets["ci"],
             said=f"the automatic checks of {len(buckets['ci'])} project(s) are not read; Rihma found where each is on "
                  f"GitHub ({slugs}{', ...' if len(buckets['ci']) > 3 else ''}) by following its folder",
             priority="P2", cause="ci_repo_unknown"),
        _fix("health.ci.match", "ci_repo_match", "Read the automatic checks from the repository with its name",
             "set_ci_repo", buckets["match"], said="no GitHub repository is followed from the folder of "
             f"{len(buckets['match'])} project(s); Rihma found "
             + ", ".join(sorted(a["repo"] for _, a, _ in buckets["match"])[:3]) + " by its name", priority="P2",
             cause="ci_repo_unknown"),
        _fix("health.tests.runner", "use_project_runner", "Run the tests the way the project itself does",
             "map_runner", buckets["runner"], said="the tests ran from the project's top folder and no test ran; the "
             "project's own automatic checks name the folder and command", priority="P2", cause="tests_wrong_folder"),
        _fix("health.tests.rerun", "tests_rerun", "Run the tests with the runner just mapped", "run_check",
             buckets["rerun"], said="the project's test runner was mapped after the tests last ran", priority="P2",
             cause="tests_wrong_folder"),
        _fix("health.run.never", "run_never", "Run the checks that never ran", "run_check", buckets["never"],
             said="enabled and never run: nothing is measured yet", priority="P3", cause="not_run"),
    ]
    for key in sorted(k for k in buckets if k.startswith("enable:")):
        kind = key.split(":", 1)[1]
        plain = PLAIN.get(kind, kind.replace("_", " "))
        made.append(_fix(f"health.enable.{kind}", "enable", f"Turn on the check of {plain}", "enable_check",
                         buckets[key], said=f"projects of this kind should check {plain}, and it is off", priority="P3",
                         cause=f"target_gap:{kind}"))
    return [f for f in made if f is not None]


def fix_for(project: Any, row: dict[str, Any], fixes: list[kfixes.Fix] | None = None) -> str | None:
    """The id of the fix that would move one check of a project towards ok, or None."""
    for f in fixes if fixes is not None else provide(project.factory, project):
        if project.pid in f.projects and fits(f, project.pid, row["check"]):
            return f.id
    return None


def fits(fix: kfixes.Fix, pid: str, key: str) -> bool:
    """Whether a fix acts on this check of the project (mapping the runner acts on the tests)."""
    target = fix.args_for(pid).get("check") or ("tests" if fix.op == "map_runner" else None)
    return target in (key, key.split(":")[0])


kfixes.register(AREA, provide)


# -- the Explain drawer ------------------------------------------------------------------------------------------

def _repo_said(project: Any, kind: str, key: str | None = None) -> dict[str, Any] | None:
    """For CI: the repository named on the check, else the GitHub repository Rihma finds behind the project now."""
    if kind != "ci":
        return None
    from kernel.checks.ci_repo_match import _configured
    from kernel.checks.repo_of import repo_of

    if named := _configured(project, key):
        return {"slug": named, "source": "named in this check's settings"}
    try:
        return repo_of(project)
    except (OSError, ValueError, KeyError) as exc:
        return {"slug": None, "why": f"its origin could not be read ({type(exc).__name__})"}


def _how(last: dict[str, Any] | None) -> dict[str, Any]:
    if not last:
        return {}
    by = last.get("by") or {}
    return {"at": last.get("at"), "via": last.get("via"), "machine": last.get("machine"),
            "seconds": last.get("seconds"), "person": by.get("person"), "persona": by.get("persona"),
            "cwd": last.get("cwd"), "repo": last.get("repo"), "repo_how": last.get("repo_how")}


def _blast(project: Any, row: dict[str, Any], hits: dict[str, Any]) -> list[str]:
    """How far it reaches, in short chips: the repository and who shares it, where the hits sit, confidentiality."""
    last = row.get("last") or {}
    out = []
    if last.get("repo"):
        sharing = [p.pid for p in project.factory.projects() if p.pid != project.pid
                   and ((p.read("checks/results.json", {}) or {}).get(row["check"]) or [{}])[-1].get("repo")
                   == last["repo"]]
        out.append(f"GitHub {last['repo']}" + (f", shared by {len(sharing) + 1} projects" if sharing else ""))
    wheres = sorted({h.get("where") for h in hits.get("hits") or [] if h.get("where")})
    if wheres:
        out.append("in " + ", ".join(wheres))
    if project.meta.get("confidential"):
        out.append("confidential project: hand it to a local agent only")
    return out


def _runner_said(project: Any, kind: str) -> dict[str, Any] | None:
    """For the tests: where they run now (the one runner record) and what the project's own CI states."""
    if kind != "tests":
        return None
    from kernel import runner_record

    rec = runner_record.record(project, look=False)
    return {"words": rec["words"], "roots": rec["roots"], "proposal": runner_record.proposal(project)}


def _value_rows(hits: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per value with its copies (a line repeated in each copy of a part is one value to look at), without
    the raw hits again."""
    return [{k: v for k, v in g.items() if k != "hits"} for g in hits.get("groups") or []]


def explain(project: Any, key: str) -> dict[str, Any]:
    """One check of a project in depth: meaning, realness, blast radius, hits by file, roots, how it ran, fixes; each
    file with its IDE link and folder, and what is left out of the scan (kernel/check_exclude.py)."""
    from kernel import check_exclude

    return check_exclude.enrich(project, _explain(project, key))


def _explain(project: Any, key: str) -> dict[str, Any]:
    from kernel.checks import catalogue
    from kernel.checks import secret_hits as sh
    from kernel.checks import store as cstore

    entry = cstore.enabled(project).get(key)
    row = hc.check_row(project, key, entry) if entry else next(
        (r for r in hc.project_rows(project) if r["check"] == key), None)
    if row is None:
        raise KeyError(f"{key} is neither enabled nor suggested on {project.pid}")
    known = catalogue().get(row["kind"])
    hits = sh.read(project) if row["kind"] == "secrets" else {"hits": [], "files": [], "tally": None}
    fixes = provide(project.factory, project)
    last = row.get("last") or {}
    named = {"label": known.label, "what": known.what} if known else {"label": key, "what": ""}
    return {"project": project.pid, "check": key, "kind": row["kind"], **named,
            "state": row["state"], "verdict": row.get("verdict"),
            "summary": last.get("summary"), "evidence": last.get("evidence") or [], "cause": row.get("cause"),
            "judged": row.get("judged"), "files": hits.get("files") or [], "coverage": last.get("coverage"),
            "groups": _value_rows(hits),
            "blast": _blast(project, row, hits), "runner": _runner_said(project, row["kind"]), "how": _how(last),
            "runs": last.get("runs") or [], "repo": _repo_said(project, row["kind"], key),
            "fixes": [f.as_dict() for f in fixes if project.pid in f.projects and fits(f, project.pid, key)],
            "trend": _trend(project, key) if entry else [], "imported": last.get("imported")} | _more(project, row)


def _more(project: Any, row: dict[str, Any]) -> dict[str, Any]:
    """What Explain shows beside (FR-HLT2): each file's IDE link and folder, what is left out of the scan, the
    rotations started, and how the check would be handed to a coding agent."""
    from kernel import secret_rotation

    return {"rotations": secret_rotation.listed(project) if row["kind"] == "secrets" else [],
            "handoff": row["state"] not in ("ok", "gap")}


def _trend(project: Any, key: str) -> list[dict[str, Any]]:
    """The check's last 30 results: each verdict, when and its cause."""
    from kernel.checks import store as cstore

    return [{"verdict": r.get("verdict"), "at": r.get("at"), "cause": r.get("cause")}
            for r in cstore.results(project, key, 30)]


__all__ = ["AREA", "explain", "fits", "fix_for", "provide"]
