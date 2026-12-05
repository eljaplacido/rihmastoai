"""The organic board (FR-STA1, FB-0020, FB-0023): a project's work as it organically happens, in four columns.

The owner's reference board reads what really goes on in a project, not Rihmasto's protocol checks: the project's
own items and epics with their owners and its own status words, the to-do lists of the agents' sessions, their
memory's next steps, the sources Rihmasto reads for it. kernel/project_scan.py collects them into cards; this module
serves them as the Board shows them:

- four **columns**, Backlog, In progress, Review and Done, each card in the column its own status word puts it in
  (kernel/work_structures.py ``column``), with that word kept on the card;
- **groups** that let a long board scale: by part (the folder it came from), owner, epic or source, each group with
  its count per column, so a person collapses what they do not need and opens "+N more" only where they look;
- every card's **source** (the file and line, the session, the memory note) and **freshness** (high under a day,
  medium under a week, low beyond), and the branches that carry its code;
- the **hand-offs** and where each stands (kernel/handoff_state.py);
- Rihmasto's own checks and tasks stay a separate lane (the development board, kernel/devboard.py), never mixed in;
- more of the work as it happens (FR-OBD1): the active coding-agent sessions with no to-do list, read live
  (kernel/board_live.py), the commits, hosted issues and pull requests, and Rihma's proposals marked as such
  (kernel/board_more_cards.py), a person's one-click moves (kernel/board_moves.py) and the scan's proposals accepted
  or dismissed (kernel/scan_proposals.py); the scaling numbers the page uses are served as ``LIMITS``.

When the project was never scanned the board says so and offers Scan this project, or, with no folder of it on this
computer to read (``no_folder``), says to add its folder first. Reading writes nothing.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import (
    board_epics,
    board_live,
    board_moves,
    board_prs,
    handoff_state,
    project_scan,
    scan_proposals,
    work_talk,
)
from kernel.work_structures import COLUMNS

GROUPS = ("part", "owner", "epic", "priority", "source", "discipline", "none")   # discipline: FR-STA2
COLUMN_WORDS = {"backlog": "Backlog", "in_progress": "In progress", "review": "Review", "done": "Done"}
NONE_WORDS = {"part": "main", "owner": "no owner said", "epic": "no epic", "priority": "no priority said",
              "source": "", "discipline": "not said", "none": "all"}
# The Board's scaling numbers, one place for the page (FR-OBD1-AC-4): a cell's cards, "+N more", compact cards past,
# Done folded past, and the most cards a board serves.
LIMITS = {"cell": 6, "more": 20, "compact_over": 30, "fold_done_over": 10, "max_cards": project_scan.MAX_CARDS}


def _key(card: dict[str, Any], by: str) -> str:
    if by == "source":
        return str(card["source"].get("said") or card["source"].get("kind"))
    if by in ("part", "owner", "epic", "priority", "discipline"):
        return str(card.get(by) or "") or NONE_WORDS[by]
    return NONE_WORDS["none"]


def groups(cards: list[dict[str, Any]], by: str) -> list[dict[str, Any]]:
    """The cards' groups, largest open work first, each with its count per column."""
    out: dict[str, dict[str, Any]] = {}
    for c in cards:
        k = _key(c, by)
        g = out.setdefault(k, {"key": k, "counts": {col: 0 for col in COLUMNS}, "total": 0})
        g["counts"][c["column"]] += 1
        g["total"] += 1
    return sorted(out.values(), key=lambda g: (-(g["total"] - g["counts"]["done"]), g["key"].lower()))


def default_group(cards: list[dict[str, Any]]) -> str:
    """Part when the work comes from more than one folder, else epic when items say theirs, else source."""
    if len({c.get("part") for c in cards}) > 1:
        return "part"
    if sum(1 for c in cards if c.get("epic")) >= max(3, len(cards) // 4):
        return "epic"
    return "source" if len({c["source"]["kind"] for c in cards}) > 1 else "none"


NEVER = {"what": "This project was not scanned yet, so its own work is not on the Board.",
         "how": "Scan this project: Rihma reads its folders, parts and agents' sessions where they are (nothing is "
                "written there) and puts the work here."}
# Never scanned, and no folder of it on this computer to read: the next step is its folder, not a scan (SW-board-3)
NO_FOLDER = {"what": "This project has no folder on this computer to read, so its own work is not on the Board.",
             "how": f"{project_scan.NO_FOLDER}, then scan it", "next": "folder"}


def _handoffs(project: Any) -> list[dict[str, Any]]:
    try:
        return handoff_state.states(project)
    except (OSError, ValueError):
        return []


def board(project: Any, by: str | None = None, old: bool = False) -> dict[str, Any]:
    """The organic board of ``project``: its cards by column, grouped, with the scan behind it and the hand-offs.
    Cards that may be an old plan (kernel/plan_age.py: an earlier run, far older than recent work, or already
    built) are counted with why and left out unless ``old``."""
    doc = project_scan.latest(project)
    base = {"project": project.pid, "columns": [{"id": c, "label": COLUMN_WORDS[c]} for c in COLUMNS],
            "groups_by": list(GROUPS), "handoffs": _handoffs(project), "limits": dict(LIMITS)}
    if doc is None:
        from kernel import discipline_board, external_board

        none = not project_scan.readable(project)
        ext = discipline_board.tag(project, external_board.cards(project, project.factory.clock.now()))
        chosen = by if by in GROUPS else (default_group(ext) if ext else "none")
        counts = {c: 0 for c in COLUMNS} if ext else {}
        for c in ext:
            counts[c["column"]] += 1
        return base | {"scanned": False, "cards": ext, "groups": groups(ext, chosen) if ext else [],
                       "by": chosen, "counts": counts, "scan": project_scan.summary(project, None),
                       "empty": NO_FOLDER if none else NEVER, "no_folder": none,
                       "talk": work_talk.on_board(None), "epic_list": [], "prs": None}
    return base | _scanned(project, doc, by, old)


def _values(cards: list[dict[str, Any]], key: str) -> list[str]:
    return sorted({c[key] for c in cards if c.get(key)})[:50]


SCAN_KEYS = ("id", "at", "by", "confidence", "said", "counts", "by_source", "missing", "took_s")


def _empty(scan: dict[str, Any], old: int = 0) -> dict[str, str]:
    how = [m["how"] for m in scan.get("missing") or [] if m["key"] == "work"]
    if scan.get("confidence") == "nothing":     # it read no folder: scanning again reads nothing (sweep SW-board-3)
        return {"what": "The scan read no folder: none of this project's folders is on this computer.",
                "how": f"{project_scan.NO_FOLDER}, then scan it", "next": "folder"}
    if old:
        return {"what": f"No current work on the Board: the scan found only old plans ({old} cards), left out.",
                "how": "Show them if any is still open work, or keep the current work in a task list beside the "
                       "code and scan again"}
    return {"what": "The scan found no open work in the project's folders or its agents' sessions.",
            "how": "; ".join(how) or "keep the work in a task list beside the code and scan again"}


def _found(doc: dict[str, Any], every: list[dict[str, Any]]) -> dict[str, Any]:
    """How many cards the scan found before the cut (``cards_found``) and whether the Board shows fewer. A scan kept
    before the count was said holds only what was kept: cut at the cap, the total is "at least" that many."""
    cap = project_scan.MAX_CARDS
    found = doc.get("cards_found")
    if isinstance(found, int) and found >= len(every):
        return {"total_found": found, "total_at_least": False, "capped": found > cap}
    return {"total_found": len(every), "total_at_least": len(every) == cap, "capped": len(every) >= cap}


def _own_cards(project: Any, doc: dict[str, Any], old: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The scanned cards the Board shows (capped, the scan's proposals decided, moves applied) and the live ones."""
    every = doc.get("cards") or []
    capped = every[:project_scan.MAX_CARDS]
    shown, proposed = scan_proposals.on_board(project, capped if old else [c for c in capped if not c.get("old")])
    shown = board_moves.apply(project, shown)
    live = board_live.cards(project, every, dt.datetime.now(dt.UTC))   # wall-clock: "active" is wall-clock too
    return live + shown, {"proposed": proposed, "live": len(live), **_found(doc, every)}


def _scanned(project: Any, doc: dict[str, Any], by: str | None, old: bool) -> dict[str, Any]:
    """The scanned board: its cards, the groups chosen (or the default), its counts and the scan behind it."""
    from kernel import board_more_cards, discipline_board, external_board

    every = doc.get("cards") or []
    own, said = _own_cards(project, doc, old)
    more = board_more_cards.cards(project, doc, own, project.factory.clock.now())
    st = doc.get("structure") or {}       # epics joined and priority first; PRs by code; questions (STA1-AC-16..21)
    raw = more["cards"] + more["extra"] + external_board.cards(project, project.factory.clock.now())   # XBD1
    cards = board_prs.attach(board_epics.enrich(raw, st.get("epics") or []), st.get("prs") or [])
    cards = discipline_board.tag(project, cards)   # each card's discipline, when the variant says so (FR-STA2)
    chosen = by if by in GROUPS else default_group(cards)
    scan = project_scan.summary(project, doc)
    out: dict[str, Any] = {"scanned": True, "no_folder": scan.get("confidence") == "nothing", "cards": cards,
                           "by": chosen, "groups": groups(cards, chosen), "old_shown": old,
                           "old": sum(1 for c in every if c.get("old")), "old_why": _old_why(every),
                           "counts": {c: 0 for c in COLUMNS}, "unread": more["unread"], **said,
                           "owners": _values(cards, "owner"), "epics": _values(cards, "epic"),
                           "parts": _values(cards, "part"),
                           "scan": {k: scan.get(k) for k in SCAN_KEYS}, "talk": work_talk.on_board(st),
                           "epic_list": board_epics.listed(st.get("epics") or []),
                           "prs": board_prs.linked(cards, st.get("prs") or [])}
    for c in cards:
        out["counts"][c["column"]] += 1
    return out | ({} if own else {"empty": _empty(scan, out["old"])})   # the project's own work: none is said


def _old_why(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each work list that may be an old plan, with why and how many cards it holds (FB-0020)."""
    out: dict[str, dict[str, Any]] = {}
    for c in cards:
        if c.get("old"):
            path = str((c.get("source") or {}).get("path") or "")
            row = out.setdefault(path, {"path": path, "why": c.get("old_why") or "may be an old plan", "cards": 0})
            row["cards"] += 1
    return sorted(out.values(), key=lambda r: -r["cards"])[:8]


def find(project: Any, card_id: str) -> dict[str, Any] | None:
    """One card of the latest scan, or one read live from an active session, for the drill drawer."""
    doc = project_scan.latest(project) or {}
    hit = next((c for c in doc.get("cards") or [] if c.get("id") == card_id), None)
    return hit if hit is not None else board_live.find(project, card_id)


__all__ = ["COLUMN_WORDS", "GROUPS", "LIMITS", "board", "default_group", "find", "groups"]
