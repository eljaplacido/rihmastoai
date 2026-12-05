"""Data and context on the scorecard and in Rihma's suggestions (FR-DAT1): each project's sources now, against
read, fresh and whole as they should be.

- **The scorecard** (kernel/scorecard.py, area ``data``): one column per source that is a column
  (kernel/data_sources.py ``SOURCES``: where it came from, its code, what its code holds, its own plans, the code
  review, its record of events). A source read within the week is ok; one older than a week, or read at a revision
  the code has since moved past, needs a look; one never read is missing; a broken ledger chain is failing; own
  plans that nobody mapped are not measured. Each cell's evidence is the project's Context view with that source
  open in the drill drawer.
- **The fixes** (kernel/fixes.py): a source that is old, behind or missing and that a signed operation reads again
  is a fix, one per source kind across every project it fits: ``data.<source>`` (read it again: P3, an improvement)
  and ``data.<source>.missing`` (read it for the first time: P2, a gap that hides one). Applying it runs that
  operation on each project as its own button would (sync the code, read the structure, read its own plans,
  assess it).

Importing this module registers both, so the cockpit, Ask Rihma and GET /api/fixes see the same suggestions.
Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import data_sources as ds
from kernel import fixes
from kernel.scorecard import Cell, Column, Provider, href

AREA = "data"
PERSONAS: dict[str, tuple[str, ...]] = {
    "origin": ("business_owner", "product_owner"), "repository": ("developer", "it"),
    "structure": ("developer", "ai_architect"), "own_plans": ("product_owner", "developer"),
    "assessment": ("developer", "compliance"), "ledger": ("compliance", "operations", "it"),
    "material": ("developer", "ai_architect"), "conventions": ("ai_architect", "developer"),
}
WRITES = {
    "repository": ["repo.git (the upstream fetched again; main is not moved)", "adopted.json (last sync)"],
    "structure": ["alignment/scan.json"], "own_plans": ["native_read.json"],
    "assessment": ["assessments/AS-<n>.json"],
    "material": ["material.json", "material.md"], "conventions": ["agent_context.json"],   # FR-DAT2-AC-1
}
TITLES = {
    "repository": ("Sync their code from where it lives", "Sync its code for the first time"),
    "structure": ("Read what their code holds again", "Read what their code holds"),
    "own_plans": ("Read their own plans again", "Read their own plans"),
    "assessment": ("Assess their code again", "Assess their code for the first time"),
    # taken once: offered only when the code moved on since they were read (kernel/data_reread.py, FR-DAT2-AC-1)
    "material": ("Read their folder map again", "Read their folder map"),
    "conventions": ("Read their AI tool rules again", "Read their AI tool rules"),
}


def columns(project: Any) -> list[Column]:
    if project.pid.startswith("_"):
        return []   # Rihmasto's own records: its ledger is on the Data page's ledgers list
    return [Column(r["id"], r["plain"], ds.BY_ID[r["id"]].label, PERSONAS.get(r["id"], ()))
            for r in ds.sources(project) if r["column"]]


def cells(project: Any) -> dict[str, Cell]:
    out = {}
    for r in ds.sources(project):
        if not r["column"]:
            continue
        count = r.get("count") if isinstance(r.get("count"), int) and r["state"] != "ok" else None
        out[r["id"]] = Cell(r["state"], count=count, label=r["cell"], why=r["why"],
                            evidence_href=href(project.pid, "context", source=r["id"]), fix=r["fix"])
    return out


PROVIDER = Provider(area=AREA, title="Data and context", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "context"),
                    personas=("business_owner", "product_owner", "developer", "it", "compliance", "ai_architect"))


def _said(sid: str, missing: bool, found: list[tuple[Any, dict[str, Any]]]) -> str:
    names = "; ".join(f"{p.meta.get('title') or p.pid} ({r['cell']}, {r['age_said']})" for p, r in found[:4])
    more = f" and {len(found) - 4} more" if len(found) > 4 else ""
    what = ds.BY_ID[sid].plain.lower()
    if missing:
        return f"{ds.plural(len(found), 'project')}: {what} never read: {names}{more}."
    return f"{ds.plural(len(found), 'project')}: {what} older than a week or behind the code: {names}{more}."


def provide(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """The data area's fixes: one per source kind (and whether it is missing), across the projects it fits."""
    projects = [project] if project is not None else factory.projects()
    found: dict[str, list[tuple[Any, dict[str, Any]]]] = {}
    for p in projects:
        if p.pid.startswith("_") or p.meta.get("archived"):
            continue
        for r in ds.sources(p):
            if r["fix"]:
                found.setdefault(r["fix"], []).append((p, r))
    out = []
    for fid, hits in sorted(found.items()):
        sid = fid.split(".")[1]
        missing = fid.endswith(".missing")
        op = ds.REREAD[sid][0]
        pids = [p.pid for p, _ in hits]
        out.append(fixes.Fix(
            id=fid, area=AREA, kind=f"reread_{sid}", title=TITLES[sid][1 if missing else 0], op=op, projects=pids,
            args={pid: {} for pid in pids}, priority="P2" if missing else "P3", cause=f"data_{sid}",
            evidence={"said": _said(sid, missing, hits), "count": len(hits), "href": "#/data"},
            writes={pid: [f"projects/{pid}/{w}" for w in WRITES[sid]] for pid in pids}))
    return out


fixes.register(AREA, provide)

__all__ = ["AREA", "PROVIDER", "cells", "columns", "provide"]
