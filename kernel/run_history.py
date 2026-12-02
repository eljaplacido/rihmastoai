"""What the project's newest finished run said about the changes it tried to carry out (sweep SW-board-6).

A run before the ledger recorded ``change_not_applied`` kept that outcome only in its own result: the job's log beside
the home's ``jobs/jobs.json`` (kernel/job_registry.py), whose ``history`` lists ``change_applied`` and
``change_not_applied`` per card. kernel/change_outcome.py reads it when the ledger says nothing of a card, so an
accepted change that changed nothing is said as not applied from the run that already found it, not only after the
next run. Read only; the log is read once per file version.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from kernel.store import read_json

MAX_BYTES = 4 * 1024 * 1024
_cache: dict[tuple[str, int, int], dict[str, dict[str, Any]]] = {}


def _newest_run(project: Any) -> tuple[Path, str] | None:
    """The newest ended run job of the project: its log (beside jobs.json, wherever the home now is) and its start."""
    jobs = project.factory.home / "jobs"
    rows = [r for r in read_json(jobs / "jobs.json", []) or [] if isinstance(r, dict) and r.get("kind") == "run"
            and r.get("project") == project.pid and isinstance(r.get("ended"), dict) and r.get("log")]
    if not rows:
        return None
    row = max(rows, key=lambda r: str(r.get("started") or ""))
    return jobs / Path(str(row["log"]).replace("\\", "/")).name, str(row.get("started") or "")


def _outcomes(log: Path) -> dict[str, dict[str, Any]]:
    """Per card, the last outcome the run's history gives."""
    try:
        st = log.stat()
    except OSError:
        return {}
    key = (str(log), st.st_size, st.st_mtime_ns)
    if key not in _cache:
        try:
            doc = json.loads(log.read_bytes()[:MAX_BYTES].decode("utf-8", "replace"))
        except (OSError, ValueError):
            doc = {}
        out: dict[str, dict[str, Any]] = {}
        for step in (doc.get("history") if isinstance(doc, dict) else None) or []:
            for kind in ("change_applied", "change_not_applied"):
                got = step.get(kind) if isinstance(step, dict) else None
                if isinstance(got, dict) and got.get("card"):
                    out[str(got["card"])] = {"kind": kind, "why": str(got.get("why") or "")}
        if len(_cache) > 32:
            _cache.clear()
        _cache[key] = out
    return _cache[key]


def card_outcome(project: Any, card_id: str) -> dict[str, Any] | None:
    """What the newest finished run said of ``card_id``: kind (change_applied or change_not_applied), why, when."""
    newest = _newest_run(project)
    if newest is None:
        return None
    got = _outcomes(newest[0]).get(card_id)
    return got | {"at": newest[1]} if got else None


__all__ = ["card_outcome"]
