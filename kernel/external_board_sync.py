"""The pure diff between a board kept outside git and what Rihmasto knows of the same work (FR-XBD1-AC-3).

No reading, no writing: kernel/board_sync.py gives the two sides and the sync state, and keeps what comes out.

- **Matching**: an external item meets one of ours by the explicit mapping (a card id kept for that item), then by
  its item code (kernel/work_structures.py ``CODE``: ``GAME-12``), then by its normalised title. Each pair says how.
- **Deltas**, each with a stable id:

  - ``push``: theirs is behind ours (ours moved on since the last sync, or, never synced, ours is further along);
  - ``pull``: ours is behind theirs: the external item is shown as a card with its own word (the project's own files
    are the project's to change: Rihmasto never writes them);
  - ``create``: open work of ours the board does not hold, offered to create there;
  - ``only_theirs``: an item only the board holds, shown as a card, offered to ignore;
  - ``conflict``: both sides changed since the last sync and differ: listed, never overwritten, until a person keeps
    ours or keeps theirs (``decided``).

The push side is ticked by default; a link that only pulls lists its push deltas as held ("the link only pulls").
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from kernel.work_structures import CODE, COLUMNS

RANK = {c: i for i, c in enumerate(COLUMNS)}
KINDS = ("push", "pull", "create", "only_theirs", "conflict")
WORDS = {"push": "the board is behind: push our state there", "pull": "we are behind the board: shown as its card",
         "create": "our open work the board does not hold: create it there",
         "only_theirs": "only on the board: shown as a card", "conflict": "both changed since the last sync"}


def norm(title: Any) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(title or "").lower()))


def _code(rec: dict[str, Any]) -> str:
    code = str(rec.get("code") or "").strip().upper()
    if CODE.fullmatch(code):
        return code
    m = CODE.search(str(rec.get("title") or ""))   # an issue's number (#12) is not the work's code its title says
    return m.group(1).upper() if m else code


def did(kind: str, external_id: Any, card: Any) -> str:
    return "D-" + hashlib.sha1(f"{kind}|{external_id}|{card}".encode()).hexdigest()[:10]


def _index(ours: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    by_code: dict[str, dict[str, Any]] = {}
    by_title: dict[str, dict[str, Any]] = {}
    for o in ours:
        if _code(o):
            by_code.setdefault(_code(o), o)
        if norm(o.get("title")):
            by_title.setdefault(norm(o.get("title")), o)
    return by_code, by_title


def _hit(t: dict[str, Any], keys: tuple[tuple[dict[str, Any], str, str], ...],
         used: set[str]) -> tuple[dict[str, Any] | None, str]:
    """The first of ours that ``t`` meets by link, code or title, not taken yet, and how."""
    for index, key, how in keys:
        o = index.get(key) if key else None
        if o is not None and str(o["id"]) not in used:
            return o, how
    return None, ""


def match(theirs: list[dict[str, Any]], ours: list[dict[str, Any]],
          mapping: dict[str, str]) -> tuple[list[tuple[dict[str, Any], dict[str, Any], str]], list[dict[str, Any]],
                                            list[dict[str, Any]]]:
    """Pairs (theirs, ours, how), the external items left alone, and ours left alone."""
    by_id = {str(o.get("id")): o for o in ours}
    by_code, by_title = _index(ours)
    used: set[str] = set()
    pairs, alone = [], []
    for t in theirs:
        hit, how = _hit(t, ((by_id, mapping.get(str(t.get("id") or "")) or "", "linked"), (by_code, _code(t), "code"),
                            (by_title, norm(t.get("title")), "title")), used)
        if hit is None:
            alone.append(t)
            continue
        used.add(str(hit["id"]))
        pairs.append((t, hit, how))
    return pairs, alone, [o for o in ours if str(o.get("id")) not in used]


def word_for(col: str, status_map: dict[str, str], vocab: list[str]) -> str:
    """The board's own word for a column: the first word the map sends there, else the first word of the model's
    vocabulary that lands there (kernel/board_model.py: by the word, else by its place), else the column's."""
    from kernel.board_model import column_for

    hit = next((w for w, c in status_map.items() if c == col), None)
    if hit:
        return hit
    model = {"statuses": {"items": list(vocab)}}
    hit = next((w for w in vocab if column_for(w, model)["column"] == col), None)
    return hit or {"backlog": "todo", "in_progress": "in progress", "review": "review", "done": "done"}[col]


def _pair_delta(t: dict[str, Any], o: dict[str, Any], state: dict[str, Any]) -> dict[str, Any] | None:
    ours, theirs = str(o.get("column")), str(t.get("column"))
    tid = str(t.get("id"))
    synced = (state.get("synced") or {}).get(tid) or {}
    decided = (state.get("decided") or {}).get(tid) or {}
    if ours == theirs:
        return None
    if decided and decided.get("ours") == ours and decided.get("theirs") == theirs:
        return None if decided.get("keep") == "theirs" else {"kind": "push", "decided": "kept ours"}
    if synced:
        ours_moved, theirs_moved = synced.get("ours") != ours, synced.get("theirs") != theirs
        if ours_moved and theirs_moved:
            return {"kind": "conflict"}
        return {"kind": "push" if ours_moved else "pull"}
    return {"kind": "push" if RANK.get(ours, 0) > RANK.get(theirs, 0) else "pull"}


def _paired(t: dict[str, Any], o: dict[str, Any], how: str, d: dict[str, Any], status_map: dict[str, str],
            vocab: list[str]) -> dict[str, Any]:
    return d | {"external_id": t.get("id"), "card": o.get("id"), "code": _code(o) or _code(t),
                "title": t.get("title") or o.get("title"), "ours": o.get("column"), "theirs": t.get("column"),
                "their_word": t.get("status") or "", "to_word": word_for(str(o.get("column")), status_map, vocab),
                "matched_by": how, "url": t.get("url") or "", "source": o.get("source")}


def _alone(t: dict[str, Any]) -> dict[str, Any]:
    return {"kind": "only_theirs", "external_id": t.get("id"), "card": None, "code": _code(t), "title": t.get("title"),
            "ours": None, "theirs": t.get("column"), "their_word": t.get("status"), "url": t.get("url") or ""}


def _create(o: dict[str, Any], status_map: dict[str, str], vocab: list[str]) -> dict[str, Any]:
    return {"kind": "create", "external_id": None, "card": o.get("id"), "code": _code(o), "title": o.get("title"),
            "ours": o.get("column"), "theirs": None, "to_word": word_for(str(o.get("column")), status_map, vocab),
            "source": o.get("source")}


def _finish(d: dict[str, Any], direction: str) -> dict[str, Any]:
    """A delta with its id, its words, whether it is held (a pull-only link) and whether it is ticked."""
    d["id"] = did(d["kind"], d.get("external_id"), d.get("card"))
    d["said"] = WORDS[d["kind"]]
    pushing = d["kind"] in ("push", "create")
    d["held"] = "the link only pulls" if pushing and direction == "pull" else None
    d["ticked"] = pushing and not d["held"]
    return d


def plan(theirs: list[dict[str, Any]], ours: list[dict[str, Any]], state: dict[str, Any], *, direction: str,
         status_map: dict[str, str], vocab: list[str] | None = None) -> list[dict[str, Any]]:
    """Every delta between the two sides, push first, each with the words to show and whether it is ticked."""
    vocab = vocab or []
    pairs, alone, mine = match(theirs, ours, state.get("mapping") or {})
    out = [_paired(t, o, how, d, status_map, vocab) for t, o, how in pairs
           if (d := _pair_delta(t, o, state)) is not None]
    out += [_alone(t) for t in alone]
    out += [_create(o, status_map, vocab) for o in mine if o.get("column") != "done" and o.get("offer", True)]
    ignored = set(state.get("ignored") or [])
    rows = [r for r in (_finish(d, direction) for d in out) if r["id"] not in ignored]
    return sorted(rows, key=lambda d: (KINDS.index(d["kind"]), str(d.get("code") or ""), str(d.get("title"))))


def counts(deltas: list[dict[str, Any]]) -> dict[str, int]:
    return {k: sum(1 for d in deltas if d["kind"] == k) for k in KINDS}


__all__ = ["KINDS", "RANK", "counts", "did", "match", "norm", "plan", "word_for"]
