"""An automation run's output, kept beside its run id (FR-AUM1-AC-14): what the tests printed, so a trace shows it.

``keep(factory, run, text_or_lines)`` writes ``<home>/automations/runs/<run>.log``: the last 8 KB, every line passed
through kernel/redteam/masking.mask first, so no credential is ever kept. The folder is pruned to the last 30 days
and at most 200 files. Nothing is kept for a run without an id, or with no output. ``read(factory, run)`` gives
``{lines, cut, at}`` or None. It never raises for a full disk: a run's outcome never depends on its log.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import re
from pathlib import Path
from typing import Any

LIMIT = 8 * 1024          # bytes kept per run: its last 8 KB
DAYS = 30
FILES = 200
_RUN = re.compile(r"AU-\d{3,6}-\d{1,7}\Z")


def _dir(factory: Any) -> Path:
    return factory.home / "automations" / "runs"


def _text(output: Any) -> str:
    if output is None:
        return ""
    if isinstance(output, (list, tuple)):
        return "\n".join(str(x) for x in output)
    return str(output)


def masked(text: str) -> str:
    from kernel.redteam.masking import mask

    return "\n".join(mask(line) for line in text.splitlines())


def prune(factory: Any) -> int:
    """Logs older than 30 days, then the oldest beyond 200, removed; how many."""
    folder = _dir(factory)
    if not folder.is_dir():
        return 0
    cut = factory.clock.now().timestamp() - DAYS * 86400
    logs = sorted(folder.glob("*.log"), key=lambda p: p.stat().st_mtime)
    gone = [p for p in logs if p.stat().st_mtime < cut]
    rest = [p for p in logs if p not in gone]
    gone += rest[:max(0, len(rest) - FILES)]
    for p in gone:
        with contextlib.suppress(OSError):
            p.unlink()
    return len(gone)


def keep(factory: Any, run: Any, output: Any) -> Path | None:
    """Keep a run's output (masked, its last 8 KB) under its run id; None when there is nothing to keep."""
    text = _text(output).strip()
    if not run or not _RUN.match(str(run)) or not text:
        return None
    data = masked(text).encode("utf-8")
    cut = len(data) > LIMIT
    if cut:
        data = data[-LIMIT:]
        data = data[data.find(b"\n") + 1:] if b"\n" in data else data
    path = _dir(factory) / f"{run}.log"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        head = f"# {run} at {factory.clock.stamp()}{' (cut: the last 8 KB)' if cut else ''}\n".encode()
        path.write_bytes(head + data)
        prune(factory)
    except OSError:
        return None
    return path


def read(factory: Any, run: Any) -> dict[str, Any] | None:
    """A run's kept output: its lines, whether it was cut, and when it was kept; None when none is kept."""
    if not run or not _RUN.match(str(run)):
        return None
    path = _dir(factory) / f"{run}.log"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    head, _, body = text.partition("\n")
    at = dt.datetime.fromtimestamp(path.stat().st_mtime, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"run": str(run), "lines": body.splitlines(), "cut": "(cut:" in head, "at": at}


def of_suite(result: dict[str, Any]) -> list[str]:
    """A suite's output in lines: each run's runner, verdict and tail, then the reason (kernel/adopt.characterise)."""
    lines: list[str] = []
    for r in result.get("runs") or []:
        lines.append(f"$ {r.get('runner') or 'tests'}: {r.get('verdict')}")
        lines += [str(x) for x in r.get("tail") or []]
    if result.get("reason"):
        lines.append(str(result["reason"]))
    return lines


__all__ = ["keep", "masked", "of_suite", "prune", "read"]
