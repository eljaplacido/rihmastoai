"""Reading a feed's files into insights of the one shape (FR-INS3): Markdown with front matter, JSON Lines, JSON.

- Markdown (``.md``, ``.markdown``): one insight per file. The front matter is read by the existing small reader
  (kernel/agent_context.py ``frontmatter``); before it is asked, a structure Rihmasto does not read (a nested map, a
  multi-line scalar, an anchor or alias) refuses the file with why. An unquoted value's `` # comment`` is dropped.
- JSON Lines (``.jsonl``, ``.ndjson``): one object per line; a line that is not an object, or that has no title and
  no text, is refused with its line number (so the source can be fixed), never skipped silently.
- JSON (``.json``): an array of objects or ``{"insights": [...]}`` (kernel/signal_detect.py ``records_of``).

A JSON object's words are read with the same key lists as a reports file (kernel/signal_adapters.py): its text from
``TEXT_KEYS``, its area from ``AREA_KEYS``, when from ``AT_KEYS``. Any other file is skipped and counted.
"""

from __future__ import annotations

import json
import re
from typing import Any

from kernel.insight_import import record

MARKDOWN = (".md", ".markdown")
LINES = (".jsonl", ".ndjson")
FORMATS = ("md", "jsonl", "json")
_NESTED = re.compile(r"^\s+[A-Za-z_][\w-]*\s*:(\s|$)")
_BLOCK = re.compile(r"^[A-Za-z_][\w-]*\s*:\s*[|>][-+]?\s*$")
_ANCHOR = re.compile(r":\s*[&*][A-Za-z0-9_-]+")
_COMMENT = re.compile(r"^([A-Za-z_][\w-]*\s*:\s*[^\"'\s][^#]*?)\s+#.*$")
_ID_KEYS = ("id", "key", "number")


def _head(text: str) -> list[str] | None:
    """The front matter's lines, or None when the file has none."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end = next((i for i in range(1, min(len(lines), 200)) if lines[i].strip() in ("---", "...")), None)
    return lines[1:end] if end is not None else None


def front_matter(text: str) -> tuple[dict[str, Any], str]:
    """(the keys, the body); record.InsightInvalid when the front matter has a structure Rihmasto does not read."""
    from kernel.agent_context import frontmatter

    head = _head(text)
    if head is None:
        return {}, text
    for line in head:
        if _NESTED.match(line) or _BLOCK.match(line) or _ANCHOR.search(line):
            raise record.InsightInvalid("front matter has a structure Rihmasto does not read (a nested map, a "
                                        "multi-line value, an anchor)")
    lines = text.splitlines()
    kept = [_COMMENT.sub(r"\1", ln) for ln in lines[1:len(head) + 1]]
    meta, body = frontmatter("\n".join([lines[0], *kept, *lines[len(head) + 1:]]))
    return meta, body


def markdown(rel: str, text: str) -> dict[str, Any]:
    """One insight from a Markdown file (record.InsightInvalid when it is not one)."""
    meta, body = front_matter(text)
    raw = {k: v for k, v in meta.items()}
    raw["text"] = body.strip()
    if not raw.get("title"):
        first = next((ln.strip().lstrip("#").strip() for ln in body.splitlines() if ln.strip()), "")
        raw["title"] = first
    return record.clean(raw, path=rel)


def _first(o: dict[str, Any], keys: tuple[str, ...]) -> Any:
    return next((o[k] for k in keys if o.get(k) not in (None, "", [], {})), None)


def from_object(o: dict[str, Any], *, path: str | None, line: int | None) -> dict[str, Any]:
    """One insight from a JSON object, its words read with the reports' key lists."""
    from kernel.signal_adapters import AREA_KEYS, AT_KEYS, TEXT_KEYS

    texts = tuple(k for k in ("text", *TEXT_KEYS) if k != "title")
    raw = {k: o.get(k) for k in record.FIELDS if k in o}
    raw.update(id=_first(o, _ID_KEYS), text=_first(o, texts), area=_first(o, ("area", *AREA_KEYS)),
               created=_first(o, ("created", *AT_KEYS)))
    used = set(record.FIELDS) | set(_ID_KEYS) | set(texts) | set(AREA_KEYS) | set(AT_KEYS)
    if isinstance(raw.get("text"), (dict, list)):
        raw["text"] = json.dumps(raw["text"], ensure_ascii=False)[:record.TEXT_MAX]
    return record.clean(raw, path=path, line=line, dropped=sum(1 for k in o if k not in used))


def json_lines(rel: str, text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(items, refused lines ``{path, line, why}``)."""
    items: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            refused.append({"path": rel, "line": n, "why": "the line is not JSON"})
            continue
        if not isinstance(obj, dict):
            refused.append({"path": rel, "line": n, "why": "the line is not an object"})
            continue
        try:
            items.append(from_object(obj, path=rel, line=n))
        except record.InsightInvalid as exc:
            refused.append({"path": rel, "line": n, "why": str(exc)})
    return items, refused


def json_doc(rel: str, text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(items, refused) of a JSON document: an array of objects or ``{"insights": [...]}``."""
    from kernel.signal_detect import records_of

    try:
        json.loads(text)
    except json.JSONDecodeError:
        return [], [{"path": rel, "line": None, "why": "the file is not JSON"}]
    items, refused = [], []
    for n, obj in records_of(text, rel):
        try:
            items.append(from_object(obj, path=rel, line=n or None))
        except record.InsightInvalid as exc:
            refused.append({"path": rel, "line": n or None, "why": str(exc)})
    return items, refused


def format_of(rel: str) -> str | None:
    low = rel.lower()
    if low.endswith(MARKDOWN):
        return "md"
    if low.endswith(LINES):
        return "jsonl"
    return "json" if low.endswith(".json") else None


def _one(rel: str, text: str, fmt: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if fmt == "md":
        try:
            return [markdown(rel, text)], []
        except record.InsightInvalid as exc:
            return [], [{"path": rel, "line": None, "why": str(exc)}]
    return json_lines(rel, text) if fmt == "jsonl" else json_doc(rel, text)


def files(pairs: list[tuple[str, str]], formats: tuple[str, ...] | list[str] = FORMATS
          ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """(items, refused ``{path, line, why}``, skipped ``{path, why}``) of a feed's files, in order, at most
    ``record.ITEMS_MAX`` items (the rest are skipped and counted)."""
    items: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for rel, text in pairs:
        fmt = format_of(rel)
        if fmt is None or fmt not in formats:
            skipped.append({"path": rel, "why": "not a Markdown, JSON Lines or JSON file"})
            continue
        got, bad = _one(rel, text, fmt)
        room = record.ITEMS_MAX - len(items)
        if len(got) > room:
            skipped.append({"path": rel, "why": f"{len(got) - room} items past the {record.ITEMS_MAX} read at once"})
        items += got[:max(room, 0)]
        refused += bad
    return items, refused, skipped


__all__ = ["FORMATS", "files", "format_of", "from_object", "front_matter", "json_doc", "json_lines", "markdown"]
