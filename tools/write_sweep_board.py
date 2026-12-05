"""The write sweep's resolvers for the Board's variants and the board kept outside git (tools/write_sweep.py, FR-SWP1;
FR-STA2, FR-XBD1, FR-STA1-AC-18). Each reads the record its operation acts on the way its own view reads it, and
returns the project and the arguments; with none it raises NotPressed("nothing").

Nothing here reaches outside the copy: the board is linked as one only a coding agent reaches (kind ``agent``), so
reading it reads the agent's last report, and an export is imported from the text below. Pushing to the board and
settling a conflict need a difference between the board and the project's own cards, and a demo home's scans hold
no card: they are not pressed there (tests/test_write_sweep.py says so).
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_areas import _main
from write_sweep_args import NotPressed, _projects
from write_sweep_records import _any

Found = tuple[Any, dict[str, Any]]
ADDRESS = "https://boards.example.com/sweep/board-1"
EXPORT = json.dumps([{"id": "sw-1", "code": "SW-1", "title": "A card the sweep imported", "status": "todo"}])


def variant(f: Any) -> Found:
    return _main(f), {"variant": "disciplines", "preset": "game_studio", "scope": "project"}


def variant_platform(f: Any) -> Found:
    return None, {"variant": "standard"}


def link(f: Any) -> Found:
    return _main(f), {"kind": "agent", "address": ADDRESS, "direction": "both"}


def linked(f: Any) -> Found:
    from kernel import board_link

    p = next((p for p in _projects(f) if board_link.get(p)["linked"]), None)
    if p is None:
        raise NotPressed("nothing", "a project with a board kept outside git linked")
    return p, {}


def to_push(f: Any) -> Found:
    from kernel import board_sync

    def read(p: Any) -> dict[str, Any] | None:
        ids = [d["id"] for d in board_sync.plan(p)["deltas"] if d.get("ticked")]
        return {"deltas": ids} if ids else None
    return _any(f, read, "a change to push to a linked board")


def to_settle(f: Any) -> Found:
    from kernel import board_sync

    def read(p: Any) -> dict[str, Any] | None:
        d = next((d for d in board_sync.plan(p)["deltas"] if d["kind"] in ("conflict", "only_theirs")), None)
        return {"delta": d["id"], "keep": "ours" if d["kind"] == "conflict" else "ignore"} if d else None
    return _any(f, read, "a board conflict, or an item only the board holds")


def export(f: Any) -> Found:
    return _main(f), {"data": EXPORT, "format": "json"}


BOARD: dict[str, Callable[[Any], Found]] = {
    "set_board_variant": variant, "set_board_variant_platform": variant_platform, "link_external_board": link,
    "pull_external_board": linked, "push_external_board": to_push, "resolve_board_conflict": to_settle,
    "import_external_board": export,
}

__all__ = ["BOARD"]
