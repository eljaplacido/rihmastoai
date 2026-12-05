"""The Live map's spec node (FR-LMP1-AC-1): what the contract holds and what of it is proven, with the one next step.

kernel/mycelium.py draws the spec node from this. By rule, from the records, reading only:

- the compiled contract's requirements, and its criteria by their evidence (kernel/status.py ``evidence``):
  verified (a passing gate proved it), with a test that names it but no gate yet, and untested (no test names it).
  When the project's tests cannot be read the criteria are not measured, said so, never 0 and never untested;
- the alignment with the project's repository (kernel/alignment_records.py): the gaps nobody accepted or rejected yet
  and the requirements proposed from the repository that nobody accepted or rejected yet.

The node is attention when criteria are untested, gaps wait on a decision or proposals wait (with a contract or
without one), and its ``why_missing`` names the single next step with its place: accepting the proposed requirements
(Alignment), deciding the open gaps (Alignment), writing tests for the untested criteria (Spec); with no contract and
no reading of the repository, Read the repository (``align_scan``). A project whose code Rihmasto builds itself
finishes its intake instead.
"""

from __future__ import annotations

from typing import Any

from kernel.alignment_suggest import plural as _plural


def _evidence(project: Any) -> dict[str, int] | None:
    """Criteria by their evidence, or None when the project's tests cannot be read (not measured)."""
    if not project.path("repo.git").exists():
        return None
    from kernel import status

    try:
        rows = status.evidence(project)
    except (OSError, ValueError, KeyError, RuntimeError):
        return None
    out = {"verified": 0, "claimed": 0, "untested": 0}
    for r in rows:
        k = r["state"] if r["state"] in ("verified", "claimed") else "untested" if r["kind"] == "test" else None
        if k:
            out[k] += 1
    return out


def _alignment(project: Any) -> dict[str, Any]:
    """Whether the repository was read, the open gaps, and the requirements proposed and not yet decided."""
    from kernel import alignment_records as ar

    if not ar.applies(project):
        return {"applies": False, "scanned": False, "gaps": 0, "proposed": 0}
    found = project.read(ar.SCAN) or {}
    if not found:
        return {"applies": True, "scanned": False, "gaps": 0, "proposed": 0}
    decided = ar.decisions(project)
    items = (found.get("proposal") or {}).get("items") or []
    proposed = [i for i in items if i.get("group") == "requirements"
                and ar.status_of(i, decided.get(i["id"])) == "open"]
    gaps = [g for g in ar.open_gaps(project) if ar.status_of(g, decided.get(g["id"])) == "open"]   # undecided only
    return {"applies": True, "scanned": True, "gaps": len(gaps), "proposed": len(proposed)}


def _sub(reqs: int, ev: dict[str, int] | None, al: dict[str, Any]) -> str:
    if not reqs:
        bits = [f"No contract · {_plural(al['proposed'], 'requirement')} proposed" if al["proposed"] else
                "No contract yet"]
    elif ev is None:
        bits = [_plural(reqs, "req"), "criteria not measured"]
    else:
        bits = [_plural(reqs, "req"), f"{ev['verified']} verified"] + (
            [f"{ev['claimed']} with a test"] if ev["claimed"] else []) + [f"{ev['untested']} untested"]
    if al["gaps"]:
        bits.append(_plural(al["gaps"], "open gap"))
    return " · ".join(bits)


def next_step(pid: str, reqs: int, ev: dict[str, int] | None, al: dict[str, Any]) -> tuple[str | None, str, str | None]:
    """(the step in words, its route, the operation Ask Rihma proposes for it); no step when nothing waits."""
    align, spec = f"#/p/{pid}/align", f"#/p/{pid}/spec"
    if al["proposed"]:
        return (f"Accept {_plural(al['proposed'], 'requirement')} proposed from your repository (or reject what is "
                "not meant).", align, None)
    if al["gaps"]:
        return f"Decide {_plural(al['gaps'], 'open alignment gap')}: accept each as work, or reject it.", align, None
    if ev and ev["untested"]:
        return (f"Write tests for {_plural(ev['untested'], 'untested criterion')} (a test named after each "
                "criterion's id).", spec, None)
    if reqs:
        return None, spec, None
    if al["applies"] and not al["scanned"]:
        return ("No contract yet and the repository was not read: Read the repository, and Rihmasto proposes its "
                "requirements from it.", align, "align_scan")
    if al["applies"]:
        return "No contract yet: the repository proposed no requirement; add one on the Spec.", spec, None
    return "No compiled contract yet: finish the intake, and the spec is compiled into the contract.", spec, None


def spec_node(project: Any, pid: str) -> dict[str, Any]:
    """The spec node of the Live map, its state and its next step."""
    from kernel.mycelium import _node

    contract = project.read("contract.json", None) or {}
    reqs, tasks = contract.get("requirements") or [], contract.get("tasks") or []
    ev = _evidence(project) if reqs else None
    al = _alignment(project)
    why, route, op = next_step(pid, len(reqs), ev, al)
    waits = reqs or al["proposed"] or al["gaps"]        # something to prove or decide: attention, not a blind spot
    state = "attention" if waits and why else ("healthy" if reqs else "missing")
    return _node("spec", "core", "Spec & contract", _sub(len(reqs), ev, al), state,
                 ["concept", "compliance", "delivery"], route=route, why_missing=why,
                 ask="What is covered by the current spec and contract, and what gaps exist?",
                 metrics={"requirements": len(reqs), "tasks": len(tasks),
                          **({"criteria": ev} if ev is not None else {"criteria": "not measured"}),
                          "open_gaps": al["gaps"], "proposed": al["proposed"], "next_op": op})


__all__ = ["next_step", "spec_node"]
