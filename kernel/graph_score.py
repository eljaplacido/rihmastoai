"""The Knowledge graph's scorecard and fixes (FR-SCO1, FR-FIX1, FR-GRV2): is each project's knowledge captured?

One row per project (Rihmasto's own records excluded), five columns, each read from the project's graph and the
context it holds (kernel/graph_view.py ``project_found``; kernel/graph_gaps.py ``facts``):

- **Records**: Rihmasto's own records of the project: ok with their count; missing when only the starter records
  adoption added stand while its repository has three areas or more (fix: read the repository for alignment);
- **Areas**: the repository read by area: ok with how many; not measured, with the fix that reads them, for an
  adopted project never read; not applicable to a project with no repository;
- **Busy areas traced**: the product's areas that changed in 30 days with nothing placed in them: ok at none,
  needs a look with how many (fix: one change naming them, for the deciders);
- **Traced to tests**: requirements in force and the project's own rules that a test checks: ok when all are,
  needs a look with how many are not, not measured when there is nothing that could be tested;
- **Own rules read**: the project's own rules (kernel/native_sources.py): ok with their count; suggested, with
  where to map them, for an adopted project whose own sources are not mapped yet; missing when mapped and never
  read (fix: read them).

Every cell's evidence opens the project's Knowledge graph in the mode that shows it. The same rules are the area's
provider of fixes (registered here with kernel/fixes.py), so a cell's fix is the fix Rihma suggests. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel import fixes, graph_gaps
from kernel.scorecard import Cell, Column, Provider, href

COLUMNS = (
    Column("records", "Records", "Rihmasto's own records of the project, beyond the starter ones",
           ("product_owner", "business_owner")),
    Column("areas", "Areas", "the code read by area, so records can be placed", ("developer", "it")),
    Column("busy", "Busy areas traced", "areas that changed in 30 days have something captured",
           ("product_owner", "developer")),
    Column("traced", "Traced to tests", "what can be tested is tested", ("developer", "compliance")),
    Column("own_rules", "Own rules read", "the rules the project's own files state, read into Rihmasto",
           ("product_owner", "end_user")),
)


def columns(project: Any) -> list[Column]:
    return [] if project.pid.startswith("_") else list(COLUMNS)


def _graph(pid: str, cluster: str = "", layers: str = "") -> str:
    return href(pid, "graph", **({"cluster": cluster} if cluster else {}), **({"layers": layers} if layers else {}))


FID = graph_gaps.fix_id


def _records(pid: str, f: dict[str, Any], fired: dict[str, Any]) -> Cell:
    if "starter_only" in fired:
        return Cell("gap", count=f["governed"], label=f"{f['governed']} starter",
                    why=f"only the starter records from adoption, while the code has {f['areas']} areas",
                    evidence_href=_graph(pid, "kind"), fix=FID("starter_only"))
    return Cell("ok", count=f["governed"], label=str(f["governed"]), why=f"{f['governed']} of Rihmasto's own records",
                evidence_href=_graph(pid, "kind"))


def _areas(pid: str, f: dict[str, Any], fired: dict[str, Any]) -> Cell:
    if f["areas_read"]:
        return Cell("ok", count=f["areas"], label=str(f["areas"]), why=f"{f['areas']} areas read",
                    evidence_href=_graph(pid, "area"))
    if f["adopted"]:
        return Cell("not_measured", why="the code was never read by area", evidence_href=_graph(pid),
                    fix=FID("areas_not_read"))
    return Cell("na", why="it has no code of its own to read by area")


def _busy(pid: str, f: dict[str, Any], fired: dict[str, Any]) -> Cell:
    busy = f["active_uncaptured"]
    if not f["areas_read"]:
        return Cell("not_measured", why="its areas are not read, so what changed is not known",
                    evidence_href=_graph(pid), fix=FID("areas_not_read") if f["adopted"] else None)
    if busy:
        return Cell("look", count=len(busy), label=f"{len(busy)} untraced",
                    why="changed in 30 days with nothing traced: " + ", ".join(a for a, _ in busy[:4]),
                    evidence_href=_graph(pid, "area", "areas,gaps,governed"), fix=FID("active_uncaptured"))
    return Cell("ok", count=0, label="all traced", why="every busy area has something captured",
                evidence_href=_graph(pid, "area"))


def _traced(pid: str, f: dict[str, Any], fired: dict[str, Any]) -> Cell:
    testable = f["requirements"] + f["rules"]
    untested = f["untested"] + (f["rules"] - f["rules_tested"])
    if not testable:
        return Cell("not_measured", why="no requirement in force and no project rule to trace yet",
                    evidence_href=_graph(pid))
    if untested:
        ask = fired.get("untested") or {}
        return Cell("look", count=untested, label=f"{testable - untested} of {testable}",
                    why=f"{untested} of {testable} that can be tested have no test",
                    evidence_href=href(pid, "graph", issues="1"), fix=FID("untested") if ask.get("op") else None)
    return Cell("ok", count=testable, label=f"{testable} of {testable}",
                why=f"all {testable} that can be tested are tested", evidence_href=_graph(pid))


def _own_rules(pid: str, f: dict[str, Any], fired: dict[str, Any]) -> Cell:
    if f["rules"]:
        return Cell("ok", count=f["rules"], label=str(f["rules"]), why=f"{f['rules']} rules read",
                    evidence_href=_graph(pid, "area", "native,areas"))
    if "sources_unread" in fired:
        return Cell("gap", why=fired["sources_unread"]["said"], evidence_href=href(pid, "overview"),
                    fix=FID("sources_unread"))
    if "sources_unmapped" in fired:
        return Cell("gap", why=fired["sources_unmapped"]["said"], evidence_href=href(pid, "overview"),
                    fix=FID("sources_unmapped"))
    if f["adopted"]:
        return Cell("suggested", why="its own sources are not mapped yet: the Overview's sources panel proposes them, "
                                     "or ask Rihma where it keeps its requirements",
                    evidence_href=href(pid, "overview"))
    return Cell("na", why="it has no code whose rules could be read")


CELLS = {"records": _records, "areas": _areas, "busy": _busy, "traced": _traced, "own_rules": _own_rules}


def cells(project: Any) -> dict[str, Cell]:
    from kernel.graph_view import project_found

    found = project_found(project)
    if found is None:
        why = "its graph cannot be measured now: its records disagree with its ledger"
        return {c.key: Cell("not_measured", why=why, evidence_href=_graph(project.pid)) for c in COLUMNS}
    f = graph_gaps.facts(project, found)
    fired = {r["kind"]: r for r in graph_gaps.rules(project, f)}
    return {key: make(project.pid, f, fired) for key, make in CELLS.items()}


PROVIDER = Provider(area="graph", title="Knowledge", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "graph"), personas=("product_owner", "developer", "business_owner"))
fixes.register(graph_gaps.AREA, graph_gaps.provide)

__all__ = ["COLUMNS", "PROVIDER", "cells", "columns"]
