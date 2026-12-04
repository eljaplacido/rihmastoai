"""The one record shape of an insight from elsewhere, ``rihmasto.insight/1`` (FR-INS3).

Whatever a feed holds (a Markdown file's front matter and body, a JSON line, a pushed object), ``clean`` turns it
into the one shape or refuses it with why: only the keys of ``FIELDS`` are kept (any other is dropped and counted),
every kept string is masked with its own limit (a secret never reaches the records), a URL is kept only when it is
http(s) and loses its user-info, and the source's own id is plain or replaced by a hash. ``fingerprint`` is what
"the same content" means for de-duplication; ``similar`` is how alike two texts' words are (the likely duplicates).
"""

from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

FIELDS = ("id", "title", "kind", "project", "area", "severity", "confidence", "source", "author", "url", "created",
          "tags", "evidence", "text")
KINDS = ("insight", "idea", "risk", "finding", "question")
SEVERITIES = ("info", "low", "medium", "high", "critical")
CONFIDENCE = ("low", "medium", "high")

TEXT_MAX = 8000
TITLE_MAX = 160
SHORT_MAX = 80                     # tool, author, area, a tag
FILES_MAX = 500                    # files per feed read
FILE_MAX = 256 * 1024              # bytes of one file
ITEMS_MAX = 2000                   # items per read
READ_MAX = 8 * 1024 * 1024         # bytes of one feed read, all files together
MIRROR_MAX = 100 * 1024 * 1024     # a git feed's mirror, packed
PUSH_MAX = 64 * 1024               # bytes of one push
PUSH_ITEMS = 100                   # items of one push
KEPT_MAX = 5000                    # items kept per holder
SIMILAR = 0.8                      # words alike at least this much: a likely duplicate

_SOURCE_ID = re.compile(r"[A-Za-z0-9._:/#@-]{1,120}\Z")
_WORD = re.compile(r"[a-zåäö0-9]{4,}")
_PUNCT = re.compile(r"[#*_`>\[\]()!~|-]+")
_STOP = {"that", "this", "with", "from", "have", "they", "their", "there", "would", "should", "could", "about",
         "which", "when", "what", "where", "into", "more", "some", "only", "also", "need", "want", "team"}


class InsightInvalid(ValueError):
    """An item that is not an insight in the one shape: why."""


def masked(value: Any, limit: int) -> str:
    """A kept string: every secret masked, cut to ``limit``."""
    from kernel.incidents import mask_text

    return mask_text(" ".join(str(value or "").split()) if limit <= TITLE_MAX else str(value or "").strip(), limit)


def normalise(text: str) -> str:
    """Masked, lower case, Markdown punctuation stripped, whitespace collapsed: what "the same words" compares."""
    return " ".join(_PUNCT.sub(" ", masked(text, TEXT_MAX).lower()).split())


def fingerprint(title: str, text: str) -> str:
    raw = normalise(title) + "\n" + normalise(text)
    return "fp-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def words(text: str) -> frozenset[str]:
    return frozenset(w for w in _WORD.findall(str(text or "").lower()) if w not in _STOP)


def similar(a: frozenset[str], b: frozenset[str]) -> float:
    """Jaccard of two word sets: 0 when either is empty."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def url_of(value: Any) -> str | None:
    """An http(s) address without its user-info, masked (a query can carry a token); None for anything else."""
    raw = str(value or "").strip()
    try:
        parts = urlsplit(raw)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname or any(c.isspace() for c in raw):
        return None
    host = parts.hostname + (f":{parts.port}" if parts.port else "")
    return masked(urlunsplit((parts.scheme, host, parts.path, parts.query, "")), 500)


def _choice(value: Any, allowed: tuple[str, ...], default: str | None) -> str | None:
    word = str(value or "").strip().lower()
    return word if word in allowed else default


def _listed(value: Any, limit: int, item_max: int) -> list[str]:
    items = value if isinstance(value, list) else [v for v in str(value or "").split(",")] if value else []
    out = [masked(v, item_max) for v in items if isinstance(v, (str, int, float)) and str(v).strip()]
    return out[:limit]


def _source_id(value: Any, fallback: str) -> str:
    raw = str(value if value not in (None, "") else fallback).strip()
    if _SOURCE_ID.match(raw):
        return raw
    return "h-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _when(value: Any) -> str | None:
    from kernel.signal_adapters import _when as when

    return when(value)


def clean(raw: dict[str, Any], *, path: str | None = None, line: int | None = None,
          dropped: int | None = None) -> dict[str, Any]:
    """The one shape (with ``dropped``: how many keys were not kept), or InsightInvalid(why)."""
    if not isinstance(raw, dict):
        raise InsightInvalid("an insight is an object of keys and values")
    text = masked(raw.get("text") or "", TEXT_MAX)
    title = masked(raw.get("title") or "", TITLE_MAX) or masked(text.splitlines()[0] if text else "", TITLE_MAX)
    if not text:
        raise InsightInvalid("an insight has a text (its body, or a text, body or description field)")
    fallback = f"{path or 'item'}" + (f"#L{line}" if line else "")
    return {"source_id": _source_id(raw.get("id"), fallback), "id_given": raw.get("id") not in (None, ""),
            "title": title, "text": text, **_described(raw), "path": path, "line": line,
            "dropped": sum(1 for k in raw if k not in FIELDS) if dropped is None else dropped}


def _described(raw: dict[str, Any]) -> dict[str, Any]:
    """The optional fields of the one shape, each masked, bounded or chosen from its list."""
    return {"kind": _choice(raw.get("kind"), KINDS, "insight"),
            "project": str(raw.get("project") or "").strip().lower()[:80] or None,
            "area": masked(raw.get("area"), SHORT_MAX) or None,
            "severity": _choice(raw.get("severity"), SEVERITIES, None),
            "confidence": _choice(raw.get("confidence"), CONFIDENCE, None),
            "tool": masked(raw.get("source"), SHORT_MAX) or None,
            "author": masked(raw.get("author"), SHORT_MAX) or None,
            "url": url_of(raw.get("url")), "created": _when(raw.get("created")),
            "tags": _listed(raw.get("tags"), 12, 40),
            "evidence": [url_of(e) or masked(e, 200) for e in _listed(raw.get("evidence"), 12, 500)]}


__all__ = ["CONFIDENCE", "FIELDS", "FILES_MAX", "FILE_MAX", "ITEMS_MAX", "InsightInvalid", "KEPT_MAX", "KINDS",
           "MIRROR_MAX", "PUSH_ITEMS", "PUSH_MAX", "READ_MAX", "SEVERITIES", "SIMILAR", "TEXT_MAX", "TITLE_MAX",
           "clean", "fingerprint", "masked", "normalise", "similar", "url_of", "words"]
