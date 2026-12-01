"""Work a project's own findings say was closed lately, as Done cards of the scan (FR-STA1, sweep SW-board-2).

A scan that read an issues log with hundreds of fixed records said "0 done", because a closed finding was simply
not open work. The Board's Done column is where recent work shows, so a finding closed within the scan's window
(``DAYS``) is a Done card with its own status word and when it was closed:

- the record's own closing time (``fixed_at``, ``closed_at``, ``resolved_at``, ``done_at``, ``updated_at``) when it
  keeps one;
- else the time of the commit that wrote its line, read by ``git blame`` at the revision the sources were read at
  (an append-only log writes a new revision of a record when it is fixed).

The newest ``MAX_DONE`` are kept. Read-only git on Rihmasto's mirror or the attached repository.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from kernel import finding_state

MAX_DONE = 60
MAX_BLAMED = 4                  # findings files blamed per scan
_HEAD = re.compile(r"^[0-9a-f]{40} \d+ (\d+)")


def _blamed(repo: Any, rev: str, path: str) -> dict[int, int]:
    """Each line's commit time (seconds) at ``rev``, or {} when git cannot say."""
    from kernel.repo_structure import _git

    raw = _git(repo, "blame", "--line-porcelain", rev, "--", path).decode("utf-8", "replace")
    out: dict[int, int] = {}
    line = 0
    for ln in raw.splitlines():
        m = _HEAD.match(ln)
        if m:
            line = int(m.group(1))
        elif ln.startswith("committer-time ") and line:
            out[line] = int(ln.split()[1])
    return out


def _stamp(secs: int | None) -> str | None:
    return dt.datetime.fromtimestamp(secs, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if secs else None


def _times(project: Any, closed: list[dict[str, Any]], revision: str | None) -> dict[str, dict[int, int]]:
    from kernel import native_sources

    need = sorted({str(f.get("path")) for f in closed if not f.get("closed_at")})[:MAX_BLAMED]
    if not need or not revision:
        return {}
    try:
        repo, _ = native_sources.where(project)
    except (OSError, KeyError, ValueError):
        return {}
    return {p: _blamed(repo, revision, p) for p in need}


def closed_lately(project: Any, last: dict[str, Any], now: dt.datetime, days: int) -> list[dict[str, Any]]:
    """The findings closed within ``days`` of ``now``, newest first, each with ``closed_at``."""
    from kernel.agentobs.feeds import _when

    closed = [f for f in last.get("findings") or []
              if finding_state.word(f) != finding_state.NO_STATUS and not finding_state.is_open(f)]
    blame = _times(project, closed, last.get("revision"))
    out = []
    for f in closed:
        at = f.get("closed_at") or _stamp((blame.get(str(f.get("path"))) or {}).get(int(f.get("line") or 0)))
        t = _when(at)
        if t is not None and (now - t).days < days:
            out.append(f | {"closed_at": at})
    out.sort(key=lambda f: str(f["closed_at"]), reverse=True)
    return out[:MAX_DONE]
