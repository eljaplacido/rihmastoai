"""Insights for a coding agent over MCP, read through a persona's lens (M-194, FR-INS2-AC-11).

``rihma_insights`` used to give only the figures per dimension; an agent working for a product owner, operations or
compliance had no way to read what that role asks. ``for_agent(factory, pid, persona)`` gives the persona's lens on
the project (kernel/insights_lens.py, each of the eight lenses): each question's answer, its state, its figure, the
one action that moves the needle most (label and where), and "Now vs should" in one line. Compact and plain: no
rows beyond the first five per question, no grid. Not measured is said with why, never as 0. Reading only.
"""

from __future__ import annotations

from typing import Any

ROWS = 5


def _action(a: Any) -> dict[str, Any] | None:
    if not isinstance(a, dict):
        return None
    return {k: a.get(k) for k in ("label", "href", "op", "kind", "fix") if a.get(k) is not None}


def _question(q: dict[str, Any]) -> dict[str, Any]:
    return {"id": q.get("id"), "question": q.get("question"), "answer": q.get("answer"), "state": q.get("state"),
            "impact": q.get("impact"), "figure": q.get("figure"),
            "rows": [{k: r.get(k) for k in ("label", "value", "state", "why", "href") if r.get(k) is not None}
                     for r in (q.get("rows") or [])[:ROWS]],
            "action": _action(q.get("action")), "ask": q.get("ask")}


def _now_vs_should(matrix: Any) -> dict[str, Any] | None:
    if not isinstance(matrix, dict):
        return None
    whole = next((r for r in matrix.get("rows") or [] if r.get("kind") == "project"), None)
    cells = whole.get("cells") or {} if whole is not None else {}
    perspectives = [{"key": c["key"], "label": c["label"], "state": cells[c["key"]].get("state"),
                     "reason": cells[c["key"]].get("reason")}
                    for c in matrix.get("columns") or [] if c["key"] in cells]
    return {"line": matrix.get("line"), "worst": whole.get("worst") if whole is not None else None,
            "perspectives": perspectives}


def for_agent(factory: Any, pid: str, persona: str | None) -> dict[str, Any]:
    """The persona's lens on one project, for an agent: its questions answered and the next action each."""
    from kernel import insights_lens
    from kernel.people import PERSONAS

    if persona is not None and persona not in PERSONAS:
        raise ValueError(f"persona is one of {', '.join(PERSONAS)}")
    project = factory.project(pid)
    m = insights_lens.lens(factory, persona, project)
    measured_at = m.get("measured_at") or (m.get("grid") or {}).get("measured_at") or factory.clock.stamp()
    return {"persona": persona, "lens": m["lens"], "title": m["title"], "project": pid, "line": m["line"],
            "now_vs_should": _now_vs_should(m.get("matrix")), "measured_at": measured_at,
            "lenses": [x["id"] for x in m["lenses"]], "questions": [_question(q) for q in m["questions"]],
            "how": "Each answer is read from the records by rule; 'not measured' says why and how to measure it."}


__all__ = ["for_agent"]
