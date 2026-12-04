"""Board variants and the board kept outside git, for the write-route inventories (FR-STA2, FR-XBD1): the platform
default and a project's own variant set, a board's export imported, the board linked as one an agent carries (so no
network is reached), read, its changes pushed (to the agent's outbox, as a job) and an item only the board holds
ignored. Every name, address and item is invented here.

``write_rows(case, w)`` gives the signed writes for tests/test_brief_ln.py (and so tests/test_access.py).
``EXPORT`` is a small board export; ``settled(project, path)`` waits for a push's job to end.
"""

from __future__ import annotations

import json
from typing import Any

import board_fakes

EXPORT = json.dumps([
    {"id": "7", "code": "S1-1", "title": "Log in with a one-time code", "status": "In Progress"},
    {"id": "8", "title": "Only on the studio board", "status": "Todo"},
])
ADDRESS = "https://boards.example.com/studio/board-1"
SECOND = board_fakes.card("own-0b0a7d1e2f31", "S1-2", "Reset a password", "in_progress")


def settled(project: Any, path: str) -> str:
    """``path``, once the push's job ended: nothing writes behind the next request's back."""
    import time

    from kernel import board_sync, progress

    until = time.monotonic() + 30
    while time.monotonic() < until:
        rep = progress.live(progress.key_for(project, board_sync.KIND))
        if rep is None or rep.since(0)["state"] != "running":
            break
        time.sleep(0.05)
    return path


def _scanned(b: Any, path: str) -> str:
    """The route's path, with the Board's scan holding a second own card kept first (before the home's tree is
    compared): it is not on the board, so the plan offers to create it there."""
    from kernel.store import read_json, write_json

    kept = b.path("scans", f"{board_fakes.SCAN}.json")
    if not kept.exists():
        board_fakes.scan_doc(b, [board_fakes.card(), SECOND])
        return path
    doc = read_json(kept)
    if all(c.get("id") != SECOND["id"] for c in doc["cards"]):
        write_json(kept, doc | {"cards": [*doc["cards"], SECOND]})
    return path


def _delta(b: Any, kind: str) -> str:
    from kernel import board_sync

    return next(d["id"] for d in board_sync.plan(b)["deltas"] if d["kind"] == kind)


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """Each signed write of the Board's variants and the external board, in an order where each one's target exists."""
    b = w["built"]
    base = f"/api/projects/{b.pid}"
    po = {"persona": "product_owner"}
    dev = {"persona": "developer"}
    return [
        ("put_board_variant_platform", "PUT", "/api/board/variant",
         lambda who, got: {"variant": "standard", "person": who, **po}),
        ("put_board_variant", "PUT", f"{base}/board/variant",
         lambda who, got: {"variant": "disciplines", "preset": "game_studio", "person": who, **po}),
        ("post_board_external_import", "POST", lambda got: _scanned(b, f"{base}/board/external/import"),
         lambda who, got: {"data": EXPORT, "format": "json", "person": who, **dev}),
        ("put_board_link", "PUT", f"{base}/board/link",
         lambda who, got: {"kind": "agent", "address": ADDRESS, "direction": "both", "person": who, **dev}),
        ("post_board_pull", "POST", f"{base}/board/sync/pull", lambda who, got: {"person": who, **dev}),
        ("post_board_sync", "POST", f"{base}/board/sync",
         lambda who, got: {"deltas": [_delta(b, "create")], "person": who, **dev}),
        ("post_board_resolve", "POST", lambda got: settled(b, f"{base}/board/sync/resolve"),
         lambda who, got: {"delta": _delta(b, "only_theirs"), "keep": "ignore", "person": who, **dev}),
    ]


__all__ = ["ADDRESS", "EXPORT", "settled", "write_rows"]
