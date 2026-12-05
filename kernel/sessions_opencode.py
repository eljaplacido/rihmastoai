"""OpenCode's sessions as Swarm lanes (FR-SWM2-AC-12): read from OpenCode's own store, read only.

OpenCode keeps its data under ``$XDG_DATA_HOME/opencode`` (``~/.local/share/opencode``; on Windows also
``%LOCALAPPDATA%/opencode``). Its JSON store:

- ``storage/session/<projectID>/<ses_*>.json``: ``id``, ``title``, ``directory``, ``time.created`` / ``time.updated``
  (milliseconds);
- ``storage/message/<sessionID>/<msg_*>.json``: ``role``, ``time``, ``modelID``, ``tokens`` (the last assistant
  turn's input and cache reads are its context), and a user message's text in its parts;
- ``storage/part/<messageID>/<prt_*>.json``: ``type: "tool"`` parts (``tool``, ``state.input.filePath``) say what it
  does and which files it touched.

A session belongs to the project when its ``directory`` is one of the project's folders or inside one (as Codex's
are matched). When only a SQLite store (``opencode.db``) is there, it is opened read-only and its ``session`` table
read when its columns are known; otherwise a line says OpenCode keeps its sessions in a format this Rihmasto does not
read yet, never a guess. Titles and prompts keep 140 redacted characters, as kernel/local_agents.py does.
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from kernel import local_agents as la
from kernel.graph_records import object_of as _dict

SESSIONS = 20
MESSAGES = 40
HARNESS, LABEL = "opencode", "OpenCode"


def roots(home: Path) -> list[Path]:
    """OpenCode's data folders that are there."""
    out = []
    if os.environ.get("XDG_DATA_HOME"):
        out.append(Path(os.environ["XDG_DATA_HOME"]) / "opencode")
    out.append(Path(home) / ".local" / "share" / "opencode")
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        out.append(Path(os.environ["LOCALAPPDATA"]) / "opencode")
    seen, kept = set(), []
    for r in out:
        if r.is_dir() and str(r) not in seen:
            seen.add(str(r))
            kept.append(r)
    return kept


def _json(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def _ms(value: Any) -> float | None:
    return float(value) / 1000.0 if isinstance(value, (int, float)) and value > 0 else None


def _match(directory: str, folders: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not directory or not Path(directory).is_absolute():
        return None
    want = la._norm(directory)
    for f in folders:
        base = la._norm(f["path"])
        if want == base or want.startswith(base.rstrip("/") + "/"):
            return f | {"match": "same" if want == base else "inside"}
    return None


def _parts(store: Path, mid: str) -> list[dict[str, Any]]:
    folder = store / "part" / mid
    try:
        return [_json(p) for p in sorted(folder.glob("*.json"))] if folder.is_dir() else []
    except OSError:
        return []


def _messages(store: Path, sid: str) -> dict[str, Any]:
    """What the session's messages say: the last prompt, the tools, the files, the last tool and the context."""
    folder = store / "message" / sid
    try:
        files = sorted(folder.glob("*.json"))[-MESSAGES:] if folder.is_dir() else []
    except OSError:
        files = []
    out: dict[str, Any] = {"tools": {}, "files_touched": [], "now_doing": None, "context": None, "last_prompt": None}
    for f in files:
        m = _json(f)
        for part in _parts(store, str(m.get("id") or f.stem)):
            _part(out, m, part)
        tok = _dict(m.get("tokens"))
        if m.get("role") == "assistant" and tok.get("input") is not None:
            cache = _dict(tok.get("cache"))
            used = int(tok.get("input") or 0) + int(cache.get("read") or 0)
            out["context"] = {"tokens": used, "model": m.get("modelID"), "window": None, "pct": None}
    return out


def _part(out: dict[str, Any], m: dict[str, Any], part: dict[str, Any]) -> None:
    if part.get("type") == "text" and m.get("role") == "user" and part.get("text"):
        out["last_prompt"] = la._clean_text(part["text"], 140)
    if part.get("type") != "tool":
        return
    tool = str(part.get("tool") or "tool")
    out["tools"][tool] = out["tools"].get(tool, 0) + 1
    inp = ((part.get("state") or {}).get("input") or {}) if isinstance(part.get("state"), dict) else {}
    target = inp.get("filePath") or inp.get("path") or inp.get("command") or ""
    if inp.get("filePath") and inp["filePath"] not in out["files_touched"]:
        out["files_touched"] = (out["files_touched"] + [str(inp["filePath"])])[-20:]
    out["now_doing"] = {"tool": tool, "target": la._clean_text(str(target), 80) or ""}


def _row(store: Path, doc: dict[str, Any], f: dict[str, Any], ts: float) -> dict[str, Any]:
    from kernel.agent_sessions import lane_id

    sid = str(doc.get("id") or "")
    t = _dict(doc.get("time"))
    last = _ms(t.get("updated")) or _ms(t.get("created"))
    said = _messages(store, sid) if store.is_dir() else {}
    return {"id": sid, "lane": lane_id(HARNESS, sid), "harness": HARNESS, "harness_label": LABEL, "parsed": True,
            "source": "local", "active": bool(last and ts - last <= la.ACTIVE_S),
            "started_at": la._stamp(_ms(t.get("created"))), "last_active_at": la._stamp(last),
            "title": la._clean_text(doc.get("title"), 140), "branch": None, "folder": f["label"],
            "folder_path": f["path"], "match": f["match"], "matched_by": f"its folder ({f['label']})",
            "todos": [], "tool_pending": False, **{k: said.get(k) for k in ("tools", "files_touched", "now_doing",
                                                                              "context", "last_prompt")}}


def _json_rows(root: Path, folders: list[dict[str, Any]], ts: float) -> list[dict[str, Any]]:
    store = root / "storage"
    base = store / "session"
    try:
        files = sorted(base.glob("*/*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:SESSIONS * 5]
    except OSError:
        return []
    rows = []
    for path in files:
        doc = _json(path)
        f = _match(str(doc.get("directory") or ""), folders) if doc.get("id") else None
        if f is not None:
            rows.append(_row(store, doc, f, ts))
    return rows[:SESSIONS]


def _sqlite_rows(db: Path, folders: list[dict[str, Any]], ts: float) -> list[dict[str, Any]] | None:
    """The session table of a SQLite store, read-only; None when its shape is not one this reader knows."""
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro&immutable=1", uri=True)
    except sqlite3.Error:
        return None
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(session)")}
        if not {"id", "directory", "title"} <= cols:
            return None
        times = [c for c in ("time_created", "time_updated") if c in cols]
        rows = con.execute(f"SELECT id, directory, title{''.join(', ' + c for c in times)} FROM session "
                           f"LIMIT {SESSIONS * 5}").fetchall()
    except sqlite3.Error:
        return None
    finally:
        con.close()
    out = []
    for r in rows:
        t = dict(zip(["created", "updated"][:len(times)], r[3:], strict=True))
        f = _match(str(r[1] or ""), folders)
        if f is not None:
            out.append(_row(db.parent / "storage", {"id": r[0], "title": r[2], "time": t}, f, ts))
    return out[:SESSIONS]


def read(folders: list[dict[str, Any]], home: Path, ts: float) -> tuple[list[dict[str, Any]], list[str]]:
    """OpenCode's sessions in the project's folders on this computer, and what could not be read."""
    here = [f for f in folders if f.get("here")]
    rows: list[dict[str, Any]] = []
    notes: list[str] = []
    for root in roots(home) if here else []:
        if (root / "storage" / "session").is_dir():
            rows += _json_rows(root, here, ts)
            continue
        db = root / "opencode.db"
        if db.is_file():
            got = _sqlite_rows(db, here, ts)
            if got is None:
                notes.append(f"OpenCode keeps its sessions in a format this Rihmasto does not read yet ({db.name})")
            else:
                rows += got
    return rows, notes


__all__ = ["HARNESS", "read", "roots"]
