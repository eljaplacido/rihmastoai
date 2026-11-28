"""Read-only persisted job log history (``<home>/jobs/*.log``).

Live jobs live in memory on the cockpit server while a process runs; once the cockpit restarts,
``self.server.jobs`` resets even though every past Adopt, Assess, Advance, Console, and Autopilot
run kept its log under ``<home>/jobs/``. Reading those logs back read-only keeps ``#/jobs`` useful
across restarts and filterable by project.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

_LOG_RE = re.compile(r"^(\d{8}T\d{6}Z)-([a-z0-9_]+)-(.+)-([0-9a-f]{4,8})\.log$", re.IGNORECASE)
MAX_HISTORICAL = 40
TAIL_LINES = 25


def _iso_from_stamp(stamp: str) -> str:
    if len(stamp) == 16 and stamp[8] == "T" and stamp.endswith("Z"):
        return f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}Z"
    return stamp


def _tail(path: Path) -> list[str]:
    try:
        size = path.stat().st_size
        with path.open("rb") as fp:
            if size > 16_384:
                fp.seek(size - 16_384)
            text = fp.read().decode("utf-8", "replace")
        return text.splitlines()[-TAIL_LINES:]
    except OSError:
        return []


def _infer_state(tail: list[str]) -> tuple[str, int | None]:
    joined = "\n".join(tail[-8:]).lower()
    if any(k in joined for k in ("traceback", "error:", "failed", "exited with code 1", "refused")):
        return "failed", 1
    return "done", 0


def _entry(path: Path) -> dict[str, Any]:
    m = _LOG_RE.match(path.name)
    tail = _tail(path)
    state, code = _infer_state(tail)
    try:
        st = path.stat()
        mtime = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(st.st_mtime))
    except OSError:
        mtime = ""
    if m:
        stamp, kind, pid, jid = m.groups()
        started = _iso_from_stamp(stamp)
    else:
        kind, pid, jid, started = "run", "_factory", path.stem[-8:], mtime
    return {
        "id": jid,
        "kind": kind,
        "project": pid,
        "title": f"{kind} {pid}",
        "state": state,
        "code": code,
        "started": started,
        "ended": mtime,
        "args": [],
        "log": str(path.name),
        "log_tail": tail,
        "by": {},
        "historical": True,
    }


def historical(home: Path, live_logs: set[str], pid: str | None = None) -> list[dict[str, Any]]:
    """Return recent persisted job logs not already present in ``live_logs``, newest first."""
    jdir = home / "jobs"
    if not jdir.is_dir():
        return []
    try:
        files = sorted((p for p in jdir.glob("*.log") if p.is_file()),
                       key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for f in files:
        if len(out) >= MAX_HISTORICAL:
            break
        if f.name in live_logs or str(f) in live_logs:
            continue
        row = _entry(f)
        if pid and row["project"] != pid:
            continue
        out.append(row)
    return out


__all__ = ["historical"]
