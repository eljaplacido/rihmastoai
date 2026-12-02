"""Whether a project's own finding is still open: one rule for every view (FR-SRC2, sweep SW-board-1).

Health, the Board, the scan, the live map and Ask once kept three different lists of closing words, so a claims
log's ``supported`` records counted as open findings in one view and as done in another. One rule now:

- a status the Board would put in Done (kernel/work_structures.py ``column``) is closed: fixed, resolved, done,
  wontfix, supported, superseded, approved, passed and the like;
- a record that says no status at all (``NO_STATUS``, e.g. a change log mapped as findings) is not open work: it is
  never counted as open nor made a Backlog card, and the view says how many records of which source said none, so
  the person can map a status field instead.
"""

from __future__ import annotations

from typing import Any

from kernel import work_structures

NO_STATUS = "not said"


def word(f: dict[str, Any]) -> str:
    return str(f.get("status") or NO_STATUS).strip().lower()


def is_open(f: dict[str, Any]) -> bool:
    """A finding still open: it says a status, and not one the Board puts in Done."""
    w = word(f)
    return w != NO_STATUS and work_structures.column(w) != "done"


def open_of(findings: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [f for f in findings or [] if is_open(f)]


def unstated(findings: list[dict[str, Any]] | None) -> dict[str, int]:
    """Per source file, how many records said no status (not counted as open)."""
    out: dict[str, int] = {}
    for f in findings or []:
        if word(f) == NO_STATUS:
            out[str(f.get("path") or "?")] = out.get(str(f.get("path") or "?"), 0) + 1
    return out


def unstated_said(findings: list[dict[str, Any]] | None) -> str | None:
    """A sentence naming the sources whose records say no status, or None."""
    got = unstated(findings)
    if not got:
        return None
    parts = ", ".join(f"{n} in {p}" for p, n in sorted(got.items()))
    return (f"Records with no status are not counted as open: {parts}. Map a status field in Sources if they "
            "are open work.")
