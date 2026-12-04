"""One part's work on the organic board (FR-OBD1-AC-5): the Board narrowed to a part, with its counts per column.

A project made of several folders (its main source and its parts, kernel/project_parts.py) gets one swimlane per part
when the Board is grouped by part. ``for_part`` serves the Board with only one part's cards (the part's label matched
case-insensitively; "main" is the main source) and says "showing part X: N cards"; ``counts`` gives a part's counts
per column for Ask Rihma, or None when the project was never scanned: "not scanned yet", never 0. Reading writes
nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import organic_board
from kernel.work_structures import COLUMNS


def _same(card: dict[str, Any], label: str) -> bool:
    return str(card.get("part") or "main").strip().lower() == label.strip().lower()


def for_part(project: Any, label: str, old: bool = False, by: str | None = None) -> dict[str, Any]:
    """The Board with one part's cards only, its counts per column and the parts there are to choose from."""
    b = organic_board.board(project, "part", old=old)
    parts = b.get("parts") or [g["key"] for g in b.get("groups") or []]
    if not b.get("scanned"):
        return b | {"part": label, "parts": parts}
    cards = [c for c in b["cards"] if _same(c, label)]
    chosen = by if by in organic_board.GROUPS else "none"
    counts = {c: sum(1 for x in cards if x["column"] == c) for c in COLUMNS}
    known = any(p.lower() == label.strip().lower() for p in parts)
    said = (f"showing part {label}: {len(cards)} card(s)" if known else
            f"no part {label} on the Board: its parts are {', '.join(parts) or 'none yet'}")
    return b | {"cards": cards, "counts": counts, "by": chosen, "groups": organic_board.groups(cards, chosen),
                "part": label, "parts": parts, "part_said": said, "part_known": known}


def counts(project: Any, label: str) -> dict[str, Any] | None:
    """A part's cards per column and their total; None when the project was never scanned."""
    b = for_part(project, label)
    if not b.get("scanned"):
        return None
    return {"counts": b["counts"], "total": len(b["cards"]), "known": b["part_known"], "parts": b["parts"]}


def said(project: Any, label: str) -> str:
    """"Its work on the Board: 3 in backlog, 2 in progress, 0 in review, 5 done (10 cards)", or not scanned yet."""
    got = counts(project, label)
    if got is None:
        return "Its work on the Board is not scanned yet: Scan this project puts its work on the Board."
    c = got["counts"]
    return (f"Its work on the Board: {c['backlog']} in backlog, {c['in_progress']} in progress, {c['review']} in "
            f"review, {c['done']} done ({got['total']} cards).")


__all__ = ["counts", "for_part", "said"]
