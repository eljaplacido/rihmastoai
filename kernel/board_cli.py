"""`rihmasto board`, part of the command line (kernel/cli.py): the organic board from a terminal (FR-OBD1), so a
coding agent or a person moves a card as the Board's one click does.

    rihmasto board show <pid> [--by part|owner|epic|source|none] [--part LABEL]   the Board, as the cockpit serves it
    rihmasto board move <pid> <card|code> <column> --person ... --persona ...     a card to another column
    rihmasto board unmove <pid> <card|code> --person ... --persona ...            the move taken back

A card is named by its id or by its code (S1-2). The writes are signed and in the ledger, as the cockpit's are.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from kernel import board_moves, organic_board
from kernel.people import PERSONAS
from kernel.work_structures import COLUMNS

Args = argparse.Namespace


def add_parsers(sub: Any) -> None:
    """Add `board` to `rihmasto`'s subcommands."""
    board = sub.add_parser("board", help="a project's own work on the organic board: show, move a card (FR-OBD1)"
                           ).add_subparsers(dest="sub", required=True)
    show = board.add_parser("show", help="the Board as the cockpit serves it")
    show.add_argument("pid")
    show.add_argument("--by", choices=organic_board.GROUPS)
    show.add_argument("--part")
    for name, said in (("move", "move a card to another column"), ("unmove", "take a card's move back")):
        p = board.add_parser(name, help=said)
        p.add_argument("pid")
        p.add_argument("card", help="the card's id or its code")
        if name == "move":
            p.add_argument("column", choices=COLUMNS)
        p.add_argument("--person", required=True)
        p.add_argument("--persona", required=True, choices=PERSONAS)


def card_id(project: Any, said: str) -> str:
    """The card's id from its id or its code in the latest scan; an unknown or ambiguous code is refused."""
    from kernel import project_scan

    cards = (project_scan.latest(project) or {}).get("cards") or []
    if any(c.get("id") == said for c in cards):
        return said
    hits = [c["id"] for c in cards if str(c.get("code") or "").lower() == said.strip().lower()]
    if len(hits) != 1:
        raise ValueError(f"no single card {said} on the Board ({len(hits)} fit): name it by its id")
    return str(hits[0])


def _show(f: Any, a: Args) -> dict[str, Any]:
    project = f.project(a.pid)
    if a.part:
        from kernel import organic_board_part

        b = organic_board_part.for_part(project, a.part, by=a.by)
    else:
        b = organic_board.board(project, a.by)
    keep = ("id", "code", "title", "column", "status", "part", "owner", "moved", "live")
    return {k: v for k, v in b.items() if k != "cards"} | {"cards": [{k: c.get(k) for k in keep} for c in b["cards"]]}


def _move(f: Any, a: Args) -> dict[str, Any]:
    project = f.project(a.pid)
    return board_moves.move(project, card_id(project, a.card), a.column, person=a.person, persona=a.persona)


def _unmove(f: Any, a: Args) -> dict[str, Any]:
    project = f.project(a.pid)
    return board_moves.undo(project, card_id(project, a.card), person=a.person, persona=a.persona)


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {"board show": _show, "board move": _move,
                                                              "board unmove": _unmove}


def handlers(show: Callable[[Any], Any], say: Any = None) -> dict[str, Callable[[Any, Args], int]]:
    """The commands, each printing its answer with ``show``; a refusal is one line and exit 2, as `rihmasto dev`."""
    from kernel.devcli import _run as wrap

    return {name: wrap(show, name, fn) for name, fn in COMMANDS.items()}


__all__ = ["COMMANDS", "add_parsers", "card_id", "handlers"]
