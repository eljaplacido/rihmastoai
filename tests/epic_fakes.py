"""A saved scan of the demo's shipment webhook with its own epics and items (tests/test_epics_own.py and the epic
tests beside it): an own epic CHECKOUT declared in its own file, items that name it, one that names an epic the files
never declare (Alerts), and one under no epic."""

from __future__ import annotations

from typing import Any

from kernel.store import write_json

EPICS_FILE, STORIES = "planning/epics.json", "planning/stories.json"


def _card(code: str, title: str, column: str, epic: str, line: int) -> dict[str, Any]:
    return {"id": f"own-{code.lower()}", "code": code, "title": title, "column": column, "status": column,
            "source": {"kind": "own", "said": "the project's own work list", "root": "main", "path": STORIES,
                       "line": line}, "part": "main", "at": None, "confidence": "high", "owner": "", "epic": epic}


def own_scan(project: Any, number: int = 1) -> dict[str, Any]:
    """Keep a scan of ``project`` that found its own epics and items, as kernel/project_scan.py keeps one."""
    doc = {"id": f"SCAN-{number:04d}", "at": project.factory.clock.stamp(),
           "by": {"person": "Pia Product", "persona": "product_owner"},
           "roots": [], "structure": {"items": 4, "epics": [{
               "id": "CHECKOUT", "title": "Incoming stock is counted", "stage": "doing", "owner": "Olli Owner",
               "holds": 2, "path": EPICS_FILE, "line": 3, "root": "main"}]},
           "cards": [_card("S-1", "R-1 a shipment event is recorded (T-001)", "done", "CHECKOUT", 4),
                     _card("S-2", "R-2 duplicates count once", "in_progress", "Incoming stock is counted", 9),
                     _card("S-3", "A dashboard of incoming stock", "backlog", "", 14),
                     _card("S-4", "Arrival alerts by e-mail", "backlog", "Alerts", 19)],
           "counts": {"backlog": 2, "in_progress": 1, "review": 0, "done": 1}, "missing": []}
    write_json(project.path("scans", f"{doc['id']}.json"), doc)
    return doc


def _next_scan(project: Any) -> int:
    """The number after the project's newest kept scan (another write before may have kept one, tests/board_fakes.py),
    so the scan that found CHECKOUT is the newest."""
    d = project.path("scans")
    if not d.is_dir():
        return 1
    return max((int(p.stem[5:]) for p in d.glob("SCAN-*.json") if p.stem[5:].isdigit()), default=0) + 1


def write_routes(w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The epic acts' write routes (cockpit/dev_routes.py, FR-S2-AC-4..6), after ``post_epic`` made an epic on the
    built project: Accept it with gaps (nothing under it is measured), Reopen it, and link the project's own epic
    CHECKOUT to it (the scan that found CHECKOUT is kept, as the newest, when the path is asked for, before the
    requests)."""
    built = w["built"]
    b = built.pid

    def eid(got: dict[str, Any]) -> str:
        return got["post_epic"]["epic"]["id"]

    def own_link(got: dict[str, Any]) -> str:
        own_scan(built, _next_scan(built))
        return f"/api/projects/{b}/epics/own/CHECKOUT/link"

    return [
        ("post_epic_accept", "POST", lambda got: f"/api/projects/{b}/epics/{eid(got)}/accept",
         lambda who, got: {"reason": "the lending desk signed it off", "person": who, "persona": "product_owner"}),
        ("post_epic_reopen", "POST", lambda got: f"/api/projects/{b}/epics/{eid(got)}/reopen",
         lambda who, got: {"person": who, "persona": "product_owner"}),
        ("post_epic_own_link", "POST", own_link,
         lambda who, got: {"epic": eid(got), "person": who, "persona": "product_owner"}),
    ]
