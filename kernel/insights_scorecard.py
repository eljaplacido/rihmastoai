"""Insights' own scorecard columns and fixes (FR-INS2, on kernel/scorecard.py and kernel/fixes.py).

Insights' "Now vs should" is the aggregate of every area's scorecard (kernel/scorecard.py ``grid``), never a
computation of its own. It adds only the two things no other area measures, so the aggregate has them:

- **What runs where** (every project): whether what the project's own files say it runs (a multiplayer server, a
  container, cloud infrastructure, a database, a deploy workflow; kernel/insights_infra.py) is watched by a check.
  Missing when a part runs unchecked; needs a look when a deploy step is a placeholder or an assessment finding
  sits inside a part; not applicable when nothing is deployed from its folders; unavailable when its code cannot
  be read here;
- **Play-test** (games only): whether what changed was played since (kernel/insights_playtest.py). Needs a look when
  parts changed since they were last played; missing when the game was never play-tested; not measured when no
  source says what the game promises.

The fixes, each applied from Rihma suggests, Insights' "Set it up for me" or Ask Rihma through apply_fixes, signed
once for every project they fit:

- ``insights.infra.types``: the solution types IT's check set is built from, with what the files show it runs added
  (a server, a database): the cockpit's ``set_it_types`` on the project (writes its ``itops.json``);
- ``insights.infra.checks``: the IT checks of the set not on yet, turned on with their suggested schedule: the
  cockpit's ``apply_it_checks`` (writes its ``checks.json``, each check signed).
"""

from __future__ import annotations

from typing import Any

from kernel import fixes
from kernel import insights_infra as infra
from kernel import insights_playtest as playtest
from kernel.scorecard import Cell, Column, Provider, href
from kernel.work_structures import plural

INFRA_PERSONAS = ("it", "developer", "operations")
PLAY_PERSONAS = ("end_user", "product_owner", "developer")


def columns(project: Any) -> list[Column]:
    if project.pid.startswith("_"):
        return []
    out = [Column("infra", "What runs where", "whether what its files say it runs is watched by a check",
                  INFRA_PERSONAS)]
    if infra.is_game(project):
        out.append(Column("playtest", "Play-test", "whether what changed in the game was played since",
                          PLAY_PERSONAS))
    return out


def _fix_of(project: Any, r: dict[str, Any]) -> str | None:
    from kernel import itops

    if r["implied"]:
        return "insights.infra.types"
    unchecked = any(c["checked"]["state"] == "unchecked" for c in r["components"])
    missing = [c for c in itops.check_set(project)["checks"] if c["infra"] and not c["enabled"]]
    return "insights.infra.checks" if unchecked and missing else None


def _parts_cell(project: Any, r: dict[str, Any], parts: list[dict[str, Any]], ev: str) -> Cell:
    """The cell of a project that runs something: a placeholder or a finding to look at, parts unchecked, or ok."""
    stubs = sum(1 for c in parts if c["stub"])
    found = sum(len(c["findings"]) for c in parts)
    unchecked = sum(1 for c in parts if c["checked"]["state"] == "unchecked")
    if stubs or found:
        label = "placeholder deploy" if not found else f"{stubs + found} to look at"
        return Cell("look", count=stubs + found, label=label, why=r["said"], evidence_href=ev, fix=_fix_of(project, r))
    if unchecked:
        return Cell("gap", count=unchecked, label=f"{unchecked} of {len(parts)} unchecked", why=r["said"],
                    evidence_href=ev, fix=_fix_of(project, r))
    return Cell("ok", count=len(parts), label=f"{len(parts)} checked", why=r["said"], evidence_href=ev)


def infra_cell(project: Any) -> Cell:
    """What runs where, now against what should watch it."""
    r = infra.read(project)
    ev = href(project.pid, "insights", lens="it")
    parts = [c for c in r["components"] if c["kind"] != "doc"]
    if not r["here"] and r["folders"]:
        return Cell("unavailable", why=r["said"], evidence_href=ev)
    if not parts:
        return Cell("na", why=r["said"], evidence_href=ev)
    return _parts_cell(project, r, parts, ev)


def play_cell(project: Any) -> Cell:
    """Play-test, now against what changed."""
    v = playtest.view(project)
    ev = href(project.pid, "insights", lens="end_user")
    if not v["mapped"] and not v["rows"]:
        return Cell("not_measured", why=v["said"], evidence_href=href(project.pid, "overview"))
    if not v["played"]:
        return Cell("gap", count=v["to_test"] or None, label="never play-tested", why=v["said"], evidence_href=ev)
    if v["to_test"]:
        return Cell("look", count=v["to_test"], label=f"{v['to_test']} to play-test", why=v["said"],
                    evidence_href=ev)
    return Cell("ok", label="played since changed", why=v["said"], evidence_href=ev)


def cells(project: Any) -> dict[str, Cell]:
    out = {"infra": infra_cell(project)}
    if infra.is_game(project):
        out["playtest"] = play_cell(project)
    return out


PROVIDER = Provider(area="insights", title="Runs and play-tests", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "insights"), personas=INFRA_PERSONAS + PLAY_PERSONAS)


# -- fixes ----------------------------------------------------------------------------------------------------------

def _types_fix(rows: dict[str, dict[str, Any]]) -> fixes.Fix | None:
    if not rows:
        return None
    n = len(rows)
    said = (f"{plural(n, 'project')} running a server or a database that the IT check set does not know about, so "
            "nothing checks them: "
            + "; ".join(f"{r['title']}: {', '.join(r['implied'])}" for r in list(rows.values())[:3]))
    return fixes.Fix(id="insights.infra.types", area="insights", kind="infra_types",
                     title="Build the IT checks from what it really runs", op="set_it_types", projects=list(rows),
                     args={pid: {"types": sorted(set(r["types"]) | set(r["implied"]))} for pid, r in rows.items()},
                     priority="P2", cause="infra_unchecked",
                     writes={pid: ["itops.json (the solution types its IT checks are built from)"] for pid in rows},
                     evidence={"said": said, "count": n, "href": "#/insights?lens=it"})


def _checks_fix(rows: dict[str, list[str]], titles: dict[str, str]) -> fixes.Fix | None:
    if not rows:
        return None
    n = len(rows)
    said = (f"{plural(n, 'project')} with parts nothing checks, and IT checks of their set not on yet: "
            + "; ".join(f"{titles[pid]}: {', '.join(keys)}" for pid, keys in list(rows.items())[:3]))
    return fixes.Fix(id="insights.infra.checks", area="insights", kind="infra_checks",
                     title="Turn on the IT checks for what it runs", op="apply_it_checks", projects=list(rows),
                     args={pid: {} for pid in rows}, priority="P2", cause="infra_unchecked",
                     writes={pid: [f"checks.json ({', '.join(keys)} turned on, each signed)"]
                             for pid, keys in rows.items()},
                     evidence={"said": said, "count": n, "href": "#/insights?lens=it"})


def _sort(p: Any, types: dict[str, dict[str, Any]], checks: dict[str, list[str]]) -> None:
    """Put the project under the fix it needs first, if any."""
    from kernel import itops

    r = infra.read(p)
    which = _fix_of(p, r)
    if which == "insights.infra.types":
        types[p.pid] = r | {"title": p.meta.get("title") or p.pid}
    elif which == "insights.infra.checks":
        checks[p.pid] = [c["check"] for c in itops.check_set(p)["checks"] if c["infra"] and not c["enabled"]]


def provide(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """The infrastructure fixes, for every project they fit (or one)."""
    projects = [project] if project is not None else [p for p in factory.projects() if not p.pid.startswith("_")]
    types: dict[str, dict[str, Any]] = {}
    checks: dict[str, list[str]] = {}
    for p in projects:
        try:
            _sort(p, types, checks)
        except (OSError, ValueError, KeyError):
            continue
    titles = {p.pid: str(p.meta.get("title") or p.pid) for p in projects}
    return [f for f in (_types_fix(types), _checks_fix(checks, titles)) if f is not None]


fixes.register("insights", provide)

__all__ = ["PROVIDER", "cells", "columns", "infra_cell", "play_cell", "provide"]
