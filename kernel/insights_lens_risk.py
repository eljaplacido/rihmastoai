"""The business owner's "Which projects are at risk, and why?" across the projects (FR-INS2 with FR-PST1).

At risk is the one state (kernel/project_state.py) the header's Track pill, the Track view, the At risk tile and Ask
Rihma read: the projects it says are at risk or off track lead, each with its first reason. The scorecard's areas
that need something (a value to look at, a gap not measured) follow, said as needing something, never as at risk.
A project its state cannot measure yet (no approved plan, or no check that measured) is counted as not measured
(FR-PST1-AC-7).
"""

from __future__ import annotations

from typing import Any


def _states(ctx: Any, rows: list[dict[str, Any]]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """(the scorecard row, its one state) of each project the state could be read for, in the grid's order."""
    from kernel import project_state

    out = []
    for r in rows:
        try:
            out.append((r, project_state.state(ctx.factory.project(r["project"]))))
        except (KeyError, OSError, ValueError):
            continue
    return out


def _unmeasured(states: list[tuple[dict[str, Any], dict[str, Any]]], of: int) -> str:
    """" 2 of 3 projects are not measured yet (...)." or "" when every project's state measured."""
    n = sum(1 for _, st in states if st["state"] == "not_measured")
    if not n:
        return ""
    return (f" {n} of {of} project{'s are' if of != 1 else ' is'} not measured yet (no approved plan, or no check "
            "that measured).")


def across(ctx: Any, rows: list[dict[str, Any]]) -> dict[str, Any]:
    from kernel import insights_lens as lens

    grid = ctx.grid
    states = _states(ctx, rows)
    risky = [(r, st) for r, st in states if st["risky"]]
    out = [lens._row(r["title"], f"{st['state'].replace('_', ' ').capitalize()}: {st['reasons'][0]['why']}",
                     state="failing", why=st["reasons"][0]["why"], href=f"#/p/{r['project']}/track",
                     project=r["project"], area="track") for r, st in risky]
    held = {r["project"] for r, _ in risky}
    bad = [r for r in rows if r["worst"] in lens.PROBLEMS and r["project"] not in held]
    for r in bad:
        col, cell = lens._worst_cell(r, grid["columns"])
        out.append(lens._row(r["title"], f"{col['label']}: {lens._said(cell)}", state=r["worst"], why=cell["why"],
                             href=f"#/p/{r['project']}/insights", project=r["project"], area=col["key"]))
    first = risky[0] if risky else None
    said = (f"{len(risky)} of {len(rows)} projects are at risk, as their Track says. First: {first[0]['title']}, "
            f"{first[1]['reasons'][0]['why']}." if first else "No project is at risk, as their Track says.")
    said += _unmeasured(states, len(rows))
    if bad:
        said += f" {len(bad)} more need something in their areas; first: {out[len(risky)]['label']}, " \
                f"{out[len(risky)]['value']}."
    return lens._q("risk", "Which projects are at risk, and why?", said,
                   state="failing" if risky else "look" if bad else "ok", impact=lens.line(grid),
                   figure={"value": len(risky), "of": len(rows)}, rows=out,
                   action=lens._fix_action(lens.first_fix(ctx)))
