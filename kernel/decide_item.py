"""One waiting decision in depth, for the drill drawer (FR-DEC1): its row of the queue (kernel/decide_queue.py), its
record, the file it is kept in, every ledger record that names it, and its cause in words.

A card or an assumption is read as the record trail reads it (kernel/record_trail.py); an agent action from its queue
(``action_approvals.json``); an ask from People in the loop (``hitl.json``); a repository proposal of an adopted
project as its alignment's triage action, with the ids it would decide and the alignment's own ledger steps. Reading
writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import action_gate
from kernel.decide_queue import CAUSES, TARGET_HOURS, mine, project_items


def _scan_trail(project: Any, ref: str, kinds: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Ledger records that name ``ref`` anywhere in their payload (or are of ``kinds``), oldest first."""
    import json

    from kernel import record_trail

    steps = [s for s in record_trail.recent(project, limit=400)
             if (kinds and s["kind"] in kinds) or ref in json.dumps(s.get("payload") or {}, ensure_ascii=False)]
    return list(reversed(steps))[-record_trail.MAX_TRAIL:]


def _record_of(project: Any, row: dict[str, Any]) -> tuple[Any, str, list[dict[str, Any]]]:
    """(the record, the file it is kept in, its ledger trail) of one queue row."""
    from kernel import hitl, record_trail

    ref, source = row["ref"], row["source"]
    if source in ("card", "assumption"):
        rec = record_trail.record(project, ref)
        return rec["record"], rec["file"], rec["trail"]
    if source == "action":
        return action_gate.get(project, ref), action_gate.FILE, record_trail.trail(project, ref)
    if source == "ask":
        return hitl.get(project, ref), hitl.FILE, _scan_trail(project, ref)
    kinds = ("alignment_scanned", "alignment_accepted", "alignment_rejected", "alignment_deferred",
             "alignment_restored")
    rec = {k: row.get(k) for k in ("ref", "title", "count", "proposal", "stays")}
    rec["items"] = (row.get("items") or [])[:60]
    return rec, "alignment/scan.json", _scan_trail(project, ref, kinds)


def item(factory: Any, project: Any, ref: str, *, persona: str | None = None,
         holding: tuple[str, ...] | None = None) -> dict[str, Any]:
    """One item of the project's queue in depth: its row, its record, the file it is kept in and every ledger record
    that names it. KeyError when nothing in the queue has that id."""
    rows, _ = project_items(factory, project)
    row = next((r for r in rows if r["ref"] == ref), None)
    if row is None:
        raise KeyError(f"nothing waits on a decision as {ref} in {project.meta.get('title') or project.pid}: it may be "
                       "decided already")
    row = mine(row, holding if holding is not None else ((persona,) if persona else None), persona)
    record, file, trail = _record_of(project, row)
    return {"item": row, "record": record, "file": file, "trail": trail,
            "cause": {"key": row["cause"], "label": CAUSES[row["cause"]][0], "why": CAUSES[row["cause"]][1]},
            "target_hours": TARGET_HOURS}


__all__ = ["item"]
