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
- Rihmasto's own checks and tasks stay a separate lane (the development board, kernel/devboard.py), never mixed in.

When the project was never scanned the board says so and offers Scan this project. Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import handoff_state, project_scan
from kernel.work_structures import COLUMNS

GROUPS = ("part", "owner", "epic", "source", "none")
COLUMN_WORDS = {"backlog": "Backlog", "in_progress": "In progress", "review": "Review", "done": "Done"}
NONE_WORDS = {"part": "main", "owner": "no owner said", "epic": "no epic", "source": "", "none": "all"}


def _key(card: dict[str, Any], by: str) -> str:
    if by == "part":
        return str(card.get("part") or "main")
    if by == "owner":
        return str(card.get("owner") or "") or NONE_WORDS["owner"]
    if by == "epic":
        return str(card.get("epic") or "") or NONE_WORDS["epic"]
    if by == "source":
        return str(card["source"].get("said") or card["source"].get("kind"))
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
            "groups_by": list(GROUPS), "handoffs": _handoffs(project)}
    if doc is None:
        return base | {"scanned": False, "cards": [], "groups": [], "by": by or "none", "counts": {},
                       "scan": project_scan.summary(project, None), "empty": NEVER}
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


def _scanned(project: Any, doc: dict[str, Any], by: str | None, old: bool) -> dict[str, Any]:
    """The scanned board: its cards, the groups chosen (or the default), its counts and the scan behind it."""
    every = doc.get("cards") or []
    cards = every if old else [c for c in every if not c.get("old")]
    chosen = by if by in GROUPS else default_group(cards)
    scan = project_scan.summary(project, doc)
    out: dict[str, Any] = {"scanned": True, "cards": cards, "by": chosen, "groups": groups(cards, chosen),
                           "old_shown": old, "old": sum(1 for c in every if c.get("old")),
                           "old_why": _old_why(every), "counts": {c: 0 for c in COLUMNS},
                           "owners": _values(cards, "owner"), "epics": _values(cards, "epic"),
                           "scan": {k: scan.get(k) for k in SCAN_KEYS}}
    for c in cards:
        out["counts"][c["column"]] += 1
    return out | ({} if cards else {"empty": _empty(scan, out["old"])})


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
    """One card of the latest scan, for the drill drawer."""
    doc = project_scan.latest(project) or {}
    return next((c for c in doc.get("cards") or [] if c.get("id") == card_id), None)


__all__ = ["COLUMN_WORDS", "GROUPS", "board", "default_group", "find", "groups"]
