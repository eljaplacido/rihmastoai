"""Did an agent take up a copied or downloaded hand-off? Read from the sessions and hook records Rihmasto already
has (FR-STA1, the owner's FB-0024).

A copied brief has no delivery of its own: it reaches an agent when a person pastes it into a session. The Board
and the Swarm said "copied" until the agent posted in the channel, which an agent that does not use Rihmasto's
tools never does. The sessions say more, by rule:

- **took it (certain)**: a session of the agent it was handed to, in the project's folders (the Swarm's sessions,
  kernel/agent_sessions.py), holds a person's prompt after the copy with the brief's own heading
  (``# Hand-off: <title> (`<project id>`)``, kernel/agent_bridge.py), so the brief was pasted there; when;
- **started after it (inferred)**: no prompt holds it, but a session of that agent started in the project's folders
  within ``INFER_S`` after the copy, or a session start a hook recorded (kernel/devsessions.py): shown as inferred;
- **working**: that session is active now, with what it does (its last tool call).

Reading only: the head and the tail of each session that was active after the copy (``HEAD_BYTES``, ``TAIL_BYTES``),
cached by the file's size and time.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from kernel.agentobs.feeds import _when

INFER_S = 2 * 3600
HEAD_BYTES = 64 * 1024
TAIL_BYTES = 512 * 1024
_found: dict[tuple[str, int, int, str], list[str]] = {}


def _lines(path: Path) -> list[str]:
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            head = fh.read(HEAD_BYTES)
            fh.seek(max(HEAD_BYTES, size - TAIL_BYTES))
            tail = fh.read(TAIL_BYTES) if size > HEAD_BYTES else b""
    except OSError:
        return []
    return (head + b"\n" + tail).decode("utf-8", "replace").splitlines()


def _prompt_times(path: Path, marker: str) -> list[str]:
    """When a person's prompt in the session held the brief's heading (the session file's own timestamps)."""
    try:
        st = path.stat()
    except OSError:
        return []
    key = (str(path), st.st_size, st.st_mtime_ns, marker)
    if key not in _found:
        out = []
        for raw in _lines(path):
            if "# Hand-off: " not in raw or marker not in raw or '"user"' not in raw:
                continue
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("type") == "user" and row.get("timestamp"):
                out.append(str(row["timestamp"]))
        if len(_found) > 256:
            _found.clear()
        _found[key] = out
    return _found[key]


def _theirs(row: dict[str, Any], to: str) -> bool:
    return to in ("generic", "", None) or row.get("harness") == to


def _after(stamp: Any, start: dt.datetime) -> dt.datetime | None:
    t = _when(stamp)
    return t if t is not None and t >= start else None


def _certain(rows: list[dict[str, Any]], marker: str, start: dt.datetime) -> dict[str, Any] | None:
    for row in rows:
        if not row.get("transcript") or not _after(row.get("last_active_at"), start):
            continue
        hit = next((t for t in _prompt_times(Path(row["transcript"]), marker) if _after(t, start)), None)
        if hit:
            return {"session": row, "at": hit, "inferred": False,
                    "said": f"{row.get('harness_label')} session {str(row.get('id'))[:8]} took the brief: a prompt "
                            "there holds its heading"}
    return None


def _started(rows: list[dict[str, Any]], recorded: list[dict[str, Any]], start: dt.datetime) -> dict[str, Any] | None:
    soon = [(t, r) for r in rows
            if (t := _after(r.get("started_at"), start)) and (t - start).total_seconds() <= INFER_S]
    soon += [(t, r) for r in recorded if (t := _after(r.get("at"), start)) and (t - start).total_seconds() <= INFER_S]
    if not soon:
        return None
    t, row = min(soon, key=lambda x: x[0])
    mins = int((t - start).total_seconds() // 60)
    who = row.get("harness_label") or row.get("harness") or "an agent"
    return {"session": row, "at": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "inferred": True,
            "said": f"a {who} session started {mins} min after the copy in the project's folders (inferred: no "
                    "prompt there holds the brief's heading)"}


def taken(project: Any, to: str, at: Any) -> dict[str, Any] | None:
    """The session that took a hand-off given to ``to`` at ``at``: certain, inferred, or None; with ``active`` and
    what it does now."""
    from kernel import agent_sessions, devsessions

    start = _when(at)
    if start is None:
        return None
    try:
        rows = [r for r in agent_sessions.sessions(project)["sessions"] if _theirs(r, to)]
    except (OSError, ValueError, KeyError):
        rows = []
    recorded = [r for r in devsessions.sessions(project) if r.get("event") == "start" and _theirs(r, to)]
    got = _certain(rows, f"(`{project.pid}`)", start) or _started(rows, recorded, start)
    return _with_session(got) if got else None


def _with_session(got: dict[str, Any]) -> dict[str, Any]:
    s = got.pop("session")
    nd = s.get("now_doing") if isinstance(s.get("now_doing"), dict) else {}
    doing = " ".join(str(x) for x in (nd.get("tool"), nd.get("target")) if x) or None
    return got | {"id": str(s.get("id") or s.get("session") or "")[:8], "harness": s.get("harness"),
                  "active": bool(s.get("active")), "doing": doing, "last_active_at": s.get("last_active_at")}


__all__ = ["taken"]
