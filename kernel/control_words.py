"""A control of the cockpit's map in one sentence (FR-SWO1): "<label> is in <where>: it <does>."

Ask Rihma said "Set it up for me is in the each project on the Projects page" and "Real or fixture is in the
Assessment, a secret: it real or a test fixture, per file": "the" was put before a place that starts with "each",
and "it" before words that are not a verb. By rule, from cockpit/ui_map.json:

- a place takes "the" unless it starts with an article, a determiner or a preposition, or is one capitalised name;
- "it" (or "they") is said only before a verb; a plural label's verb loses its "s" ("they open").
"""

from __future__ import annotations

import re
from typing import Any

PLACED = {"the", "a", "an", "each", "every", "any", "all", "its", "their", "your", "this", "beside", "under",
          "below", "above", "on", "in", "at", "inside"}
NOT_VERBS = {"its", "this", "is", "as", "his", "us", "yours", "theirs", "always", "perhaps", "was", "less",
             "unless", "across"}
DETERMINERS = PLACED | {"what", "of", "for", "real", "it", "it's", "when", "where", "which", "who", "how"}


def place(where: str) -> str:
    first = where.split(" ", 1)[0].lower().rstrip(",")
    if first in PLACED or (" " not in where and where[:1].isupper()):
        return where
    return "the " + where


def _verb(does: str) -> tuple[str, bool]:
    """The first word of ``does``, and whether it is a verb said of one thing ("opens", "shows")."""
    first = (re.match(r"[\w']+", does) or [""])[0]
    return first, bool(first) and first.islower() and first.endswith("s") and first not in NOT_VERBS


def said(c: dict[str, Any]) -> str:
    """The control in one sentence: where it is and what it does."""
    label, does = c["label"], c["does"]
    plural = label.endswith("s") and not label.endswith("ss")
    first, verb = _verb(does)
    be = "are" if plural else "is"
    if verb and plural:
        does = re.sub(r"^(\w+?)(?:(?<=ch|sh|ss)es|(?<=x)es|s)\b", r"\1", does)
    if verb or (plural and first.islower() and first not in DETERMINERS):
        return f"{label} {be} in {place(c['where'])}: {'they' if plural else 'it'} {does}."
    return f"{label} {be} in {place(c['where'])}: {does}."


__all__ = ["place", "said"]
