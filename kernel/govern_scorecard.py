"""Governance and delivery on the scorecard and in Rihma's suggestions (FR-GOV1).

- **The scorecard** (kernel/scorecard.py, area ``govern``): one column per governance area (kernel/govern.py
  ``AREAS``: Assessment, IT checks, Gnomon safety, Enforcement, Releases and destinations, Ledger and evidence,
  Catalogue, People in the loop), each cell the worst of the area's items on the project, with what is not as it
  should be in words, the area's own view as its evidence and the first fix among its items. On Rihmasto's own
  records only the ledger and the trace of its own feedback apply.
- **The fixes** (kernel/fixes.py): what Rihma can set up itself, each one fix across every project it fits,
  applied through the project's own route on one signed confirmation: turn on the IT checks a project's type needs
  (``apply_it_checks``) or run the ones never run (``run_it_checks``), file Gnomon's set-up or a high setting as a
  change for the team (``file_posture_suggestion``: nothing is written into the project's folder), review and hold
  changes entering production (``set_enforcement_preset``), require the answers of a check family a stage reviews or
  holds (``hitl_enforce``, one fix per family: ``govern.hitl.<family>``), anchor the ledger (``anchor_ledger``),
  check the destinations where something was delivered (``check_destinations``) and build a release's capability
  pack (``build_pack``). An assessment that is missing or old is the Data area's fix (``data.assessment``), and a CI
  that is not read is Health's: governance points at them and never offers a second one.

A fix's priority follows the area's mode: in an area a person set to enforce, a gap is P1 (it would note, review or
hold a change), otherwise P2 for a gap and P3 for an improvement; the enforced projects get their own fix id
(``<id>.enforced``) so neither priority is said of the other's projects. Importing this module registers both.
Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import fixes
from kernel import govern as g
from kernel.hitl import CHECK_FAMILIES
from kernel.scorecard import Cell, Column, Provider, href

AREA = "govern"
# fix id -> (area, kind, title, op, writes (relative to the project's folder), cause)
FIXES: dict[str, tuple[str, str, str, str, tuple[str, ...], str]] = {
    "govern.itops": ("itops", "itops_apply", "Turn on the IT checks their kind of solution needs", "apply_it_checks",
                     ("checks.json (the checks turned on, with their schedule)",), "itops_missing"),
    "govern.itops.run": ("itops", "itops_run", "Run the IT checks that never ran", "run_it_checks",
                         ("checks/results.json",), "not_run"),
    "govern.posture.init": ("posture", "posture_init", "File Gnomon's set-up as a change for the team",
                            "file_posture_suggestion", ("canon (a change card)", "gnomon_posture.json"),
                            "posture_init"),
    "govern.posture.high": ("posture", "posture_high", "File the most important Gnomon setting as a change",
                            "file_posture_suggestion", ("canon (a change card)", "gnomon_posture.json"),
                            "posture_high"),
    "govern.enforce": ("enforcement", "enforce_production", "Review and hold changes entering production",
                       "set_enforcement_preset", ("enforcement.json",), "enforce_production"),
    "govern.anchor": ("ledger", "anchor_ledger", "Anchor the record of events", "anchor_ledger",
                      ("ledger.jsonl (who anchored)", "ledger.jsonl.anchors"), "ledger_anchor"),
    "govern.running": ("delivery", "check_running", "Check where it was delivered", "check_destinations",
                       ("ops/probes.jsonl", "ops/destinations.json"), "running_unknown"),
    "govern.pack": ("catalogue", "build_pack", "Build the capability pack of the latest release", "build_pack",
                    ("packs.json", "releases/<n>/capability-pack.json"), "pack_missing"),
}
# People in the loop: one fix per check family (each row requires its own family; one shared fix would carry only the
# last family's arguments), each with its own cause so the suggestion hub keeps every one.
FIXES.update({f"govern.hitl.{fam}": ("hitl", f"hitl_require_{fam}",
                                      f"Require {fam} answers where a stage reviews or holds {fam} changes",
                                      "hitl_enforce", ("hitl.json (the family's level)",), f"hitl_advised_{fam}")
              for fam in CHECK_FAMILIES})


def columns(project: Any) -> list[Column]:
    """Every area, in the same order on every project; on Rihmasto's own records only its record of events and the
    trace of its own feedback apply, the others read as not applicable."""
    return [Column(k, m["title"], m["question"], tuple(m["personas"])) for k, m in g.AREAS.items()]


def _label(a: dict[str, Any], count: int | None) -> str:
    rows = a["items"]
    if count:
        label = f"{count} of {len(rows)}"
    elif a["state"] == "ok":
        label = f"{len(rows)} ok"
    else:
        label = next(r["now"] for r in rows if r["state"] == a["state"])[:40]
    return label + (" · enforced" if a["mode"]["mode"] == "enforce" else "")


def _evidence(project: Any, key: str, view: str) -> str:
    if project.pid.startswith("_") and key == "delivery":
        return "#/feedback"          # Rihmasto's own feedback, followed to running here
    return "#/catalogue" if view == "catalogue" else href(project.pid, view, govern=key)


def _cell(project: Any, key: str) -> Cell:
    a = g.area(project.factory, project, key)
    rows = a["items"]
    if not rows:
        return Cell("na", why=a["said"])
    count = sum(1 for r in rows if r["state"] in g.PROBLEM) or None
    fix = next((r["fix"] for r in rows if r["fix"] and r["state"] in (*g.PROBLEM, "suggested")), None)
    return Cell(a["state"], count=count, label=_label(a, count), why=a["said"],
                evidence_href=_evidence(project, key, a["view"]), fix=fix)


def cells(project: Any) -> dict[str, Cell]:
    return {c.key: _cell(project, c.key) for c in columns(project)}


PROVIDER = Provider(area=AREA, title="Governance and delivery", columns=columns, cells=cells,
                    href=lambda pid: "#/govern", personas=("compliance", "it", "business_owner", "operations",
                                                           "developer"))


def _priority(state: str, enforced: bool) -> str:
    if enforced and state in ("failing", "gap", "look"):
        return "P1"
    return "P2" if state in ("failing", "gap") else "P3"


def _said(fid: str, hits: list[tuple[Any, dict[str, Any]]]) -> str:
    names = "; ".join(f"{p.meta.get('title') or p.pid} ({r['now']})" for p, r in hits[:4])
    more = f" and {len(hits) - 4} more" if len(hits) > 4 else ""
    return f"{len(hits)} project{'s' if len(hits) != 1 else ''}: {names}{more}."


def _areas_of(p: Any) -> list[str]:
    """The areas whose items carry a governance fix on this project."""
    keys = sorted({spec[0] for spec in FIXES.values()})
    if p.pid.startswith("_"):
        keys = [k for k in keys if k in ("ledger", "delivery")]
    if not p.path("envs").is_dir():
        keys = [k for k in keys if k != "delivery"]   # its only fix checks where something was delivered
    return keys


def _found(factory: Any, projects: list[Any]) -> dict[tuple[str, bool], list[tuple[Any, dict[str, Any]]]]:
    """Each governance fix the items name, by its id and whether the area is enforced, with the projects' items."""
    found: dict[tuple[str, bool], list[tuple[Any, dict[str, Any]]]] = {}
    for p in (p for p in projects if not p.meta.get("archived")):
        for key in _areas_of(p):
            enforced = g.mode(factory, p, key)["mode"] == "enforce"
            for r in g.items(factory, p, key):
                if r["fix"] in FIXES and r["state"] in (*g.PROBLEM, "suggested"):
                    found.setdefault((r["fix"], enforced), []).append((p, r))
    return found


def provide(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """The governance fixes now: one per kind (and per mode), across the projects it fits."""
    projects = [project] if project is not None else list(factory.projects())
    out = []
    for (fid, enforced), hits in sorted(_found(factory, projects).items()):
        _, kind, title, op, writes, cause = FIXES[fid]
        pids = [p.pid for p, _ in hits]
        out.append(fixes.Fix(
            id=fid + (".enforced" if enforced else ""), area=AREA, kind=kind, title=title, op=op, projects=pids,
            args={p.pid: dict(r.get("fix_args") or {}) for p, r in hits},
            priority=_priority(g.worst([r for _, r in hits]), enforced), cause=cause,
            evidence={"said": _said(fid, hits), "count": len(hits), "href": "#/govern"},
            writes={pid: [f"projects/{pid}/{w}" for w in writes] for pid in pids}))
    return out


fixes.register(AREA, provide)


def resolve(factory: Any, project: Any, rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each item's fix as Rihma suggests it now on this project (kernel/fixes_hub.py, one per cause): the item's
    own fix, or the one that won its cause, or none. Returns fix id -> the fix as the hub serves it, and rewrites
    each row's ``fix`` to that id (or None, keeping its Ask Rihma line)."""
    from kernel import fixes_hub

    every, _ = fixes.collect(factory, project)
    cause_of = {f.id: f.cause for f in every}
    for fix_id, spec in FIXES.items():
        cause_of.setdefault(fix_id, spec[5])
        cause_of.setdefault(fix_id + ".enforced", spec[5])
    served = fixes_hub.suggest(factory, project)
    by_id = {f["id"]: f for f in served if f.get("id")}
    by_cause = {f["cause"]: f for f in served if f.get("cause")}
    kept: dict[str, dict[str, Any]] = {}
    for r in rows:
        fid = r.get("fix")
        if not fid:
            continue
        got = by_id.get(fid) or by_id.get(fid + ".enforced") or by_cause.get(cause_of.get(fid, ""))
        r["fix"] = got["id"] if got else None
        if got:
            kept[got["id"]] = got
    return kept


__all__ = ["AREA", "FIXES", "PROVIDER", "cells", "columns", "provide", "resolve"]
