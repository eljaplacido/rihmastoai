"""The organic board's own work for the write-route and command inventories (FR-OBD1): a scan kept with one card of
the project's own, so a card can be moved, its move taken back, a proposal dismissed and restored, the session hooks
set and a person's lane choices kept. Every name and card is invented here.

``write_rows(case, w)`` gives the signed writes for tests/test_brief_ln.py (and so tests/test_access.py);
``prefs_row(w)`` the lane choices, kept outside every ledger; ``cli_writes(pid)`` the signed commands for
tests/test_access.py. ``scan_doc(project, cards)`` keeps a scan with the cards given, as kernel/project_scan.py does.
"""

from __future__ import annotations

from typing import Any

CARD = "own-0b0a7d1e2f30"
SCAN = "SCAN-9999"


def card(cid: str = CARD, code: str = "S1-1", title: str = "Log in with a one-time code", column: str = "backlog",
         status: str = "todo", part: str = "main", kind: str = "own", **more: Any) -> dict[str, Any]:
    """One card in the scan's own shape."""
    return {"id": cid, "code": code, "title": title, "column": column, "status": status,
            "source": {"kind": kind, "said": "the project's own work list", "root": part, "path": "backlog.json",
                       "line": 3}, "part": part, "at": "2026-12-01T10:00:00Z", "confidence": "high", **more}


def scan_doc(project: Any, cards: list[dict[str, Any]], number: int = 9999, **more: Any) -> dict[str, Any]:
    """A scan kept for the project with these cards (written where kernel/project_scan.py keeps its scans)."""
    from kernel.store import write_json

    doc = {"id": f"SCAN-{number:04d}", "at": project.factory.clock.stamp(), "by": {"person": "Dana Example",
                                                                                   "persona": "developer"},
           "roots": [], "structure": {"items": len(cards), "epics": [], "sources": [], "boards": [], "owners": [],
                                      "decisions": [], "contracts": [], "agent": [], "checkpoints": [], "docs": []},
           "cards": cards, "counts": {}, "old": 0, "by_source": {}, "deploy": [], "ci": [], "origin": {},
           "sessions": {"found": 0}, "missing": [], **more}
    write_json(project.path("scans", f"SCAN-{number:04d}.json"), doc)
    return doc


def stand_in(case: Any) -> None:
    """A test case's stand-in project (tests/status_fakes.py) with today's clock and fresh caches:
    ``case.p``, ``case.main``, ``case.run`` and ``case.home``."""
    import datetime as dt
    import tempfile
    from pathlib import Path

    import status_fakes as sf

    from kernel import board_more_cards, project_origin
    from kernel.store import FixedClock

    case.factory.clock = FixedClock(dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
    project_origin.clear_cache()
    board_more_cards.clear_cache()
    root = Path(tempfile.mkdtemp(dir=case.tmp))
    case.p, case.main, case.run, case.home = sf.project(case.factory, root)


def stand_in_case() -> Any:
    """A FactoryTestCase whose setUp makes the stand-in project (``stand_in``)."""
    from factory_fakes import FactoryTestCase

    class StandInCase(FactoryTestCase):
        def setUp(self) -> None:
            super().setUp()
            stand_in(self)

    return StandInCase


def _with_card(b: Any, path: str) -> str:
    """The route's path, with the scan holding the card kept first (before the home's tree is compared)."""
    if not b.path("scans", f"{SCAN}.json").exists():
        scan_doc(b, [card()])
    return path


def _accept_route(case: Any) -> tuple[str, str]:
    """An attached project with an unmapped proposed source and its first key (FR-STA1-AC-25)."""
    from native_fixture import make_repo

    from kernel import scan_proposals
    from kernel.attach import attach

    repo = case.tmp / "scan-accept-repo"
    if not (repo / ".git").exists():
        make_repo(repo)
    found = [p for p in case.factory.projects() if p.meta.get("title") == "Scan accept board"]
    proj = found[0] if found else attach(case.factory, "Scan accept board", repo=repo, person="Ida Example",
                                         persona="developer")
    props = scan_proposals.sources(proj)
    return f"/api/projects/{proj.pid}/scan/accept", props[0]["key"] if props else "missing"


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """A card moved and its move taken back, a proposal dismissed and restored, the session hooks set: each signed."""
    b = w["built"]
    base = f"/api/projects/{b.pid}"
    dev = {"persona": "developer"}
    acc_path, acc_key = _accept_route(case)
    return [
        ("post_board_move", "POST", lambda got: _with_card(b, f"{base}/board/organic/move"),
         lambda who, got: {"card": CARD, "to": "review", "person": who, **dev}),
        ("post_board_unmove", "POST", lambda got: _with_card(b, f"{base}/board/organic/unmove"),
         lambda who, got: {"card": CARD, "person": who, **dev}),
        ("post_scan_proposals", "POST", lambda got: _with_card(b, f"{base}/scan/proposals"),
         lambda who, got: {"dismiss": [CARD], "reason": "not this", "person": who, **dev}),
        ("post_scan_proposals_restore", "POST", f"{base}/scan/proposals/restore",
         lambda who, got: {"ids": [CARD], "person": who, **dev}),
        ("post_scan_accept", "POST", acc_path,
         lambda who, got: {"keys": [acc_key], "person": who, **dev}),
        ("put_board_hooks", "PUT", f"{base}/board/hooks",
         lambda who, got: {"rescan_on_end": False, "person": who, **dev}),
    ]


def prefs_row(w: dict[str, Any]) -> tuple[Any, ...]:
    """A person's lane choices on the built project's Board: kept per person, outside every ledger."""
    b = w["built"].pid
    return ("put_board_prefs", "PUT", "/api/board/prefs",
            lambda who, got: {"scope": b, "prefs": {"by": "owner", "folded": ["main"]}, "person": who,
                              "persona": "developer"})


def cli_writes(pid: str) -> dict[str, list[str]]:
    """The signed `rihmasto board` commands, each with a persona the local user is not granted."""
    who = ["--person", "Mallory Example", "--persona", "developer"]
    return {"board move": ["board", "move", pid, "S1-1", "done", *who],
            "board unmove": ["board", "unmove", pid, "S1-1", *who]}


__all__ = ["CARD", "card", "cli_writes", "prefs_row", "scan_doc", "stand_in", "stand_in_case", "write_rows"]
