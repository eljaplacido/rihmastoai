"""One test-runner record per project (FR-TRN1, F4): where its tests run, with what, who said so, how they last went.

A project's test command used to be said in several places, each read by one caller:

- the console's stated ``test`` command (kernel/console.py settings), which the tests check ran;
- the tests check's own ``command`` setting (``checks.json``);
- the test roots mapped in the project's own sources (``native_sources.json``, run by kernel/native_tests.py);
- the runner mapped for the assessment (``assessments/runner.json``, kernel/assess_measure.py ``map_runner``);
- and, found rather than said by a person: the commands its CI workflows state (kernel/runner_ci.py), the one its
  instructions state (``inventory.json`` stated_tests) and the ones found by rule (``inventory.json`` tests).

``record(project)`` reads them all and answers one record: the roots (each a folder of the repository and the
command run there), the folder and command of the first, whether Rihmasto runs it here or reads results produced
elsewhere, the source of truth in words ("stated in .github/workflows/verify.yml:40", "mapped by Ida Example"), the
other places and whether the ones people said agree, and the last result from any run. A person's word wins over
what was found; among people's words the newest wins, so a change made in any old place still takes effect.

``map_runner`` (kernel/assess_measure.py), extended with roots, a folder and where it runs, writes this record
(``test_runner.json``) as the newest person's word. Nothing is moved out of the old places: they are read where
they are, so a home made before this record reads the same (the migration is a read). ``proposal`` gives
map_runner's arguments for what the project's own CI or instructions state when Rihmasto runs something else, so
Health, Insights and Automations offer one fix.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from kernel import runner_ci

FILE = "test_runner.json"
RUNS = ("here", "elsewhere")
CHOSEN = ("record", "check", "native", "console", "assessment")     # a person said it; a tie goes in this order
FOUND = ("ci", "instructions", "rule")                               # found in the repository, in this order
MAX_ROOTS = 20
NONE = "no test command is stated for this project and none was found by rule"
RUNS_SAID = {"here": "Rihmasto's tests check runs it in the project's workspace",
             "elsewhere": "where the project runs it (its own machine or pipeline): Rihmasto reads its results, "
                          "never runs it"}


def _root(cwd: str, command: str, results: str = "", said: str = "") -> dict[str, Any]:
    return {"cwd": cwd or "", "command": command, **({"results": results} if results else {}),
            **({"said": said} if said else {})}


def _place(kind: str, said: str, roots: list[dict[str, Any]], *, runs: str | None, at: str | None = None,
           by: dict[str, Any] | None = None) -> dict[str, Any]:
    signer = {k: (by or {}).get(k) for k in ("person", "persona")} if by else None
    return {"kind": kind, "said": said, "roots": roots, "runs": runs, "chosen": kind in CHOSEN, "at": at,
            "by": signer}


# -- the places, as they are -------------------------------------------------------------------------------

def _kept(project: Any) -> list[dict[str, Any]]:
    got = project.read(FILE, None)
    if not isinstance(got, dict) or not got.get("roots"):
        return []
    by = got.get("by") or {}
    said = f"mapped by {by.get('person') or 'a person'}" + (f" ({got['note']})" if got.get("note") else "")
    return [_place("record", said, list(got["roots"]), runs=got.get("runs") or "elsewhere", at=got.get("at"), by=by)]


def _check(project: Any) -> list[dict[str, Any]]:
    from kernel.checks.store import enabled

    entry = enabled(project).get("tests") or {}
    line = str((entry.get("config") or {}).get("command") or "").strip()
    if not line:
        return []
    by = entry.get("by") or {}
    return [_place("check", "the tests check's own command", [_root("", line)], runs="here", at=by.get("at"), by=by)]


def _native(project: Any) -> list[dict[str, Any]]:
    from kernel import native_sources as ns

    if not ns.applies(project):
        return []
    sources = [s for s in ns.active(project) if s.get("kind") == "tests" and s.get("roots")]
    if not sources:
        return []
    roots = [_root(r["root"], r["command"], r.get("results") or "") for s in sources for r in s["roots"]]
    signed = [s.get("changed") or {"at": s.get("at"), **(s.get("by") or {})} for s in sources]
    newest = max(signed, key=lambda s: _stamp(s.get("at")))
    ids = ", ".join(s["id"] for s in sources)
    return [_place("native", f"mapped in the project's own sources ({ids})", roots, runs="here", at=newest.get("at"),
                   by=newest)]


def _console(project: Any) -> list[dict[str, Any]]:
    from kernel.console import settings

    got = settings(project)
    line = str(got["commands"].get("test") or "").strip()
    if not line:
        return []
    by = got.get("set_by") or {}
    return [_place("console", "stated in the console's settings", [_root("", line)], runs="here", at=by.get("at"),
                   by=by)]


def _assessment(project: Any) -> list[dict[str, Any]]:
    from kernel.assess_measure import RUNNER

    got = project.read(RUNNER, None)
    if not isinstance(got, dict) or not got.get("command"):
        return []
    return [_place("assessment", f"mapped for the assessment by {got.get('person') or 'a person'}",
                   [_root("", got["command"], got.get("results") or "")], runs="elsewhere", at=got.get("at"),
                   by=got)]


def repository(project: Any) -> tuple[Path | None, str]:
    """The repository and revision the project's own files are read at: an adopted project's upstream as fetched,
    an attached one's branch, else its own repository's head; (None, "") when it has none."""
    from kernel import native_sources as ns

    try:
        if ns.applies(project):
            return ns.where(project)
    except (KeyError, OSError, ValueError):
        return None, ""
    repo = project.path("repo.git")
    return (repo, "HEAD") if repo.is_dir() else (None, "")


def _ci(project: Any) -> list[dict[str, Any]]:
    repo, rev = repository(project)
    got = runner_ci.stated(repo, rev) if repo is not None else []
    if not got:
        return []
    roots = list({(s["cwd"], s["command"]): _root(s["cwd"], s["command"], said=s["said"]) for s in got}.values())
    more = f" (and {len(roots) - 1} more)" if len(roots) > 1 else ""
    return [_place("ci", got[0]["said"] + more, roots, runs=None)]


def _instructions(project: Any) -> list[dict[str, Any]]:
    stated = (project.read("inventory.json", None) or {}).get("stated_tests") or {}
    rows = ([{"command": stated["used"], "where": stated.get("where")}] if stated.get("used") else [])
    rows += [r for r in stated.get("not_used") or [] if isinstance(r, dict)]
    roots = [_root("", str(r["command"]), said=str(r.get("where") or "")) for r in rows if r.get("command")]
    if not roots:
        return []
    return [_place("instructions", roots[0].get("said") or "stated in the project's instructions", roots[:1],
                   runs=None)]


def _rule(project: Any) -> list[dict[str, Any]]:
    tests = [t for t in (project.read("inventory.json", None) or {}).get("tests") or []
             if isinstance(t, dict) and t.get("command")]
    roots = [_root(str(t.get("cwd") or ""), " ".join(str(w) for w in t["command"]),
                   said=f"found by rule: {t.get('basis') or t.get('runner')}") for t in tests]
    return [_place("rule", roots[0]["said"], roots, runs=None)] if roots else []


def places(project: Any, *, look: bool = True) -> list[dict[str, Any]]:
    """Every place that says or shows how the project's tests run, people's first. ``look`` also reads the
    workflows of its repository (git, read only, remembered per commit)."""
    kept = _kept(project)
    found = kept + _check(project) + _native(project) + _console(project)
    found += [] if kept else _assessment(project)       # map_runner writes both: the record is its newer copy
    return found + (_ci(project) if look else []) + _instructions(project) + _rule(project)


# -- the record ----------------------------------------------------------------------------------------------

def _stamp(at: Any) -> str:
    return str(at or "")


def _choose(found: list[dict[str, Any]], runs: str | None = None) -> dict[str, Any] | None:
    people = [p for p in found if p["chosen"] and (runs is None or p["runs"] == runs)]
    if people:
        order = {k: i for i, k in enumerate(CHOSEN)}
        return max(people, key=lambda p: (_stamp(p["at"]), -order[p["kind"]]))
    if runs is not None:
        return None
    return next((p for kind in FOUND for p in found if p["kind"] == kind), None)


def chosen(project: Any, runs: str | None = None) -> dict[str, Any] | None:
    """The newest place a person said, optionally only one that runs ``here`` or ``elsewhere``; None when no person
    said one. The repository is not read."""
    return _choose(places(project, look=False), runs)


def _pairs(place: dict[str, Any]) -> set[tuple[str, str]]:
    return {(r["cwd"], " ".join(r["command"].split())) for r in place["roots"]}


def _brief(place: dict[str, Any]) -> dict[str, Any]:
    first = place["roots"][0]
    return {"kind": place["kind"], "said": place["said"], "command": first["command"], "cwd": first["cwd"],
            "roots": len(place["roots"]), "runs": place["runs"], "chosen": place["chosen"], "at": place["at"]}


def _where(cwd: str) -> str:
    return f"in {cwd}" if cwd else "in the repository's root"


def words(rec: dict[str, Any]) -> str:
    """The record in one line."""
    if not rec.get("command"):
        return NONE
    more = f" and {len(rec['roots']) - 1} more root(s)" if len(rec["roots"]) > 1 else ""
    how = RUNS_SAID.get(rec.get("runs") or "", "not yet chosen by a person")
    return f"`{rec['command']}` {_where(rec['cwd'])}{more}; {rec['source']['said']}; {how}"


def _shape(best: dict[str, Any] | None, found: list[dict[str, Any]], last: dict[str, Any] | None) -> dict[str, Any]:
    others = [_brief(p) for p in found if p is not best]
    if best is None:
        rec: dict[str, Any] = {"command": None, "cwd": "", "results": "", "roots": [], "runs": None,
               "source": {"kind": "none", "said": NONE}, "chosen": False}
    else:
        first = best["roots"][0]
        rec = {"command": first["command"], "cwd": first["cwd"], "results": first.get("results") or "",
               "roots": best["roots"], "runs": best["runs"], "chosen": best["chosen"],
               "source": {"kind": best["kind"], "said": best["said"], "at": best["at"], "by": best["by"]}}
    said = [p for p in found if p["chosen"] and p is not best]
    rec |= {"others": others, "agree": best is None or all(_pairs(p) == _pairs(best) for p in said), "last": last}
    return rec | {"words": words(rec)}


def last(project: Any) -> dict[str, Any] | None:
    """The newest result of any run of the project's tests: the tests check, its own test roots (run here or
    imported), or adoption's baseline."""
    from kernel import native_tests as nt
    from kernel.checks.store import results

    rows = []
    for r in results(project, "tests", 1):
        rows.append({"verdict": r.get("verdict"), "at": r.get("at"), "summary": r.get("summary"),
                     "from": "the tests check"})
    for r in nt.runs(project)[-1:]:
        imported = r.get("from") == "imported"
        rows.append({"verdict": r.get("verdict"), "at": (r.get("produced_at") if imported else None) or r.get("at"),
                     "summary": nt.line(r), "from": "imported results" if imported else "the project's own test roots"})
    base = project.read("baseline.json", None) or {}
    if base.get("verdict"):
        rows.append({"verdict": base["verdict"], "at": base.get("at"), "summary": base.get("reason") or "",
                     "from": "adoption's baseline"})
    return max(rows, key=lambda r: _stamp(r["at"])) if rows else None


def record(project: Any, *, look: bool = True) -> dict[str, Any]:
    """The project's one test-runner record (see the module's docstring); ``look=False`` skips its workflows."""
    found = places(project, look=look)
    return _shape(_choose(found), found, last(project))


def proposal(project: Any) -> dict[str, Any] | None:
    """map_runner's arguments for what the project's own CI (else its instructions) states, when Rihmasto runs
    something else or nothing: ``{"command", "roots", "runs": "here", "note"}``; None when they agree."""
    found = places(project)
    now = _choose(found, "here")
    for kind in ("ci", "instructions"):
        place = next((p for p in found if p["kind"] == kind), None)
        if place and (now is None or _pairs(place) != _pairs(now)):
            roots = [{"cwd": r["cwd"], "command": r["command"]} for r in place["roots"][:MAX_ROOTS]]
            return {"command": roots[0]["command"], "roots": roots, "runs": "here", "note": place["said"][:300]}
    return None


# -- what a person maps ----------------------------------------------------------------------------------------

def clean_roots(command: str, cwd: str | None, roots: Any) -> list[dict[str, Any]]:
    """The roots a person maps, checked: each a folder inside the repository and the command run there (``command``
    when a root names none), at most 20; no roots is one, in ``cwd`` (the repository's root when not given)."""
    if roots in (None, "", []):
        roots = [{"cwd": cwd or "", "command": command}]
    if not isinstance(roots, list) or len(roots) > MAX_ROOTS or not all(isinstance(r, dict) for r in roots):
        raise ValueError(f"roots is a list of at most {MAX_ROOTS} folders, each with the command run there")
    out = []
    for r in roots:
        where = runner_ci.folder(str(r.get("cwd") if r.get("cwd") is not None else r.get("root") or ""))
        if where is None:
            raise ValueError("a root is a folder inside the repository, such as agent or packages/engine")
        line = " ".join(str(r.get("command") or command or "").split())
        out.append(_root(where, line))
    return out


def keep(project: Any, roots: list[dict[str, Any]], *, runs: str, results: str, note: str, person: str,
         persona: str) -> dict[str, Any]:
    """Write the record as a person mapped it (map_runner checks and signs it, and logs it once)."""
    if runs not in RUNS:
        raise ValueError(f"runs is {' or '.join(RUNS)}")
    roots = [roots[0] | ({"results": results} if results else {}), *roots[1:]]
    kept = {"roots": roots, "runs": runs, "results": results, "note": note,
            "by": {"person": person, "persona": persona}, "at": project.factory.clock.stamp()}
    project.write(FILE, kept)
    return kept


__all__ = ["CHOSEN", "FILE", "FOUND", "NONE", "RUNS", "chosen", "clean_roots", "keep", "last", "places", "proposal",
           "record", "repository", "words"]
