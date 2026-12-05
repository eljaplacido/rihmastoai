"""A work item's priority and size, read by rule from the project's own words (FR-STA1-AC-19).

Projects say priority many ways: MoSCoW (must, should, could, won't), P0 to P3, critical/high/medium/low, or a
number. ``rank`` puts them on one scale (0 is the most urgent) so the Board sorts a cell and groups by priority;
a word it does not know has no rank (None), never a guess. ``size`` reads t-shirt sizes (XS to XXL) and points.
``from_text`` reads both from a check-box line: ``(P1)``, ``[must]``, ``priority: high``, ``size: M``, ``#S``.
"""

from __future__ import annotations

import re
from typing import Any

WORDS = {"must": 0, "must have": 0, "critical": 0, "blocker": 0, "urgent": 0, "highest": 0, "p0": 0,
         "should": 1, "should have": 1, "high": 1, "major": 1, "p1": 1,
         "could": 2, "could have": 2, "medium": 2, "normal": 2, "moderate": 2, "p2": 2,
         "won't": 3, "wont": 3, "won't have": 3, "low": 3, "minor": 3, "lowest": 3, "trivial": 3, "p3": 3, "p4": 3}
LABELS = {0: "must / P0", 1: "should / P1", 2: "could / P2", 3: "low / P3"}
SIZES = ("XS", "S", "M", "L", "XL", "XXL")
_PRIO = re.compile(r"\((P[0-4])\)|\[(must|should|could|won'?t)\]|\bpriority:\s*([\w']+)|\b(P[0-4])\b", re.I)
_SIZE = re.compile(r"\bsize:\s*(XXL|XL|XS|[SML]|\d{1,3})\b|(?:^|\s)#(XXL|XL|XS|[SML])\b|\b(\d{1,3})\s*(?:pts|points)\b",
                   re.I)


def rank(priority: Any) -> int | None:
    """0 (must, P0, critical) to 3 (low, won't); a number 1-5 maps onto it (1 most urgent); None when unknown."""
    word = " ".join(str(priority or "").strip().lower().replace("_", " ").replace("-", " ").split())
    if not word:
        return None
    if word in WORDS:
        return WORDS[word]
    if word.isdigit():
        return min(max(int(word) - 1, 0), 3)
    first = word.split(" ")[0]
    return WORDS.get(first)


def label(priority: Any) -> str:
    """The priority as the Board says it: the project's own word with its rank's meaning."""
    r = rank(priority)
    return str(priority) if r is None else f"{priority} ({LABELS[r]})"


def size(value: Any) -> str:
    """A t-shirt size (XS..XXL) or points ("5 pts"); '' when nothing is said."""
    word = str(value or "").strip()
    if not word:
        return ""
    if word.upper() in SIZES:
        return word.upper()
    return f"{word} pts" if re.fullmatch(r"\d{1,3}(\.\d)?", word) else word[:20]


def from_text(words: str) -> tuple[str, str]:
    """(priority, size) said in a line of a Markdown work list; '' for what it does not say."""
    p = _PRIO.search(words or "")
    s = _SIZE.search(words or "")
    prio = next((g for g in p.groups() if g), "") if p else ""
    return prio.upper() if re.fullmatch(r"p\d", prio, re.I) else prio.lower(), size(next((g for g in s.groups()
                                                                                          if g), "")) if s else ""


def sort_key(card: dict[str, Any]) -> int:
    """Cards with a known priority first, most urgent first; the rest keep their order after them."""
    r = rank(card.get("priority"))
    return 9 if r is None else r


__all__ = ["LABELS", "from_text", "label", "rank", "size", "sort_key"]
