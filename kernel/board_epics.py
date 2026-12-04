"""The Board's cards joined with the epics the project keeps (FR-STA1-AC-19).

A card carries only its epic's id (``epic``: ``E-1``); the scan keeps the epics themselves as records
(``structure.epics``: id, title, stage, owner, how many items they hold). ``enrich`` puts the epic's title, stage
and owner on every card that names it, and orders the cards by their priority (kernel/board_rank.py: the most
urgent first, the rest in their own order), so every cell of the Board reads most urgent first. ``listed`` is the
epics the Board's swimlane headers show. Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import board_rank


def _by_id(epics: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for e in epics or []:
        eid = str(e.get("id") or "").strip()
        if eid:
            out.setdefault(eid, e)
            out.setdefault(eid.upper(), e)
    return out


def enrich(cards: list[dict[str, Any]], epics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cards with their epic's title, stage and owner, and a priority rank; most urgent first (stable)."""
    known = _by_id(epics)
    out = []
    for c in cards:
        e = known.get(str(c.get("epic") or "").strip()) or known.get(str(c.get("epic") or "").strip().upper())
        extra: dict[str, Any] = {"rank": board_rank.rank(c.get("priority"))}
        if e is not None:
            extra |= {"epic_title": e.get("title") or "", "epic_stage": e.get("stage") or "",
                      "epic_owner": e.get("owner") or ""}
        out.append(c | extra)
    return sorted(out, key=board_rank.sort_key)


def listed(epics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The epics with their title, stage and owner, for the swimlane headers (one per id)."""
    seen: set[str] = set()
    out = []
    for e in epics or []:
        eid = str(e.get("id") or "")
        if eid and eid not in seen:
            seen.add(eid)
            out.append({k: e.get(k) for k in ("id", "title", "stage", "owner", "holds", "path", "line", "root")})
    return out[:200]


__all__ = ["enrich", "listed"]
