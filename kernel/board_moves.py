"""Moving a card on the organic board is one click (FR-OBD1-AC-2): signed, ledgered, and the source stays master.

A person (or an agent through the command line) moves one of the project's own cards to another column. The move is
kept in Rihmasto's own records of the project (``board_moves.json``), never in the project's folders:
``{card_id: {to, from, source_status, code, title, person, persona, at}}``, and the ledger records
``board_card_moved``. When the Board is read, ``apply`` puts each moved card in its new column with ``moved`` (who,
when, and what its source still says). A move lapses once a later scan reads another status word for that card than
the one it had when it was moved: the project's own record changed, so the source is master again, and the card says
so (``move_lapsed``: "the source now says X") instead of being moved. ``undo`` takes a move back, also ledgered.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person
from kernel.work_structures import COLUMNS

FILE = "board_moves.json"


def _signed(person: str, persona: str) -> str:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a card is moved by a named person")
    if persona not in PERSONAS:
        raise ValueError(f"persona must be one of {', '.join(PERSONAS)}")
    return person.strip()


def moves(project: Any) -> dict[str, dict[str, Any]]:
    got = project.read(FILE, {}) or {}
    return {k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def _card(project: Any, card_id: str) -> dict[str, Any]:
    from kernel import project_scan

    doc = project_scan.latest(project)
    if doc is None:
        raise ValueError("the project was never scanned: Scan this project puts its work on the Board first")
    found = next((c for c in doc.get("cards") or [] if c.get("id") == card_id), None)
    if found is None:
        raise KeyError(f"no card {card_id} in the latest scan ({doc.get('id')})")
    return dict(found)


def move(project: Any, card_id: str, to: str, *, person: str, persona: str) -> dict[str, Any]:
    """Move one card of the latest scan to the column ``to``; signed and ledgered."""
    who = _signed(person, persona)
    if to not in COLUMNS:
        raise ValueError(f"the column is one of {', '.join(COLUMNS)}")
    card = _card(project, card_id)
    kept = moves(project)
    was = (kept.get(card_id) or {}).get("to") or card["column"]
    row = {"to": to, "from": was, "source_status": str(card.get("status") or ""), "code": card.get("code") or "",
           "title": card.get("title") or "", "person": who, "persona": persona, "at": project.factory.clock.stamp()}
    kept[card_id] = row
    project.write(FILE, kept)
    project.log("board_card_moved", {"card": card_id, "code": row["code"], "title": row["title"][:200],
                                     "from": was, "to": to, "person": who, "persona": persona})
    return {"card": card_id, "move": row, "said": f"Moved {row['code'] or row['title'][:60]} to {to.replace('_', ' ')}"
            f" (its source still says {row['source_status'] or card['column'].replace('_', ' ')})."}


def undo(project: Any, card_id: str, *, person: str, persona: str) -> dict[str, Any]:
    """Take a move back: the card stands where its own source puts it again; signed and ledgered."""
    who = _signed(person, persona)
    kept = moves(project)
    row = kept.pop(card_id, None)
    if row is None:
        raise KeyError(f"card {card_id} was not moved")
    project.write(FILE, kept)
    project.log("board_card_unmoved", {"card": card_id, "code": row.get("code") or "", "was": row.get("to"),
                                       "person": who, "persona": persona})
    return {"card": card_id, "said": "The move is taken back: the card stands where its own source puts it."}


def apply(project: Any, cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cards with each move applied (copies; the kept scan is never changed); a lapsed move is said, not applied."""
    kept = moves(project)
    if not kept:
        return cards
    out = []
    for c in cards:
        m = kept.get(str(c.get("id")))
        if m is None or m.get("to") not in COLUMNS:
            out.append(c)
            continue
        now_says = str(c.get("status") or "")
        if now_says != str(m.get("source_status") or ""):
            says = now_says or c["column"].replace("_", " ")
            out.append(c | {"move_lapsed": {"to": m["to"], "by": m.get("person"), "at": m.get("at"),
                                            "said": f"the source now says {says}"}})
            continue
        out.append(c | {"column": m["to"], "moved": {"to": m["to"], "from": c["column"], "by": m.get("person"),
                                                     "persona": m.get("persona"), "at": m.get("at"),
                                                     "source_says": now_says or c["column"].replace("_", " ")}})
    return out


__all__ = ["FILE", "apply", "move", "moves", "undo"]
