"""The scan's cards made one per piece of work and cut to what the Board serves (FR-OBD1-AC-4, kernel/project_scan.py).

One card per title, the project's own word first (a code keeps two apart); then at most ``cap`` are kept. The count
before the cut is said too, so the Board can say "showing 3000 of 4200" with the real total, never the kept count.
"""

from __future__ import annotations

import re
from typing import Any


def dedupe(cards: list[dict[str, Any]], cap: int) -> tuple[list[dict[str, Any]], int]:
    """The cards one per title, at most ``cap`` of them, and how many were found before the cut."""
    seen: set[str] = set()
    out = []
    for c in cards:
        key = (c.get("code") or "").upper() + "|" + re.sub(r"\W+", " ", c["title"].lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out[:cap], len(out)


__all__ = ["dedupe"]
