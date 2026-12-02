"""Health's scorecard (FR-SCO1, kernel/scorecard.py; FR-HLT1): each project's checks now against the checks its
kind of project should have, each cell said by its cause.

The columns are the kinds of check suggested for the project's type (kernel/checks/recommend.py) and any other
kind it has enabled. A kind enabled reads its last result through its cause (kernel/health_causes.py): a real
failure is failing; a value that may be a real key needs a look; a setup gap (CI not read, tests run from the wrong
folder, a tool missing, never run) is not measured, with what to do, never a pass; a pass, or hits all judged not
secret, is ok (with how many were judged). A suggested kind that is not enabled is a gap. Each cell's fix is the
Health fix that moves it (kernel/health_fixes.py), and its evidence opens Health's Explain drawer on that check.

Reading only: the checks' own records (checks.json, checks/results.json, checks/hits), never a run.
"""

from __future__ import annotations

from typing import Any

from kernel.checks import catalogue
from kernel.checks import store as cstore
from kernel.checks.recommend import for_project
from kernel.scorecard import Cell, Column, Provider, href, worst

# Who looks at a kind first (the persona lens of the Health map): compliance the secrets and the supply chain, IT
# the pipeline and what runs, the developer the tests.
PERSONAS: dict[str, tuple[str, ...]] = {
    "tests": ("developer",), "ci": ("it", "developer"), "secrets": ("compliance", "it"),
    "dependencies": ("compliance", "developer"), "licences": ("compliance",), "sbom": ("compliance",),
    "security_gate": ("compliance", "it"), "probe": ("operations", "it"), "destinations": ("operations", "it"),
    "executions": ("operations",),
}


def _kinds(project: Any) -> tuple[list[str], dict[str, list[str]]]:
    """The kinds to show, suggested first, and the enabled check keys of each kind."""
    on = cstore.enabled(project)
    by_kind: dict[str, list[str]] = {}
    for key, entry in sorted(on.items()):
        by_kind.setdefault(str(entry.get("kind") or key.split(":")[0]), []).append(key)
    suggested = for_project(project, on)["kinds"]
    return suggested + [k for k in by_kind if k not in suggested], by_kind


def columns(project: Any) -> list[Column]:
    if project.pid.startswith("_"):
        return []   # Rihmasto's own records: its checks are its CI's
    known = catalogue()
    kinds, _ = _kinds(project)
    return [Column(k, known[k].label if k in known else k, known[k].what if k in known else "", PERSONAS.get(k, ()))
            for k in kinds]


def _label(row: dict[str, Any]) -> str:
    """A cell's few words: what was judged on a pass, the realness of a failure, the cause of a setup gap."""
    judged = row.get("judged") or {}
    cause = row.get("cause") or {}
    if row["state"] == "ok":
        return f"ok, {judged['noise']} judged" if judged.get("noise") else "ok"
    if row["state"] == "look":
        n = judged.get("look") or 0
        return f"{n} to look at" if n else "needs a look"
    if row["state"] == "failing":
        return f"{judged['real']} real" if judged.get("real") else "failed"
    return {"not_run": "never run", "ci_repo_unknown": "not linked", "tests_wrong_folder": "wrong folder",
            "tests_missing_deps": "packages missing", "secrets_unjudged": "not judged", "no_code": "no code",
            "tool_missing": "tool missing", "deps_no_manifest": "no manifest"}.get(cause.get("id", ""), "not measured")


def _cell(project: Any, rows: list[dict[str, Any]], fixes: list[Any]) -> Cell:
    """One kind's cell: the worst of its checks, said by its cause, with the fix that moves it."""
    from kernel.health_fixes import fix_for

    state = worst(r["state"] for r in rows)
    hit = [r for r in rows if r["state"] == state]
    row = hit[0]
    cause = row.get("cause") or {}
    said = str((row.get("last") or {}).get("summary") or ("enabled, not run yet" if row.get("verdict") is None
                                                          else ""))
    if row.get("judged") and row["kind"] == "secrets":      # as people's marks say it now, not as the scan did
        from kernel.checks.secret_hits import said as hits_said

        said = hits_said(row["judged"])
    why = f"{cause['title']}: {said}" if cause else said
    label = f"{len(hit)} of {len(rows)}" if len(rows) > 1 else _label(row)
    return Cell(state, count=len(hit) if len(rows) > 1 else None, label=label, why=why,
                evidence_href=href(project.pid, "checks", explain=row["check"]), fix=fix_for(project, row, fixes))


def cells(project: Any) -> dict[str, Cell]:
    from kernel import health_causes as hc
    from kernel.health_fixes import provide

    kinds, by_kind = _kinds(project)
    fixes = provide(project.factory, project)
    on = cstore.enabled(project)
    out = {}
    for kind in kinds:
        if kind in by_kind:
            out[kind] = _cell(project, [hc.check_row(project, key, on[key]) for key in by_kind[kind]], fixes)
            continue
        out[kind] = _gap(project, kind, hc.has_code(project))
    return out


def _gap(project: Any, kind: str, can: bool) -> Cell:
    """A suggested kind that is off: missing, with the fix that enables it; on a project with no code yet,
    unavailable, saying so (nothing could run)."""
    from kernel import health_causes as hc

    known = catalogue()
    label = known[kind].label if kind in known else kind
    if not can:
        return Cell("unavailable", label="no code yet", why=f"{label}: {hc.CAUSES['no_code'].means} "
                                                            f"{hc.CAUSES['no_code'].fix}",
                    evidence_href=href(project.pid, "checks"))
    from kernel.health_fixes import PLAIN

    return Cell("gap", why=f"this kind of project should check {PLAIN.get(kind, label)}, and it is off",
                evidence_href=href(project.pid, "checks", explain=kind), fix=f"health.enable.{kind}")


PROVIDER = Provider(area="health", title="Health", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "checks"), personas=("it", "developer", "compliance", "operations"))

# Health's fixes register with kernel/fixes.py when this area is loaded (kernel/scorecard.py AREAS).
from kernel import health_fixes as _health_fixes  # noqa: E402,F401
