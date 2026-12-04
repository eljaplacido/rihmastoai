"""The status area's scorecard and fixes (FR-STA1): each project's status now against what it should have.

Read from the project's latest scan (kernel/project_scan.py), never by scanning again, so the scorecard stays
quick on every page. The columns, for every project that has a folder:

- **Scanned** (``scan``): how fresh the picture is: ok under a day, needs a look under a week, else not measured
  with the fix that scans it;
- **Own work** (``work``): the project's own work list or board found, and how many cards it gave the Board;
- **Owners** (``owners``): CODEOWNERS, team folders or an owner on the items;
- **Decisions** (``decisions``): a decisions log with ids, or hand-over notes;
- **Deploy target** (``deploy``): what its files declare (AWS CDK, Terraform, compose ...);
- **Agent sessions** (``sessions``): the coding-agent sessions found in its folders, with their to-dos;
- **Hand-offs** (``handoffs``): every hand-off answered, or how many wait with nothing back.

An idea with no folder (and no mirror) yet has none of these (the area does not apply); Rihmasto's own records
neither. The one
fix this area offers is the scan (``status.scan``, the ``scan_project`` operation): for every project never
scanned or scanned over a week ago, applied to all of them with one signature (kernel/fixes.py). Structure the
project itself lacks (owners, a decisions log) is said with how to add it: Rihmasto never writes into a project's
folders.
"""

from __future__ import annotations

from typing import Any

from kernel import fixes, handoff_state, project_origin, project_scan
from kernel.scorecard import Cell, Column, Provider, href
from kernel.work_structures import plural as n

COLUMNS = (
    Column("scan", "Scanned", "how fresh the picture of the project is", ("business_owner", "product_owner")),
    Column("work", "Own work", "the project's own work list or board, on the Board", ("product_owner", "developer")),
    Column("owners", "Owners", "who owns which part (CODEOWNERS, team folders, owners on items)", ("product_owner",)),
    Column("decisions", "Decisions", "a decisions log or hand-over notes", ("product_owner", "compliance")),
    Column("deploy", "Deploy target", "where it is deployed, as its files declare", ("it", "operations")),
    Column("sessions", "Agent sessions", "coding-agent sessions found in its folders", ("ai_architect", "developer")),
    Column("handoffs", "Hand-offs", "work handed to coding agents and whether it came back", ("developer",)),
)
FIX_ID = "status.scan"
STALE_DAYS = 7


def _has_folder(project: Any) -> bool:
    """A folder of the project, or Rihmasto's own mirror of its source (read when no folder is on this computer)."""
    try:
        return bool(project_origin.folders(project)) or project.path("repo.git").is_dir()
    except (OSError, ValueError, KeyError):
        return False


def applies(project: Any) -> bool:
    return not project.pid.startswith("_") and _has_folder(project)


def columns(project: Any) -> list[Column]:
    return list(COLUMNS) if applies(project) else []


def _board(pid: str, **q: str) -> str:
    return href(pid, "board", **q)


def no_folder(project: Any) -> bool:
    """Never scanned, and no folder of it on this computer (nor a mirror) to read: a scan would read nothing."""
    return project_scan.latest(project) is None and not project_scan.readable(project)


def _scan_cell(pid: str, s: dict[str, Any], folderless: bool = False) -> Cell:
    conf = s["confidence"]
    if conf == "none" and folderless:     # never scanned, nothing to read here: the folder first (sweep SW-board-3)
        return Cell("not_measured", label="no folder", why="never scanned, and no folder of it is on this computer: "
                    f"{project_scan.NO_FOLDER}, then scan it", evidence_href=href(pid, "overview"))
    if conf == "none":
        return Cell("not_measured", why="never scanned: Scan this project reads its folders and agents and feeds "
                    "the Board", evidence_href=href(pid, "overview"), fix=FIX_ID)
    if conf == "nothing":       # a scan that read no folder: scanning again reads nothing either (sweep SW-board-3)
        return Cell("not_measured", label="no folder", why=f"the scan read no folder: {project_scan.NO_FOLDER}, then "
                    "scan it", evidence_href=href(pid, "overview"))
    when = str(s.get("at") or "")[:10]
    if conf == "high":
        return Cell("ok", label=f"today ({s.get('id')})", why=s["said"], evidence_href=href(pid, "overview"))
    return Cell("look" if conf == "medium" else "not_measured", label=when,
                why=f"last scanned {when}: scan again for a current picture", evidence_href=href(pid, "overview"),
                fix=FIX_ID)


def _work_cell(pid: str, s: dict[str, Any]) -> Cell:
    st, counts = s.get("structure") or {}, s.get("counts") or {}
    total = sum(counts.values())
    return Cell("ok", count=total, label=f"{total - counts.get('done', 0)} open of {total}",
                why=f"{n(st.get('items', 0), 'item')} from the project's own lists, "
                    f"{n(len(st.get('boards') or []), 'board')} kept outside git", evidence_href=_board(pid))


def _owners_cell(pid: str, s: dict[str, Any]) -> Cell:
    rows = (s.get("structure") or {}).get("owners") or []
    owners = sorted({o for row in rows for o in (row.get("codeowners") or {}).get("owners") or []})
    return Cell("ok", count=len(owners) or None, label=f"{len(owners)} named" if owners else "on items",
                why="owners: " + (", ".join(owners[:6]) or "named on the items"),
                evidence_href=href(pid, "overview", area="owners"))


def _decisions_cell(pid: str, s: dict[str, Any]) -> Cell:
    rows = (s.get("structure") or {}).get("decisions") or []
    ids = sum(int(d.get("ids") or 0) for d in rows)
    hand = sum(int(d.get("handover_count") or 0) for d in rows)
    return Cell("ok", count=ids or hand, label=f"{ids} ids, {hand} hand-overs",
                why=f"{n(ids, 'decision id')} and {n(hand, 'hand-over note')}",
                evidence_href=href(pid, "overview", area="decisions"))


def _deploy_cell(pid: str, s: dict[str, Any]) -> Cell:
    labels = sorted({d.get("label") for d in s.get("deploy") or [] if d.get("label")})
    return Cell("ok", count=len(labels), label=", ".join(labels[:2]) + ("…" if len(labels) > 2 else ""),
                why="declared in its files: " + ", ".join(labels), evidence_href=href(pid, "overview", area="deploy"))


def _sessions_cell(pid: str, s: dict[str, Any]) -> Cell:
    se = s.get("sessions") or {}
    return Cell("ok", count=se.get("found"), label=f"{n(se.get('found') or 0, 'folder')}, {se.get('todos')} to-do",
                why=f"{n(se.get('sessions_read') or 0, 'session')} read: {n(se.get('todos') or 0, 'open to-do')}, "
                    f"{n(se.get('steps') or 0, 'next step')} in memory", evidence_href=_board(pid, group="source"))


OK_CELLS = {"work": _work_cell, "owners": _owners_cell, "decisions": _decisions_cell, "deploy": _deploy_cell,
            "sessions": _sessions_cell}


def _structure_cells(pid: str, s: dict[str, Any]) -> dict[str, Cell]:
    """Each structure column: missing (a gap that says how to add it) or what the scan found."""
    missing = {m["key"]: m for m in s.get("missing") or []}
    out: dict[str, Cell] = {}
    for key, ok in OK_CELLS.items():
        gap = missing.get(key)
        where = _board(pid) if key == "work" else href(pid, "overview", area=key)
        out[key] = Cell("gap", why=f"{gap['what']}: {gap['how']}", evidence_href=where) if gap else ok(pid, s)
    return out


def _handoff_cell(project: Any) -> Cell:
    try:
        rows = handoff_state.states(project)
    except (OSError, ValueError):
        return Cell("unavailable", why="the hand-offs could not be read")
    if not rows:
        return Cell("na", why="nothing was handed to a coding agent yet")
    stale = [r for r in rows if r["stale"]]
    inferred = [r for r in rows if r["inferred"] and not r["stale"]]
    if stale:
        return Cell("look", count=len(stale), label=f"{len(stale)} with nothing back",
                    why=stale[0]["said"], evidence_href=_board(project.pid))
    if inferred:
        return Cell("look", count=len(inferred), label=f"{len(inferred)} to link",
                    why=inferred[0]["said"], evidence_href=_board(project.pid))
    return Cell("ok", count=len(rows), label=f"{len(rows)} tracked", why=rows[0]["said"],
                evidence_href=_board(project.pid))


def cells(project: Any) -> dict[str, Cell]:
    s = project_scan.summary(project)
    folderless = not s["scanned"] and not project_scan.readable(project)
    out = {"scan": _scan_cell(project.pid, s, folderless), "handoffs": _handoff_cell(project)}
    if s["scanned"]:
        out.update(_structure_cells(project.pid, s))
    return out


PROVIDER = Provider(area="status", title="Project status", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "overview"), personas=("business_owner", "product_owner", "developer"))


# -- the fix: scan the projects whose picture is missing or old ----------------------------------------------------

def _wants_scan(project: Any) -> str | None:
    """Why the project wants a scan (never scanned, or how old), or None."""
    if project.meta.get("archived") or not applies(project):
        return None
    s = project_scan.summary(project)
    if s["confidence"] in ("none", "low") and not project_scan.readable(project):
        return None             # no folder here: a scan would read nothing (sweep SW-board-3)
    if s["confidence"] == "none":
        return "never scanned"
    if s["confidence"] == "low":
        return f"last scanned {str(s.get('at'))[:10]}"
    return None


def scan_fixes(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """One fix: scan every project whose picture is missing or over a week old (P2, a gap that hides one)."""
    projects = [project] if project is not None else list(factory.projects())
    why = {p.pid: w for p in projects if (w := _wants_scan(p))}
    if not why:
        return []
    never = sum(1 for w in why.values() if w == "never scanned")
    said = (f"{n(never, 'project')} never scanned, {len(why) - never} scanned over {STALE_DAYS} days ago: their own "
            "work, parts and deploy targets are not on the Board")
    return [fixes.Fix(id=FIX_ID, area="status", kind="scan", title="Scan the project: read its folders and agents "
                      "and feed the Board", op="scan_project", projects=list(why),
                      args={pid: {} for pid in why}, priority="P2", cause="never_scanned",
                      evidence={"said": said, "count": len(why), "href": "#/projects"},
                      writes={pid: ["scans/ in Rihmasto's own records of the project; nothing in its folders"]
                              for pid in why})]


fixes.register("status", scan_fixes)

__all__ = ["COLUMNS", "FIX_ID", "PROVIDER", "applies", "cells", "columns", "no_folder", "scan_fixes"]
