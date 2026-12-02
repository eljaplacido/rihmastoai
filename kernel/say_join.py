"""Sentences joined with one full stop (sweep SW-ask-8): a clause that already ends a sentence is not given a second
stop ("counted as leaks.."), and a colon with nothing after it ("nothing was sent: .") is dropped.
"""

from __future__ import annotations

import re
from typing import Any

_TAIL = re.compile(r"[\s:;,.]+$")
# A stop put after a cut's ellipsis or a question's own mark ("not secret….", "break?.")
_DOUBLED = re.compile(r"(…|[?!])\.(?=\s|$)")


def clause(text: Any) -> str:
    """The words without their end: no trailing full stop, colon, semicolon or comma ("nothing was sent: " is
    "nothing was sent")."""
    return _TAIL.sub("", str(text or "").strip())


def sentence(text: Any) -> str:
    """The words as one sentence, ended with exactly one stop ("it failed." stays, "it failed" gains one)."""
    words = str(text or "").strip()
    if words.endswith(("!", "?")):
        return words
    said = clause(words)
    return f"{said}." if said else ""


def persona(name: Any) -> str:
    """A persona as a sentence says it: "business owner", "IT" (never "as it")."""
    said = str(name or "").replace("_", " ")
    return "IT" if said == "it" else said


def short(text: Any, limit: int) -> str:
    """The words whole when they fit ``limit``, else cut on a word with an ellipsis, a bracket the cut would leave
    open dropped with what it held ("14 judged not secret (14 by rule)" is never "... not secret (14")."""
    words = " ".join(str(text or "").split())
    if len(words) <= limit:
        return words
    head = words[:limit].rsplit(" ", 1)[0]
    for o, c in ("()", "[]"):
        while head.count(o) > head.count(c):
            head = head[:head.rfind(o)]
    head = head.rstrip()
    return head if head.endswith(("?", "!")) else clause(head) + "…"     # a whole question needs no ellipsis


def tidy(text: Any) -> str:
    """One stop where a sentence ends: none after a cut's ellipsis or a question's own mark."""
    return _DOUBLED.sub(lambda m: m.group(1), str(text or ""))


__all__ = ["clause", "persona", "sentence", "short", "tidy"]
