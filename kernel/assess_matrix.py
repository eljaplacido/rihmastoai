"""Where an assessment's risks are (M-012 A, FR-ITR1): the failed checks of the latest record counted per severity
(rows) and per perspective (columns), with what was not measured counted apart per perspective, never as 0.

``of(record)`` is what the Assessment view draws as its risk matrix; ``said(matrix, perspective=None)`` is the same in
words for Ask Rihma (kernel/risk_chat.py): the heaviest cells first and the next step. An older record without checks
says so: re-assess to see the matrix. Nothing is written.
"""

from __future__ import annotations

from typing import Any

from kernel.assess_repo import PERSPECTIVES, SEVERITIES

SHOWN = 4


def _visible_failed(c: dict[str, Any]) -> bool:
    """Failed checks shown as counted findings (matching assessment.js: structure off/advise are excluded)."""
    return c.get("verdict") == "failed" and (c.get("structure") or {}).get("level") not in ("off", "advise")


def of(record: dict[str, Any] | None) -> dict[str, Any]:
    """Severity x perspective counts of the failed checks, each cell with the finding ids in it, and per perspective
    how many checks were not measured."""
    checks = [c for c in ((record or {}).get("checks") or []) if isinstance(c, dict)]
    if not checks:
        return {"measured": False, "said": "re-assess to see the matrix: this record keeps no checks per perspective"
                if record else "not assessed yet: assess to see the matrix"}
    known = [c for c in checks if c.get("perspective") in PERSPECTIVES]
    rows = _rows([c for c in known if _visible_failed(c)])
    total = sum(c["count"] for r in rows for c in r["cells"])
    return {"measured": True, "record": (record or {}).get("id"), "severities": list(SEVERITIES),
            "columns": [_column(p, known) for p in PERSPECTIVES], "rows": rows, "total": total}


def _rows(failed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def ids(sev: str, persp: str) -> list[str]:
        return [str(c.get("id") or c.get("key") or "") for c in failed
                if c.get("severity") == sev and c.get("perspective") == persp]

    return [{"severity": s, "cells": [{"perspective": p, "count": len(ids(s, p)), "findings": ids(s, p)}
                                      for p in PERSPECTIVES]} for s in SEVERITIES]


def _column(p: str, known: list[dict[str, Any]]) -> dict[str, Any]:
    mine = [c for c in known if c.get("perspective") == p]
    unmeasured = sum(1 for c in mine if c.get("verdict") == "not measured")
    return {"perspective": p, "label": PERSPECTIVES[p], "checked": len(mine), "not_measured": unmeasured,
            "measured": len(mine) > unmeasured}


def top(matrix: dict[str, Any], perspective: str | None = None) -> list[dict[str, Any]]:
    """The non-empty cells, most severe first and then the fullest."""
    order = {s: i for i, s in enumerate(SEVERITIES)}
    out = [{"severity": r["severity"], **c} for r in matrix.get("rows", []) for c in r["cells"]
           if c["count"] and (perspective is None or c["perspective"] == perspective)]
    return sorted(out, key=lambda c: (order[c["severity"]], -c["count"], c["perspective"]))


def said(matrix: dict[str, Any], perspective: str | None = None) -> str:
    """The matrix in words: the heaviest cells, what was not measured, and the next step."""
    if not matrix.get("measured"):
        return f"No risk matrix yet: {matrix.get('said')}."
    cells = top(matrix, perspective)
    where = f" in {PERSPECTIVES[perspective]}" if perspective else ""
    gaps = [f"{c['label']} ({c['not_measured']} not measured)" for c in matrix["columns"]
            if c["not_measured"] and (perspective is None or c["perspective"] == perspective)]
    gap = f" Not measured, so not counted as clear: {', '.join(gaps)}." if gaps else ""
    if not cells:
        return f"No failed check{where} in {matrix.get('record')}.{gap}"
    lines = [f"- {c['severity']} x {PERSPECTIVES[c['perspective']]}: {c['count']} ({', '.join(c['findings'][:3])}"
             f"{', ...' if c['count'] > 3 else ''})" for c in cells[:SHOWN]]
    n = sum(c["count"] for c in cells)
    return (f"{n} failed check(s){where} in {matrix.get('record')}, the heaviest first:\n" + "\n".join(lines) + gap
            + "\nNext step: on the Assessment view press a cell to list its findings, tick them and file them as "
              "changes; or say \"what should I fix first?\".")


__all__ = ["of", "said", "top"]
