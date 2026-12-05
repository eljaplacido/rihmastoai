"""The data model of a board kept outside git, read from the skill or document that names it (FR-STA1-AC-18).

A project that keeps its work on a board outside its repository (a Claude artifact, Jira, Linear, a GitHub project)
usually says in a skill or a document how that board is built. ``read(text)`` reads it by rule, never by a model:

- **collections and their fields** from Markdown table rows (``| epics | id, title, stage, owner |``) and from
  "<collection>: field, field" lines under a heading that names collections;
- **status vocabularies**: an enumerated status line (``status: refine | todo | doing | review | done``, or
  ``backlog/dev/testing/production``), kept per collection when the line names one;
- **epic stage chains**: words joined by arrows (``need -> validation -> defined -> ready -> delivery``);
- the **item code pattern** an example code shows (``ABC-12`` gives ``[A-Z]{3}-\\d+``);
- whether the text says the board is the **status master** (its status is the truth, never a parallel one).

``column_for(word, model)`` puts a board word in one of the Board's columns: kernel/work_structures.py ``column``
when it knows the word, else by the word's place in the model's ordered vocabulary (the first is Backlog, the last
Done, a review or test word Review, the ones between In progress). An unknown word is Backlog, and ``said`` says so.
Reading writes nothing.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.work_structures import column

MAX_TEXT = 256 * 1024
ARROW = re.compile(r"\s*(?:->|→|=>|>)\s*")
WORD = re.compile(r"[A-Za-z][A-Za-z0-9 _'-]{0,30}\Z")
STATUS_LINE = re.compile(r"^\s*[-*]?\s*(?:\*\*)?(?:(?P<coll>[A-Za-z][\w ]{0,30}?)\s+)?(?:status(?:es)?|states?|"
                         r"columns?|lanes?|workflow)(?:\*\*)?\s*[:=]\s*(?P<words>.+)$", re.I)
CHAIN = re.compile(r"^\s*[-*]?\s*(?:(?:\*\*)?(?P<what>[A-Za-z][\w ]{0,30}?)(?:\*\*)?\s*[:=]\s*)?"
                   r"(?P<chain>[A-Za-z][\w '-]{0,30}(?:\s*(?:->|→|=>)\s*[A-Za-z][\w '-]{0,30}){2,})\s*$")
TABLE_ROW = re.compile(r"^\s*\|\s*`?(?P<name>[A-Za-z][\w -]{0,40}?)`?\s*\|\s*(?P<fields>[^|]{2,400}?)\s*\|")
FIELD_LINE = re.compile(r"^\s*[-*]\s*(?:\*\*)?`?(?P<name>[A-Za-z][\w -]{0,30}?)`?(?:\*\*)?\s*[:(]\s*"
                        r"(?P<fields>[A-Za-z_][\w]*(?:\s*,\s*[A-Za-z_][\w]*){1,30})\)?\s*$")
CODE_EXAMPLE = re.compile(r"\b([A-Z][A-Z0-9]{1,9})-(\d{1,6})\b")
MASTER = re.compile(r"\b(?:status master|source of truth|single source|the board is (?:the )?(?:master|truth))\b",
                    re.I)
COLLECTION_HEAD = {"collection", "collections", "table", "tables", "entity", "entities", "list", "lists", "name"}
REVIEWISH = ("review", "test", "qa", "verif", "valid", "staging", "accept")


def _words(text: str) -> list[str]:
    """An enumerated vocabulary: words split by |, /, comma or arrows, each a short plain word."""
    parts = re.split(r"\s*(?:\||/|,|->|→|=>)\s*", text.strip().strip("`*").strip())
    out = [p.strip().strip("`*'\".").lower() for p in parts]
    return [w for w in out if w and WORD.match(w)]


def _fields(text: str) -> list[str]:
    return [f.strip().strip("`*") for f in re.split(r"\s*,\s*", text) if re.match(r"[A-Za-z_][\w ]{0,30}\Z",
                                                                                   f.strip().strip("`*"))]


def _table(line: str, collections: dict[str, list[str]]) -> None:
    m = TABLE_ROW.match(line)
    if not m or set(m.group("name").strip().lower().split()) & COLLECTION_HEAD or "---" in line:
        return
    fields = _fields(m.group("fields"))
    if len(fields) >= 2:
        collections.setdefault(m.group("name").strip().lower(), fields[:40])


def _status(line: str, statuses: dict[str, list[str]]) -> bool:
    m = STATUS_LINE.match(line)
    if not m:
        return False
    words = _words(m.group("words"))
    if len(words) < 2:
        return False
    coll = (m.group("coll") or "items").strip().lower()
    statuses.setdefault(coll, words[:20])
    return True


def _chain(line: str) -> list[str] | None:
    m = CHAIN.match(line)
    if not m:
        return None
    words = [w.strip().lower() for w in ARROW.split(m.group("chain")) if w.strip()]
    return words[:20] if len(words) >= 3 and all(WORD.match(w) for w in words) else None


def _code_pattern(text: str) -> str | None:
    found = CODE_EXAMPLE.findall(text)
    if not found:
        return None
    prefix = max({p for p, _ in found}, key=lambda p: sum(1 for q, _ in found if q == p))
    return rf"{prefix}-\d+"


def read(text: str) -> dict[str, Any]:
    """The board's data model as the text says it; empty lists when it says none (never invented)."""
    text = str(text or "")[:MAX_TEXT]
    collections: dict[str, list[str]] = {}
    statuses: dict[str, list[str]] = {}
    stages: list[str] = []
    first: int | None = None
    for i, line in enumerate(text.splitlines(), 1):
        before = (len(collections), len(statuses), len(stages))
        _table(line, collections)
        fl = FIELD_LINE.match(line)
        if fl and not STATUS_LINE.match(line):
            collections.setdefault(fl.group("name").strip().lower(), _fields(fl.group("fields"))[:40])
        chain = None if _status(line, statuses) else _chain(line)
        if chain and not stages:
            stages = chain
        if first is None and (len(collections), len(statuses), len(stages)) != before:
            first = i
    return {"collections": [{"name": k, "fields": v} for k, v in collections.items()][:20], "statuses": statuses,
            "stages": stages, "code_pattern": _code_pattern(text), "status_master": bool(MASTER.search(text)),
            "line": first}


def vocabulary(model: dict[str, Any] | None, collection: str | None = None) -> list[str]:
    """The ordered words of the model's status vocabulary (the collection's, else items', else the stages)."""
    model = model or {}
    st = model.get("statuses") or {}
    for key in (collection, "items", "item", "status", *st.keys()):
        if key and st.get(key):
            return list(st[key])
    return list(model.get("stages") or [])


def column_for(word: Any, model: dict[str, Any] | None = None, collection: str | None = None) -> dict[str, Any]:
    """The Board's column for a board word, and how it was found: by the word, by its place, or not known."""
    w = " ".join(str(word or "").split()).lower()
    known = column(w)
    if not w:
        return {"column": "backlog", "by": "none", "said": "no status word: Backlog"}
    if known != "backlog" or w in ("backlog", "todo", "to do", "open", "new", "refine", "ready", "planned"):
        return {"column": known, "by": "word"}
    vocab = vocabulary(model, collection)
    if w in vocab and len(vocab) >= 2:
        at = vocab.index(w)
        if at == len(vocab) - 1:
            return {"column": "done", "by": "place", "said": f"'{w}' is the last word of the board's vocabulary"}
        if at == 0:
            return {"column": "backlog", "by": "place"}
        if any(r in w for r in REVIEWISH):
            return {"column": "review", "by": "place"}
        return {"column": "in_progress", "by": "place", "said": f"'{w}' is between the first and the last word"}
    return {"column": "backlog", "by": "unknown", "said": f"'{w}' is not a word the Board knows: Backlog"}


def first_model(structure: dict[str, Any] | None) -> dict[str, Any] | None:
    """The first board of a scan's structure that says a data model, with where it was read."""
    for b in (structure or {}).get("boards") or []:
        m = b.get("model") if isinstance(b, dict) else None
        if m and (m.get("collections") or m.get("statuses") or m.get("stages")):
            return {**m, "url": b.get("url"), "tracker": b.get("tracker"), "path": b.get("path")}
    return None


__all__ = ["column_for", "first_model", "read", "vocabulary"]
