"""A board kept outside git, read into Rihmasto (FR-STA1-AC-18, FR-XBD1): its export imported, its items as Board
cards, and the one place every reader of it starts.

The board is the **status master**: its items keep their own status words, each put in a Board column by the link's
status map, else by the board's own data model (kernel/board_model.py, read from the skill or document that names the
board), else by the Board's words. Rihmasto never invents a parallel status.

- ``import_export(project, data, fmt, person, persona, url=None)`` takes a pasted or uploaded export: JSON (a list of
  items, or ``{epics, items, ...}``, read as kernel/work_structures.py reads a project's own lists) or CSV with a
  header row. It keeps ``external_board.json`` (Rihmasto's record of the import: url, tracker, when, who, items,
  epics, the status words seen) and the snapshot the sync reads (``external_board.snapshot.json``, via ``import``),
  and records ``external_board_imported`` with the count. At most ``MAX_BYTES``; no secret is kept.
- ``snapshot`` / ``keep_snapshot``: the board's items as last read, by an import, an adapter's pull or an agent's
  report (kernel/board_sync.py, kernel/external_board_agent.py).
- ``cards(project, now)``: the snapshot's items as Board cards of source kind ``external_board`` (its own word kept,
  its column, code, epic, owner, blocked, size, priority, its link on the board), freshness = when it was read.
- ``view(project)``: the data model, the last import, the snapshot and the link, for the drawer and Ask Rihma.
- ``link`` / ``unlink``: the per-project link (kernel/board_link.py), signed.
Reading writes nothing.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from kernel import board_link, board_model
from kernel.work_structures import _epic, _item, _records

FILE = "external_board.json"
SNAPSHOT = "external_board.snapshot.json"
MAX_BYTES = 3 * 1024 * 1024
MAX_ITEMS = 2000
FORMATS = ("json", "csv")
KIND = "external_board"
SAID = "the board kept outside git"
IMPORTERS = board_link.LINKERS


_signed = board_link._signed   # who signs: a named person in a persona that links boards


def model(project: Any) -> dict[str, Any] | None:
    """The board's data model as the latest scan read it from the skill or document that names the board."""
    from kernel import project_scan

    doc = project_scan.latest(project) or {}
    return board_model.first_model(doc.get("structure"))


def column(word: Any, status_map: dict[str, str], mdl: dict[str, Any] | None) -> dict[str, Any]:
    """A board word's column: the link's status map first, then the board's data model, then the Board's words."""
    w = " ".join(str(word or "").split()).lower()
    if w in status_map:
        return {"column": status_map[w], "by": "map"}
    return board_model.column_for(w, mdl)


def _extra(rec: dict[str, Any]) -> dict[str, Any]:
    size = rec.get("size") or rec.get("estimate") or rec.get("points") or rec.get("story_points")
    url = str(rec.get("url") or rec.get("link") or rec.get("href") or "")
    return {"id": str(rec.get("id") or "")[:80], "size": str(size)[:12] if size not in (None, "") else "",
            "url": url[:500] if url.startswith(("https://", "http://")) else "",
            "at": str(rec.get("updated_at") or rec.get("updated") or rec.get("updatedAt") or "")[:40]}


def normalise(rec: dict[str, Any], status_map: dict[str, str], mdl: dict[str, Any] | None,
              kind: str = "items", text: str = "") -> dict[str, Any]:
    """One record of the board as the sync and the Board read it (its own status word kept)."""
    it = _item(rec, kind, "export", text)
    more = _extra(rec)
    col = column(it["status"], status_map, mdl)
    return {"id": more["id"] or it["code"] or it["title"][:60], "code": it["code"], "title": it["title"],
            "status": it["status"], "column": col["column"], "column_by": col["by"], "said": col.get("said"),
            "owner": it["owner"], "epic": it["epic"], "priority": it["priority"], "blocked": it["blocked"],
            "blocked_reason": it.get("blocked_reason"), "size": more["size"], "url": more["url"], "at": more["at"]}


def _from_json(text: str) -> tuple[list[tuple[str, dict[str, Any]]], list[dict[str, Any]]]:
    try:
        doc = json.loads(text)
    except ValueError as exc:
        raise ValueError(f"the export is not JSON: {exc.args[0] if exc.args else exc}") from None
    rows: list[tuple[str, dict[str, Any]]] = []
    epics: list[dict[str, Any]] = []
    for kind, recs in _records(doc):
        if kind == "epics":
            epics += [_epic(r, "export", text) for r in recs]
        else:
            rows += [(kind, r) for r in recs]
    return rows, epics


def _from_csv(text: str) -> list[tuple[str, dict[str, Any]]]:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or len(reader.fieldnames) < 2:
        raise ValueError("the CSV export needs a header row naming its columns (title, status, ...)")
    rows = []
    for raw in reader:
        rec = {str(k).strip().lower().replace(" ", "_"): (v or "").strip() for k, v in raw.items() if k}
        if any(rec.get(k) for k in ("title", "name", "summary", "subject")):
            rows.append(("items", rec))
    return rows


def parse(text: str, fmt: str, status_map: dict[str, str], mdl: dict[str, Any] | None) -> dict[str, Any]:
    """The export's items and epics, normalised; an export with no item is refused with how to fix it."""
    if fmt not in FORMATS:
        raise ValueError(f"format is one of {', '.join(FORMATS)}")
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError(f"the export is over {MAX_BYTES // (1024 * 1024)} MB: export one collection at a time")
    rows, epics = _from_json(text) if fmt == "json" else (_from_csv(text), [])
    items = [normalise(r, status_map, mdl, kind, text) for kind, r in rows[:MAX_ITEMS]]
    if not items:
        raise ValueError("no item with a title was found: export the board's items (JSON list or CSV with a title "
                         "column)")
    return {"items": items, "epics": epics[:200], "statuses_seen": sorted({i["status"] for i in items if i["status"]}),
            "unknown": sorted({i["status"] for i in items if i["column_by"] == "unknown"})}


def keep_snapshot(project: Any, items: list[dict[str, Any]], via: str, *, why: str | None = None,
                  by: dict[str, str] | None = None) -> dict[str, Any]:
    """The board's items as just read (an import, a pull, an agent's report): what the sync and the Board read."""
    snap = {"at": project.factory.clock.stamp(), "via": via, "items": items[:MAX_ITEMS], "count": len(items),
            **({"why": why} if why else {}), **({"by": by} if by else {})}
    project.write(SNAPSHOT, snap)
    return snap


def snapshot(project: Any) -> dict[str, Any] | None:
    got = project.read(SNAPSHOT, None)
    return got if isinstance(got, dict) and isinstance(got.get("items"), list) else None


def import_export(project: Any, data: Any, fmt: str, *, person: str, persona: str,
                  url: str | None = None) -> dict[str, Any]:
    """Import the board's export, signed; recorded as ``external_board_imported``."""
    who = _signed(person, persona)
    text = data if isinstance(data, str) else json.dumps(data) if isinstance(data, (list, dict)) else ""
    if not text.strip():
        raise ValueError("paste the board's export, or choose its file (JSON or CSV)")
    fmt = (fmt or ("json" if text.lstrip()[:1] in "[{" else "csv")).strip().lower()
    link = board_link.get(project)
    mdl = model(project)
    got = parse(text, fmt, link["status_map"], mdl)
    where = board_link._address("import", url or link.get("address") or "")
    tracker = next((b["tracker"] for b in link["detected"] if b["url"] == where), None) or (mdl or {}).get("tracker")
    rec = {"url": where, "tracker": tracker, "at": project.factory.clock.stamp(), "format": fmt,
           "by": {"person": who, "persona": persona}, **got}
    project.write(FILE, rec)
    keep_snapshot(project, got["items"], "import", by=rec["by"])
    project.log("external_board_imported", {"count": len(got["items"]), "epics": len(got["epics"]), "format": fmt,
                                            "unknown": got["unknown"][:20], "person": who, "persona": persona})
    return {"imported": len(got["items"]), "epics": len(got["epics"]), "statuses_seen": got["statuses_seen"],
            "unknown": got["unknown"], "said": _said(got), "view": view(project)}


def _said(got: dict[str, Any]) -> str:
    n = len(got["items"])
    base = f"Imported {n} item{'s' if n != 1 else ''} with their own status words"
    if got["unknown"]:
        return base + f"; {', '.join(got['unknown'][:6])} are words the Board does not know, so Backlog until mapped"
    return base + "."


def cards(project: Any, now: Any) -> list[dict[str, Any]]:
    """The board's items as Board cards of kind ``external_board``, fresh as of when they were read."""
    from kernel.project_scan import _card

    snap = snapshot(project)
    if not snap:
        return []
    out = []
    for it in snap["items"]:
        out.append(_card(KIND, it.get("title") or it.get("code") or "item", it.get("column") or "backlog",
                         root="external board", at=snap.get("at"), now=now, code=it.get("code") or "",
                         status=it.get("status") or "", owner=it.get("owner") or "", epic=it.get("epic") or "",
                         blocked=bool(it.get("blocked")), blocked_reason=it.get("blocked_reason"),
                         size=it.get("size") or "", priority=it.get("priority") or "", url=it.get("url") or "",
                         external_id=it.get("id"), said=f"{SAID} ({snap.get('via')})"))
    return out


def view(project: Any) -> dict[str, Any]:
    """The board's data model, the last import, the snapshot and the link: what the drawer and Ask Rihma read."""
    rec = project.read(FILE, None)
    rec = rec if isinstance(rec, dict) else None
    snap = snapshot(project)
    link = board_link.get(project)
    last = {k: rec.get(k) for k in ("url", "tracker", "at", "by", "format", "statuses_seen", "unknown")} | {
        "count": len(rec.get("items") or []), "epics": len(rec.get("epics") or [])} if rec else None
    return {"project": project.pid, "model": model(project), "last_import": last,
            "snapshot": {k: snap.get(k) for k in ("at", "via", "count", "why", "by")} if snap else None,
            "link": link, "status_master": "the board: its own status words are kept, never a parallel status",
            "items": (snap or {}).get("items", [])[:200]}


def link(project: Any, fields: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    return board_link.set_link(project, fields, person=person, persona=persona)


def unlink(project: Any, *, person: str, persona: str) -> dict[str, Any]:
    return board_link.unset(project, person=person, persona=persona)


__all__ = ["FILE", "KIND", "SNAPSHOT", "cards", "column", "import_export", "keep_snapshot", "link", "model",
           "normalise", "parse", "snapshot", "unlink", "view"]
