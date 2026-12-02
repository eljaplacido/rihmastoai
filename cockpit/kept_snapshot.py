"""The kept read models written down while the cockpit runs, and read back when it starts again (FR-PRF1).

Measuring every area of every project of a real home takes a minute when the cockpit starts. The cockpit writes
what it keeps to ``_cockpit/kept.json`` in the home, its own state beside its sessions: the scorecard's cells, the
suggested fixes, the sync alerts, each project's context audit with its packs' sizes (never their text) and the
large stores' counts of files, each with the mark of what it was read from and the time it was measured. When it
starts again it reads them back: an answer whose project's mark is still the same is served at once, saying the
time it was measured, and is measured again in the background (cockpit/warm.py). A project that changed while the cockpit was stopped (a check's run, a
new day) is served the same way, under its mark of now (SW-perf-1: on a real home most projects change between two
starts, and every page measured them while it waited); a write after the start measures it when it is asked for.
Only the cockpit process reads and writes the file; a read of any page writes nothing.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from kernel.store import read_json, write_json

SCHEMA = "rihmasto.kept/1"


def path(factory: Any) -> Path:
    return Path(factory.home) / "_cockpit" / "kept.json"


def _cells(home: str) -> list[dict[str, Any]]:
    from kernel.scorecard_kept import CELLS

    out = []
    for (at_home, provider, pid), got in CELLS.rows():  # type: ignore[misc]
        if at_home == home:
            columns, cells = got.value
            out.append({"area": provider.area, "project": pid, "mark": got.mark, "measured_at": got.measured_at,
                        "columns": [asdict(c) for c in columns], "cells": {k: asdict(c) for k, c in cells.items()}})
    return out


def _fixes(home: str) -> list[dict[str, Any]]:
    from kernel import fixes_hub

    return [{"project": pid, "mark": got.mark, "measured_at": got.measured_at,
             "fixes": [asdict(f) for f in got.value[0]], "problems": list(got.value[1])}
            for (at_home, pid, _), got in fixes_hub._KEPT.rows() if at_home == home]  # type: ignore[misc]


def _alerts(home: str) -> list[dict[str, Any]]:
    from kernel import agent_drift

    return [{"project": pid, "mark": got.mark, "measured_at": got.measured_at, "alerts": got.value}
            for (at_home, pid), got in agent_drift._ALERTS.rows() if at_home == home]  # type: ignore[misc]


PACK_KEYS = ("id", "label", "role", "tokens", "over_budget")


def _slim(pack: dict[str, Any]) -> dict[str, Any]:
    """What Context health reads of a pack: its sizes, budget and cache-friendly prefix, never its text."""
    return {k: pack.get(k) for k in PACK_KEYS} | {
        "with_system": {"tokens": pack["with_system"]["tokens"]}, "budget": {"tokens": pack["budget"]["tokens"]},
        "prefix": {"ratio": pack["prefix"]["ratio"]}, "shared": {"ratio": pack["shared"]["ratio"]}}


def _audits(home: str) -> list[dict[str, Any]]:
    from kernel.context_audit import AUDITS

    return [{"project": pid, "mark": got.mark, "measured_at": got.measured_at,
             "audit": {k: v for k, v in got.value.items() if k != "_packs"} | {
                 "_packs": [_slim(p) for p in got.value["_packs"]]}}
            for (at_home, pid, persona, commands), got in AUDITS.rows()  # type: ignore[misc]
            if at_home == home and persona is None and not commands]


PARTS = ("scorecard", "fixes", "alerts", "audits")


def save(factory: Any) -> int:
    """Write what is kept for this home; how many answers were written."""
    home = str(factory.home)
    from kernel.data_stores import kept_sizes

    doc = {"schema": SCHEMA, "scorecard": _cells(home), "fixes": _fixes(home), "alerts": _alerts(home),
           "audits": _audits(home), "sizes": kept_sizes(home)}     # the large stores' counts, never their files
    path(factory).parent.mkdir(parents=True, exist_ok=True)
    write_json(path(factory), doc)
    return sum(len(doc[k]) for k in PARTS)


class Marks:
    """Each project's mark of now, as the kept answers take it (kernel/kept_answers.py): with the home's settings
    and which automations are set (the scorecard's cells, the fixes), or with the home's settings alone (the sync
    alerts, the context audits). A project that is gone has none."""

    def __init__(self, factory: Any) -> None:
        from kernel.kept_answers import home_mark, project_mark

        auto, plain = home_mark(factory, automations=True), home_mark(factory)
        self.auto: dict[str, Any] = {}
        self.plain: dict[str, Any] = {}
        self.order: list[str] = []
        for p in factory.projects():
            self.order.append(p.pid)
            self.auto[p.pid], self.plain[p.pid] = project_mark(p, auto), project_mark(p, plain)

    def fixes(self, pid: str | None) -> Any:
        if pid is None:
            return tuple((p, self.auto[p]) for p in self.order)
        return ((pid, self.auto[pid]),) if pid in self.auto else None


def _load_cells(home: str, rows: list[dict[str, Any]], marks: Marks) -> int:
    from kernel import scorecard
    from kernel.scorecard_kept import CELLS

    known = {p.area: p for p in scorecard.providers()}
    n = 0
    for r in rows:
        provider = known.get(r["area"])
        if provider is None or r["project"] not in marks.auto:
            continue
        columns = [scorecard.Column(**{**c, "personas": tuple(c.get("personas") or ())}) for c in r["columns"]]
        cells = {k: scorecard.Cell(**c) for k, c in r["cells"].items()}
        CELLS.restore((home, provider, r["project"]), marks.auto[r["project"]], (columns, cells), r["measured_at"])
        n += 1
    return n


def _load_fixes(home: str, rows: list[dict[str, Any]], marks: Marks) -> int:
    from kernel import fixes_hub
    from kernel.fixes import _PROVIDERS, Fix

    fixes_hub.areas()
    providers = tuple(sorted(_PROVIDERS.items()))
    n = 0
    for r in rows:
        mark = marks.fixes(r["project"])
        if mark is not None:
            fixes_hub._KEPT.restore((home, r["project"], providers), mark,
                                    ([Fix(**f) for f in r["fixes"]], list(r["problems"])), r["measured_at"])
            n += 1
    return n


def _load_alerts(home: str, rows: list[dict[str, Any]], marks: Marks) -> int:
    from kernel import agent_drift

    rows = [r for r in rows if r["project"] in marks.plain]
    for r in rows:
        agent_drift._ALERTS.restore((home, r["project"]), marks.plain[r["project"]], list(r["alerts"]),
                                    r["measured_at"])
    return len(rows)


def _load_audits(home: str, rows: list[dict[str, Any]], marks: Marks) -> int:
    from kernel.context_audit import AUDITS

    rows = [r for r in rows if r["project"] in marks.plain]
    for r in rows:
        AUDITS.restore((home, r["project"], None, False), marks.plain[r["project"]], dict(r["audit"]),
                       r["measured_at"])
    return len(rows)


def _load_sizes(rows: list[dict[str, Any]]) -> int:
    from kernel.data_stores import restore_sizes

    return restore_sizes(rows)


def load(factory: Any) -> int:
    """Read back what was written for this home, each answer under its project's mark of now; how many answers
    were kept again (none from an unreadable or older file: everything is then measured as when the home is new)."""
    try:
        doc = read_json(path(factory), None)
    except (OSError, ValueError):
        return 0
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return 0
    home = str(factory.home)
    try:
        marks = Marks(factory)
        return (_load_cells(home, doc.get("scorecard") or [], marks) + _load_fixes(home, doc.get("fixes") or [], marks)
                + _load_alerts(home, doc.get("alerts") or [], marks)
                + _load_audits(home, doc.get("audits") or [], marks) + _load_sizes(doc.get("sizes") or []))
    except (KeyError, TypeError, ValueError):   # a file from another version: measured anew, nothing lost
        return 0


__all__ = ["load", "path", "save"]
