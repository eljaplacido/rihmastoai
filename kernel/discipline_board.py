"""The discipline board (FR-STA2-AC-2..5): a project's work as one board per discipline, the needs between them, a
heartbeat per discipline and each discipline's handbook.

Read from the latest scan's cards (kernel/project_scan.py, a person's moves applied) and the project's folders where
they are, by rule. It applies when the project's board variant (kernel/board_variants.py) is ``disciplines``.

- **disciplines**: each card's discipline is the one its own item says (a ``discipline``, ``team``, ``department``,
  ``role``, ``label`` or ``area`` field, read from its own list), else the one whose folders hold its file, else the
  part (folder) it came from, else its owner's team word; else it is "not said". Per discipline: its cards per column
  (Backlog, In progress, Review, Done) and its owners.
- **needs** (kernel/discipline_signals.py): one discipline waiting on another, from an item's ``needs``,
  ``depends_on``, ``blocked_by`` or ``waiting_on`` naming another discipline's item, from ``NEEDS.md`` / ``needs.json``
  rows ("Art needs rig v2 from Engineering by 2026-12-10") and from questions waiting on a discipline in the updates
  feed (``UPDATES.md``). Each is open, met or late, with its source file and line and how long it has been open.
- **heartbeats**: the newest of its folders' commits, its cards' changes and its updates-feed lines, with a confidence
  (fresh under a day, medium under a week, stale beyond). With nothing read it says "no heartbeat read": not
  measured, never 0 and never quiet.
- **handbooks**: found by rule (``HANDBOOK.md`` sections, ``handbook/<d>.md``, ``docs/handbook*/<d>*.md``,
  ``<DisciplineFolder>/README.md`` or ``HANDBOOK.md``, ``.claude/skills/<d>*``); a missing one is a gap with how to
  add it.

``tag(project, cards)`` gives the Board's cards their ``discipline`` (kernel/organic_board.py groups by it).
Reading writes nothing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from kernel import board_variants
from kernel import discipline_signals as signals
from kernel.work_structures import COLUMNS, _first, _records, _words

FIELD_KEYS = ("discipline", "team", "department", "role", "label", "labels", "area", "track", "craft")
DEV_DISCIPLINES = ("engineering", "backend", "frontend", "infra", "ops", "qa")
NOT_SAID = "not said"
MAX_FILE = 3 * 1024 * 1024
MAX_FILES = 40


def roots(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """The scan's folders that are on this computer: their label and path."""
    return [{"label": str(r.get("label") or "main"), "path": str(r["path"])} for r in doc.get("roots") or []
            if r.get("path") and r.get("here", True) is not False and Path(str(r["path"])).is_dir()]


def _root_path(rts: list[dict[str, Any]], label: Any) -> Path | None:
    hit = next((r for r in rts if r["label"] == str(label)), None) or (rts[0] if len(rts) == 1 else None)
    return Path(hit["path"]) if hit else None


def _lists(doc: dict[str, Any]) -> list[tuple[str, str]]:
    """The JSON lists the scan's own cards came from: (root label, relative path)."""
    paths: dict[tuple[str, str], None] = {}
    for c in doc.get("cards") or []:
        src = c.get("source") or {}
        if src.get("kind") == "own" and str(src.get("path") or "").lower().endswith(".json"):
            paths[(str(src.get("root") or c.get("part") or "main"), str(src["path"]))] = None
    return list(paths)[:MAX_FILES]


def _load(base: Path, rel: str) -> Any:
    """A JSON list inside ``base``, or None (outside it, too large, unreadable)."""
    try:
        file = (base / rel).resolve()
        if not file.is_relative_to(base.resolve()) or file.stat().st_size > MAX_FILE:
            return None
        return json.loads(file.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return None


def item_fields(doc: dict[str, Any], rts: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The fields a card's own item keeps that the scan does not: its discipline words, needs and due date, by
    code (upper case), read from the JSON lists the cards came from."""
    out: dict[str, dict[str, Any]] = {}
    for root, rel in _lists(doc):
        base = _root_path(rts, root)
        got = _load(base, rel) if base is not None else None
        for _, recs in _records(got) if got is not None else []:
            for rec in recs:
                code = _words(_first(rec, "code", "key", "id", "ref", "number", "story_id", "task_id"), 40).upper()
                if code:
                    out.setdefault(code, signals.fields_of(rec) | {"path": rel})
    return out


def _match(words: str, disc: list[dict[str, Any]]) -> str | None:
    low = " ".join(str(words or "").lower().replace("_", " ").split())
    if not low:
        return None
    for d in disc:
        names = {d["id"].replace("_", " "), d["label"].lower(), *d.get("words", []), *d.get("teams", [])}
        if low in names or any(low == n or low.startswith(n + " ") or low.endswith(" " + n) for n in names if n):
            return d["id"]
    return None


def _by_folder(path: str, disc: list[dict[str, Any]]) -> str | None:
    low = str(path or "").replace("\\", "/").lower().lstrip("./")
    best, size = None, 0
    for d in disc:
        for f in d.get("folders") or []:
            pat = f.lower().strip("/").replace("*", "")
            if pat and (low == pat or low.startswith(pat + "/")) and len(pat) > size:
                best, size = d["id"], len(pat)
    return best


def _by_owner(owner: Any, disc: list[dict[str, Any]]) -> str | None:
    words = str(owner or "").lower().replace("@", " ").replace("/", " ").replace(",", " ").split()
    return next((hit for hit in (_match(w, disc) for w in words) if hit), None)


def discipline_of(card: dict[str, Any], fields: dict[str, Any], disc: list[dict[str, Any]]) -> tuple[str, str]:
    """A card's discipline and how it was found: its item's field, its folder, its part or its owner's team."""
    own = fields.get(str(card.get("code") or "").upper()) or {}
    part = str(card.get("part") or "")
    ways = ((lambda: next((h for h in (_match(w, disc) for w in own.get("words") or []) if h), None),
             "its item says so"),
            (lambda: _by_folder(str((card.get("source") or {}).get("path") or ""), disc),
             "its file is in the discipline's folder"),
            (lambda: _match(part, disc) or _by_folder(part, disc), "it comes from the discipline's part"),
            (lambda: _by_owner(card.get("owner"), disc), "its owner's team"))
    for find, how in ways:
        hit = find()
        if hit:
            return hit, how
    return NOT_SAID, "nothing says which discipline"


def _cards(project: Any, doc: dict[str, Any]) -> list[dict[str, Any]]:
    from kernel import board_moves

    return board_moves.apply(project, [c for c in doc.get("cards") or [] if not c.get("old")])


def tag(project: Any, cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The Board's cards with their ``discipline`` when the project's variant is disciplines (else as they are)."""
    from kernel import project_scan

    var = board_variants.get(project.factory, project)
    if var["variant"] != "disciplines":
        return cards
    doc = project_scan.latest(project) or {}
    fields = item_fields(doc, roots(doc))
    return [c | {"discipline": discipline_of(c, fields, var["disciplines"])[0]} for c in cards]


def _lanes(cards: list[dict[str, Any]], disc: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = {d["id"]: {"id": d["id"], "label": d["label"], "counts": {c: 0 for c in COLUMNS}, "total": 0,
                     "owners": set(), "cards": []} for d in disc}
    out[NOT_SAID] = {"id": NOT_SAID, "label": "Not said", "counts": {c: 0 for c in COLUMNS}, "total": 0,
                     "owners": set(), "cards": []}
    for c in cards:
        lane = out[c["discipline"]]
        lane["counts"][c["column"]] += 1
        lane["total"] += 1
        if c.get("owner"):
            lane["owners"].add(str(c["owner"]))
        if len(lane["cards"]) < 60:
            lane["cards"].append({k: c.get(k) for k in ("id", "code", "title", "column", "status", "owner",
                                                        "blocked", "discipline_by")})
    rows = [v | {"owners": sorted(v["owners"])[:12]} for v in out.values()]
    return [r for r in rows if r["id"] != NOT_SAID or r["total"]]


def _owner_matches(owner: str, person: str) -> bool:
    o, p = " ".join(owner.lower().split()), " ".join(person.lower().split())
    if not o or not p:
        return False
    return o == p or o == p.split()[0] or p == o.split()[0]


def my_disciplines(lanes: list[dict[str, Any]], disc: list[dict[str, Any]], persona: str | None,
                   person: str | None) -> list[str]:
    """The disciplines a developer belongs to: lanes owning their cards, else their name's team word, else dev lanes."""
    if persona != "developer":
        return []
    if person:
        owned = [ln["id"] for ln in lanes if ln["id"] != NOT_SAID
                 and any(_owner_matches(o, person) for o in ln.get("owners") or [])]
        if owned:
            return owned
        by_name = _by_owner(person, disc)
        if by_name:
            return [by_name]
    return [d["id"] for d in disc if d["id"] in DEV_DISCIPLINES][:3]


def _needs_for_persona(rows: list[dict[str, Any]], disc: list[dict[str, Any]], persona: str | None,
                       mine: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Order and tag needs by persona: a developer sees their discipline's first, production sees late first."""
    order = {"late": 0, "open": 1, "met": 2}
    mine_set = set(mine)
    tagged = [n | {"on_mine": bool(mine_set and (n["from"] in mine_set or n["to"] in mine_set))} for n in rows]
    labels = {d["id"]: d["label"] for d in disc}
    if persona == "developer" and mine_set:
        ordered = sorted(tagged, key=lambda n: (not n["on_mine"], n["to"] not in mine_set,
                                                order.get(n["state"], 9), -(n.get("open_days") or 0)))
        who = ", ".join(labels.get(d, d) for d in mine)
        return ordered, {"persona": persona, "focus": "mine", "disciplines": mine,
                         "said": f"Needs on {who} first"}
    ordered = sorted(tagged, key=lambda n: (order.get(n["state"], 9), -(n.get("open_days") or 0)))
    said = "Late needs first (production)" if persona in ("product_owner", "business_owner") else "Late needs first"
    return ordered, {"persona": persona, "focus": "late", "disciplines": [], "said": said}


def view(project: Any, *, persona: str | None = None, person: str | None = None) -> dict[str, Any]:
    """The discipline board of a project: lanes, needs, heartbeats and handbooks, or why it does not apply yet."""
    from kernel import project_scan

    var = board_variants.get(project.factory, project)
    base = {"project": project.pid, "variant": var, "applies": var["variant"] == "disciplines"}
    if not base["applies"]:
        return base | {"why": "this project's Board is the standard one: switch it to disciplines to see them",
                       "next": "variant"}
    doc = project_scan.latest(project)
    disc = var["disciplines"]
    if doc is None:
        _, needs_view = _needs_for_persona([], disc, persona, my_disciplines([], disc, persona, person))
        return base | {"scanned": False, "disciplines": _lanes([], disc), "needs": [], "needs_view": needs_view,
                       "heartbeats": [signals.not_measured(d) for d in disc], "handbooks": [],
                       "why": "the project was not scanned yet", "next": "scan"}
    rts = roots(doc)
    fields = item_fields(doc, rts)
    cards = []
    for c in _cards(project, doc):
        did, how = discipline_of(c, fields, disc)
        cards.append(c | {"discipline": did, "discipline_by": how})
    now = project.factory.clock.now()
    lanes = _lanes(cards, disc)
    mine = my_disciplines(lanes, disc, persona, person)
    needs, needs_view = _needs_for_persona(signals.needs(cards, fields, rts, disc, now), disc, persona, mine)
    return base | {"scanned": True, "scan": {"id": doc.get("id"), "at": doc.get("at")},
                   "disciplines": lanes, "needs": needs, "needs_view": needs_view,
                   "late": sum(1 for n in needs if n["state"] == "late"),
                   "heartbeats": signals.heartbeats(cards, rts, disc, now),
                   "handbooks": signals.handbooks(rts, disc)}


__all__ = ["NOT_SAID", "discipline_of", "item_fields", "my_disciplines", "roots", "tag", "view"]
