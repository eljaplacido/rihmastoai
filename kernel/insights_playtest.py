"""What a tester should play-test now (Insights for the tester, FR-INS2; FB-0022).

The owner (FB-0022): in a game the tester should see what to play-test. Every row here comes from the project's own
records, by rule:

- **subsystems**: the game's promised behaviours as its own requirement sources state them (kernel/native_sources.py,
  ``native_read.json``), grouped by the file that states them (``data/laws/<subsystem>.json`` gives a subsystem
  ``<subsystem>``), each with how many behaviours it promises and how many name a test;
- **changed since the last play-test**: the commits in Rihmasto's mirror of the code (``repo.git``, read-only) that
  touched the subsystem's own file, a folder named after it, or a file named after it, since it was last played (or
  in the last 14 days when it never was);
- **open issues**: the project's own findings still open (its issues file), matched to a subsystem by the id's first
  word or the subsystem's name in the title; the rest are kept apart as unmapped, never guessed;
- **last play-test**: the ``playtest_recorded`` records of the project's ledger (``record``, signed by the tester;
  nothing is written into the project's folder);
- **the build under test**: the revision read and its tests' last verdict on Health;
- **Try it**: the acceptance checks of the project's contract not proven yet (kernel/status.py ``try_it``);
- **what people reported**: the Delivery square's signals for the project, when that area is registered with the
  scorecard (its cells, read through kernel/scorecard.py; nothing of it is imported here).

Rows sort what to test first: changed and with open issues, then changed, then never played. A project with no
requirement source falls back to its code areas changed in the last 14 days (kernel/areas.py ``areas.json``) and
says how to map where the game states its behaviours.
"""

from __future__ import annotations

import re
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import PurePosixPath
from typing import Any

from kernel import finding_state
from kernel.work_structures import plural

KIND = "playtest_recorded"
VERDICTS = {"passed": "passed in play", "failed": "failed in play", "could_not_check": "could not check"}
RECORDERS = ("end_user", "product_owner", "developer", "business_owner", "concept_evaluator")
WINDOW_DAYS = 14
MAX_DAYS = 90
MAX_ROWS = 160
MAX_ISSUES = 6
MAX_NOTES = 600
GIT_TIMEOUT = 15
SIGNAL_AREAS = ("signals", "square")
_WORD = re.compile(r"[a-z][a-z0-9]{3,}")
_cache: dict[str, tuple[float, tuple[float, ...], dict[str, Any]]] = {}
_lock = threading.Lock()


class PlaytestRefused(ValueError):
    """A play-test record the rules refuse: no person, a persona that does not play-test, an unknown verdict."""


def _requirement_groups(project: Any) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], str | None]:
    """The subsystems (by the file that states them), the open findings, and when the sources were read."""
    read = project.read("native_read.json", None)
    if not isinstance(read, dict):
        return {}, [], None
    groups: dict[str, dict[str, Any]] = {}
    for r in read.get("requirements") or []:
        path = str(r.get("path") or "")
        if not path:
            continue
        key = PurePosixPath(path).stem.lower()
        g = groups.setdefault(key, {"key": key, "label": key.replace("_", " ").replace("-", " "), "path": path,
                                    "laws": 0, "with_test": 0, "sample": []})
        g["laws"] += 1
        g["with_test"] += 1 if r.get("tests") else 0
        if len(g["sample"]) < 3:
            g["sample"].append({"ref": r.get("ref"), "said": str(r.get("statement") or r.get("title") or "")[:240],
                                "line": r.get("line")})
    open_ = finding_state.open_of(read.get("findings"))      # the one rule every view keeps (M-251)
    return groups, open_, read.get("at")


def _match(finding: dict[str, Any], groups: dict[str, dict[str, Any]]) -> str | None:
    """The subsystem an open finding belongs to: the first word of its id, else the one subsystem its title names."""
    first = re.split(r"[.:/_-]", str(finding.get("id") or "").lower(), maxsplit=1)[0]
    if first in groups:
        return first
    words = set(_WORD.findall(str(finding.get("title") or "").lower()))
    named = [k for k in groups if k in words]
    return named[0] if len(named) == 1 else None


def _last_plays(project: Any) -> dict[str, dict[str, Any]]:
    """Each subsystem's latest play-test record (``*`` for the whole build)."""
    out: dict[str, dict[str, Any]] = {}
    for rec in project.ledger().of_kind(KIND):
        ev = rec["event"]
        p = ev.get("payload") or {}
        out[str(p.get("subsystem") or "*")] = {"verdict": p.get("verdict"), "at": ev.get("at"), "seq": rec.get("seq"),
                                               "person": p.get("person"), "notes": p.get("notes"),
                                               "revision": p.get("revision")}
    return out


def _commits(project: Any, since: datetime) -> list[tuple[float, str, list[str]]]:
    """The mirror's commits since ``since``: (time, id, files), newest first; none when there is no mirror."""
    from kernel import project_origin as po
    from kernel.material_git import git

    mir = po.mirror(project)
    if not mir or not mir.get("rev"):
        return []
    out = git(project.path("repo.git"), "log", f"--since={since.strftime('%Y-%m-%dT%H:%M:%SZ')}", "--name-only",
              "--format=@%ct %h", str(mir["rev"]), timeout=GIT_TIMEOUT) or ""
    commits: list[tuple[float, str, list[str]]] = []
    for line in out.splitlines():
        if line.startswith("@"):
            stamp, _, sha = line[1:].partition(" ")
            commits.append((float(stamp or 0), sha, []))
        elif line.strip() and commits:
            commits[-1][2].append(line.strip())
    return commits


def _shape(rel: str) -> tuple[str, frozenset[str], str]:
    """A changed file as its path, its folders and its stem in lower case, worked out once for every row."""
    p = PurePosixPath(rel.lower())
    return rel, frozenset(p.parts[:-1]), p.stem


def _shaped(project: Any, oldest: datetime) -> list[tuple[float, str, list[tuple[str, frozenset[str], str]]]]:
    return [(at, sha, [_shape(f) for f in files]) for at, sha, files in _commits(project, oldest)]


def _touches(key: str, path: str, shaped: tuple[str, frozenset[str], str]) -> bool:
    rel, dirs, stem = shaped
    return rel == path or key in dirs or stem == key or stem.startswith(key + "_")


def _parse(at: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(str(at).replace("Z", "+00:00")) if at else None
    except ValueError:
        return None


def _now(project: Any) -> datetime:
    return _parse(project.factory.clock.stamp()) or datetime.now(UTC)


def _changed(project: Any, rows: list[dict[str, Any]]) -> None:
    """Each row's commits since its last play-test (or in the last WINDOW_DAYS days when never played)."""
    now = _now(project)
    window = now - timedelta(days=WINDOW_DAYS)
    for r in rows:
        last = _parse((r.get("last") or {}).get("at"))
        r["since"] = (last or window).strftime("%Y-%m-%dT%H:%M:%SZ")
    oldest = max(min((_parse(r["since"]) or window for r in rows), default=window), now - timedelta(days=MAX_DAYS))
    commits = _shaped(project, oldest)
    for r in rows:
        since = (_parse(r["since"]) or window).timestamp()
        mine = [c for c in commits if c[0] > since and any(_touches(r["key"], r.get("path") or "", f) for f in c[2])]
        r["changed"] = len(mine)
        r["commits"] = [c[1] for c in mine[:5]]


def _state(r: dict[str, Any]) -> tuple[str, str]:
    if r["changed"] and r["open"]:
        return "test", (f"changed {plural(r['changed'], 'time')} since it was last played, with "
                        f"{plural(r['open'], 'open issue')}")
    if r["changed"]:
        return "test", f"changed {plural(r['changed'], 'time')} since it was last played"
    if not r["last"]:
        return "never", "never play-tested"
    played = f"{str(r['last']['at'])[:10]} ({VERDICTS.get(r['last']['verdict'], '')})"
    if r["last"].get("verdict") != "passed":    # failed or not checked in play: still to play, once it is fixed
        return "test", (f"{VERDICTS.get(r['last']['verdict'], 'not passed')} on {str(r['last']['at'])[:10]}: play it "
                        "again once it is fixed")
    return "ok", f"unchanged since it was played on {played}"


def _unpassed(r: dict[str, Any]) -> bool:
    return bool(r["last"]) and (r["last"] or {}).get("verdict") != "passed"


def _order(r: dict[str, Any]) -> tuple[int, int, int, str]:
    """What to test first: changed with open issues, then failed in play or changed, then never played."""
    rank = 0 if r["changed"] and r["open"] else 1 if _unpassed(r) or r["changed"] else 2 if not r["last"] else 3
    return rank, -r["changed"], -r["open"], r["key"]


def _area_rows(project: Any) -> list[dict[str, Any]]:
    """With no requirement source: the code areas that changed in the last 14 days, as what to look at."""
    act = ((project.read("areas.json", None) or {}).get("activity") or {}).get("windows") or {}
    rows = act.get(str(WINDOW_DAYS)) or act.get("30") or act.get("7") or []
    return [{"key": str(a.get("area")), "label": str(a.get("area")), "path": None, "laws": None, "with_test": None,
             "sample": [], "open": 0, "issues": [], "changed": int(a.get("commits") or 0), "commits": [],
             "last": None, "state": "test",
             "why": f"{plural(int(a.get('commits') or 0), 'commit')} in its last {WINDOW_DAYS} days",
             "area": True} for a in rows[:12] if a.get("commits")]


def _tests_verdict(project: Any, last: dict[str, Any] | None) -> tuple[str | None, str | None]:
    """The tests' last verdict as Health judges it, and its cause: a run that failed for a setup cause (the wrong
    folder, a missing tool) is not a red build but tests that could not measure."""
    from kernel import health_causes as hc
    from kernel.checks import store as cstore

    verdict = (last or {}).get("verdict")
    entry = cstore.enabled(project).get("tests")
    if verdict != "failed" or entry is None:
        return verdict, None
    row = hc.check_row(project, "tests", entry)
    if row["state"] in ("failing", "look"):
        return verdict, None
    return "not_measured", ((row.get("cause") or {}).get("title") or "a setup cause")


def _build(project: Any) -> dict[str, Any]:
    """The build under test and whether its tests are green, as Health says it."""
    from kernel.checks import store as cstore

    rev = (project.read("areas.json", None) or {}).get("revision") or (project.read("adopted.json", None) or {}).get(
        "baseline")
    last = rows[-1] if (rows := cstore.results(project, "tests", 1)) else None
    verdict, cause = _tests_verdict(project, last)
    green = {"passed": "its tests passed", "failed": "its tests failed: the build is not verified",
             "not_measured": f"its tests could not measure ({cause}): the build is not verified",
             None: "its tests have not run on Health: the build is not verified"}.get(verdict, f"tests: {verdict}")
    return {"revision": str(rev)[:12] if rev else None, "tests": verdict, "at": (last or {}).get("at"), "said": green,
            "href": f"#/p/{project.pid}/checks?explain=tests" if last is not None else f"#/p/{project.pid}/checks"}


def _try_items(project: Any) -> list[dict[str, Any]]:
    from kernel.status import try_it

    try:
        got = try_it(project)
    except (OSError, KeyError, TypeError, ValueError):
        return []
    return [i for i in got.get("items") or [] if i.get("evidence") != "passed"][:12]


def signals(factory: Any, project: Any) -> dict[str, Any] | None:
    """What people reported, as the Delivery square's area says it for the project (when that area exists)."""
    from kernel import scorecard

    area = next((p.area for p in scorecard.providers() if p.area in SIGNAL_AREAS), None)
    if area is None:
        return None
    try:
        grid = scorecard.grid(factory, area=area, project=project.pid)
    except KeyError:
        return None
    row = (grid.get("rows") or [None])[0]
    if not row:
        return None
    return {"area": area, "columns": grid["columns"], "cells": row["cells"], "line": grid["line"]}


def _rows(project: Any, groups: dict[str, dict[str, Any]], open_: list[dict[str, Any]],
          plays: dict[str, dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    unmapped = []
    for g in groups.values():
        g.update(open=0, issues=[], last=plays.get(g["key"]))
    for f in open_:
        key = _match(f, groups)
        item = {"id": f.get("id"), "title": str(f.get("title") or "")[:240], "path": f.get("path"),
                "line": f.get("line")}
        if key is None:
            unmapped.append(item)
            continue
        groups[key]["open"] += 1
        if len(groups[key]["issues"]) < MAX_ISSUES:
            groups[key]["issues"].append(item)
    rows = list(groups.values())
    _changed(project, rows)
    for r in rows:
        r["state"], r["why"] = _state(r)
    return sorted(rows, key=_order)[:MAX_ROWS], unmapped


def _stamp(project: Any) -> tuple[float, ...]:
    out = []
    for name in ("native_read.json", "areas.json", "ledger.jsonl", "checks/results.json", "contract.json"):
        try:
            out.append(project.path(name).stat().st_mtime)
        except OSError:
            out.append(0.0)
    return tuple(out)


def _read(project: Any) -> dict[str, Any]:
    from kernel.insights_infra import is_game

    groups, open_, read_at = _requirement_groups(project)
    plays = _last_plays(project)
    if groups:
        rows, unmapped = _rows(project, groups, open_, plays)
    else:
        rows, unmapped = _area_rows(project), [{"id": f.get("id"), "title": str(f.get("title") or "")[:240],
                                                "path": f.get("path"), "line": f.get("line")} for f in open_]
    to_test = [r for r in rows if r["state"] == "test"]
    return {"project": project.pid, "game": is_game(project), "mapped": bool(groups), "read_at": read_at,
            "build": _build(project), "rows": rows, "to_test": len(to_test),
            "never": sum(1 for r in rows if r["state"] == "never"), "played": len(plays),
            "last": max(plays.values(), key=lambda p: str(p["at"]), default=None),
            "open": len(open_), "unmapped": {"count": len(unmapped), "items": unmapped[:8]},
            "laws": sum(r["laws"] or 0 for r in rows), "try": _try_items(project),
            "map_href": f"#/p/{project.pid}/overview"}


def view(project: Any) -> dict[str, Any]:
    """The play-test map of a project (kept until its sources, areas, ledger, checks or contract change, or for a
    minute), with what people reported read fresh, and one line saying what to test first."""
    stamp = _stamp(project)
    with _lock:
        kept = _cache.get(project.pid)
    if kept and kept[1] == stamp and time.monotonic() - kept[0] < 60:
        out = dict(kept[2])
    else:
        out = _read(project)
        with _lock:
            _cache[project.pid] = (time.monotonic(), stamp, out)
        out = dict(out)
    out["signals"] = signals(project.factory, project)
    __import__("kernel.playtest_issue").playtest_issue.annotate(project, out)   # issues reported per part (AC-10)
    out["said"] = said(out)
    return out


def said(v: dict[str, Any]) -> str:
    """What to play-test (or, in a project that is not a game, try) first, in one plain line."""
    if not v["rows"]:
        return ("Nothing changed in the last two weeks and no behaviours are mapped: map where the project states its "
                "behaviours, so each can be tried." if not v["mapped"] else "Nothing to play-test now.")
    first = v["rows"][0]
    verb = "Play-test" if v["game"] else "Try"
    if not v["mapped"]:
        return (f"{verb} what changed in {first['label']} first: {first['why']}. "
                f"{plural(v['to_test'], 'area')} changed in "
                f"the last {WINDOW_DAYS} days; no behaviours are mapped yet. Build: {v['build']['said']}.")
    lead = (f"{verb} {first['label']} first: {first['why']}." if first["state"] == "test" else
            f"Nothing changed since the last play-test; {first['label']} was never played." if first["state"] ==
            "never" else "Every part passed in play and is unchanged since.")
    issues = f" {plural(v['open'], 'issue')} still open" + (f", {v['unmapped']['count']} not tied to a part" if
                                                     v["unmapped"]["count"] else "") + "." if v["open"] else ""
    return (f"{lead} {plural(v['to_test'], 'part')} to play-test (changed, or not passed, since last played).{issues} "
            f"Build: {v['build']['said']}.")


def record(project: Any, *, subsystem: str, verdict: str, person: str, persona: str, notes: str = "",
           laws: list[str] | None = None) -> dict[str, Any]:
    """A play-test verdict on a subsystem (``*`` for the whole build), signed and kept in the project's ledger; the
    project's own folder is never written."""
    from kernel.people import PERSONAS, is_person

    if not is_person(person):
        raise PlaytestRefused(f"{person!r} is not a person: a play-test is recorded by the person who played")
    if persona not in PERSONAS or persona not in RECORDERS:
        raise PlaytestRefused(f"a play-test is recorded as {', '.join(RECORDERS)}, not {persona}")
    if verdict not in VERDICTS:
        raise PlaytestRefused(f"the verdict is one of {', '.join(VERDICTS)}")
    sub = str(subsystem or "*").strip().lower()[:80]
    known = {r["key"] for r in _read(project)["rows"]} | {"*"}
    if sub not in known:
        raise PlaytestRefused(f"no part {sub!r} to play-test here; the parts are {', '.join(sorted(known)[:12])}")
    payload = {"subsystem": sub, "verdict": verdict, "notes": str(notes or "").strip()[:MAX_NOTES],
               "laws": [str(x)[:120] for x in (laws or [])[:50]], "revision": _build(project)["revision"],
               "person": person.strip(), "persona": persona}
    rec = project.log(KIND, payload)
    with _lock:
        _cache.pop(project.pid, None)
    where = "the whole build" if sub == "*" else sub
    return {"recorded": payload, "seq": rec.get("seq") if isinstance(rec, dict) else None,
            "said": f"Play-test of {where} recorded: {VERDICTS[verdict]}, signed by {person.strip()}."}


def clear_cache() -> None:
    """Forget the maps read (a test, or records changed under them)."""
    with _lock:
        for pid in list(_cache):
            del _cache[pid]


__all__ = ["KIND", "PlaytestRefused", "RECORDERS", "VERDICTS", "clear_cache", "record", "said", "signals", "view"]
