"""Local IDE and terminal coding-agent tracer (read-only, zero-config, metadata-focused).

Reads local session traces for a project's working copy on this machine without requiring per-repo hooks or an
external telemetry hub:

- **Claude Code**: ``~/.claude/projects/<encoded-cwd>/*.jsonl`` (bounded head + tail read so multi-hundred-MB
  sessions scan in milliseconds: title, branch, timestamps, tool counts, touched files, last prompt summary);
- **Cursor**: ``%APPDATA%/Cursor/User/workspaceStorage/*/workspace.json`` (or ``~/.config/Cursor/...`` /
  ``~/Library/Application Support/Cursor/...``) and ``~/.cursor/projects/<slug>/`` (workspace activity, terminals,
  agent transcripts);
- **Codex**: ``~/.codex/sessions/**/*.jsonl`` whose ``cwd`` matches this working copy.

Every reading reports both what Rihmasto **can see** and an explicit ``cannot_see`` list of blind spots (such as a
remote repository with no local checkout, or an IDE whose traces were not found for this folder), so Ask Rihma and
the Trace view stay honest instead of guessing. Read-only; nothing is written to the project or the IDE folders.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

from kernel import wip

CACHE_S = 30
ACTIVE_S = 15 * 60            # last active within 15 minutes: treated as actively running
CODEX_WORK = ("response_item", "event_msg")   # a Codex rollout's rows of the agent's own work and the person's prompts
HEAD_BYTES = 16 * 1024
TAIL_BYTES = 256 * 1024
MAX_SESSIONS = 6
MAX_FILES = 12
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "str_replace_editor", "apply_patch")
_SECRET_LIKE = re.compile(r"(?i)(?:sk-[a-z0-9]{16,}|ghp_[a-z0-9]{20,}|bearer\s+\S{12,}|api[_-]?key\s*[:=]\s*\S+"
                          r"|rihma_[a-z_]*token\s*=\s*\S+|x-rihmasto-token\s*:\s*\S+"   # a relay or push token too
                          r"|(?-i:\b[a-z]{2}_(?=[A-Za-z0-9_-]*[A-Z])[A-Za-z0-9_-]{20,}))")

_cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}


def _stamp(epoch: float | None) -> str | None:
    return wip._iso(epoch)


def _resolve(path: str | Path) -> Path:
    p = Path(path)
    raw = str(path).replace("\\", "/")
    if raw.startswith("//") or not p.is_absolute():
        return p
    try:
        return p.resolve()
    except OSError:
        return p


def _norm(path: str | Path) -> str:
    """Normalised path string for case-insensitive matching on Windows and POSIX slashes everywhere."""
    raw = str(_resolve(path)).replace("\\", "/").rstrip("/")
    return raw.lower() if os.name == "nt" else raw


def _uri_to_path(uri: str) -> str | None:
    """Turn a VS Code / Cursor ``file:///c%3A/dev/app`` workspace URI into a comparable path string."""
    if not isinstance(uri, str) or not uri.startswith("file://"):
        return None
    raw = urllib.parse.unquote(urllib.parse.urlsplit(uri).path)
    if len(raw) >= 3 and raw[0] == "/" and raw[2] == ":":
        raw = raw[1:]
    return _norm(raw)


def _clean_text(value: Any, limit: int = 140) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(_SECRET_LIKE.sub("[redacted]", value).split()).strip()
    return (text[:limit].rstrip() + "..." if len(text) > limit else text) or None


def _rel_file(raw: str, repo: Path) -> str:
    norm_raw, norm_repo = _norm(raw), _norm(repo)
    if norm_raw.startswith(norm_repo + "/"):
        return str(_resolve(raw)).replace("\\", "/")[len(norm_repo) + 1:]
    return raw.replace("\\", "/")


def _encode_claude(repo: Path) -> str:
    """Claude Code's project folder name for a working copy (e.g. ``C:\\dev\\app`` -> ``C--dev-app``)."""
    return re.sub(r"[:/\\]", "-", str(repo).rstrip("\\/"))


def _cursor_appdata(home: Path, appdata: Path | None) -> Path:
    if appdata is not None:
        return appdata
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or (home / "AppData" / "Roaming"))
    if sys.platform == "darwin":
        return home / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME") or (home / ".config"))


def _read_edges(path: Path) -> tuple[list[str], list[str], int]:
    """Bounded head and tail lines of a JSONL file so a 300 MB session still reads in a few milliseconds."""
    size = path.stat().st_size
    with path.open("rb") as fp:
        head = fp.read(HEAD_BYTES).decode("utf-8", "replace").splitlines()
        if size <= HEAD_BYTES:
            return head, head, size
        offset = max(0, size - TAIL_BYTES)
        fp.seek(offset)
        tail = fp.read(TAIL_BYTES).decode("utf-8", "replace").splitlines()
        if offset > 0 and tail:
            tail = tail[1:]           # first tail fragment may start mid-line
    return head, tail, size


def _record_file(raw: str, repo: Path, seen: set[str], files: list[str], base: str | None = None) -> None:
    """A file a session touched, relative to ``repo`` when it is under it. A relative path is the session's own: it
    is read against the folder the session worked in (``base``), never taken for one under ``repo`` (SW-swarm-1)."""
    if base and not Path(raw).is_absolute() and not raw.startswith(("/", "\\")):
        raw = str(Path(base) / raw)
    rel = _rel_file(raw, repo)
    if rel not in seen and len(files) < MAX_FILES:
        seen.add(rel)
        files.append(rel)


def _claude_tool_uses(o: dict[str, Any], repo: Path, tools: dict[str, int],
                      seen: set[str], files: list[str], base: str | None = None) -> None:
    raw_msg = o.get("message")
    msg: dict[str, Any] = raw_msg if isinstance(raw_msg, dict) else {}
    content = msg.get("content")
    if not isinstance(content, list):
        return
    for blk in content:
        if not isinstance(blk, dict) or blk.get("type") != "tool_use":
            continue
        name = str(blk.get("name") or "tool")
        tools[name] = tools.get(name, 0) + 1
        raw_inp = blk.get("input")
        if name in EDIT_TOOLS and isinstance(raw_inp, dict):
            for key in ("file_path", "path"):
                val = raw_inp.get(key)
                if isinstance(val, str) and val:
                    _record_file(val, repo, seen, files, base)


def _claude_tail_entry(o: dict[str, Any], repo: Path, state: dict[str, Any]) -> None:
    if o.get("timestamp"):
        state["last_at"] = str(o["timestamp"])
    if isinstance(o.get("cwd"), str) and o["cwd"]:
        state["cwd"] = o["cwd"]             # where the session worked: its relative paths are read against it
    if o.get("gitBranch"):
        state["branch"] = str(o["gitBranch"])
    kind = o.get("type")
    if kind == "ai-title" and o.get("aiTitle"):
        state["title"] = _clean_text(o.get("aiTitle"), 120)
    elif kind == "last-prompt" and o.get("lastPrompt"):
        state["prompt"] = _clean_text(o.get("lastPrompt"), 140)
    elif kind == "file-history-snapshot":
        raw_snap = o.get("snapshot")
        snap: dict[str, Any] = raw_snap if isinstance(raw_snap, dict) else {}
        raw_tracked = snap.get("trackedFileBackups")
        if isinstance(raw_tracked, dict):
            for fp_name in raw_tracked:
                _record_file(str(fp_name), repo, state["seen"], state["files"], state.get("cwd"))
    _claude_tool_uses(o, repo, state["tools"], state["seen"], state["files"], state.get("cwd"))


def _parse_claude_file(path: Path, repo: Path, now: float) -> dict[str, Any]:
    st = path.stat()
    head, tail, size = _read_edges(path)
    started, branch, cwd = None, None, None
    for raw in head[:40]:
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if isinstance(o, dict):
            started = started or (str(o["timestamp"]) if o.get("timestamp") else None)
            branch = branch or (str(o["gitBranch"]) if o.get("gitBranch") else None)
            cwd = cwd or (str(o["cwd"]) if isinstance(o.get("cwd"), str) else None)
    state: dict[str, Any] = {"last_at": _stamp(st.st_mtime), "branch": branch, "title": None, "prompt": None,
                             "tools": {}, "files": [], "seen": set(), "cwd": cwd}
    for raw in tail:
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if isinstance(o, dict):
            _claude_tail_entry(o, repo, state)
    return {"id": path.stem, "harness": "claude-code", "harness_label": "Claude Code", "source": "local",
            "active": (now - st.st_mtime) <= ACTIVE_S, "started_at": started, "last_active_at": state["last_at"],
            "mtime": st.st_mtime, "branch": state["branch"], "title": state["title"], "last_prompt": state["prompt"],
            "tools": state["tools"], "files_touched": state["files"], "size_bytes": size}


def _find_claude_dir(root: Path, repo: Path) -> Path | None:
    candidates = [_encode_claude(repo)]
    resolved = _resolve(repo)
    if resolved != repo:
        candidates.append(_encode_claude(resolved))
    for wanted in candidates:
        direct = root / wanted
        if direct.is_dir():
            return direct
    lows = {w.lower() for w in candidates}
    return next((d for d in root.iterdir() if d.is_dir() and d.name.lower() in lows), None)


def scan_claude(repo: Path, *, home: Path, now: float, limit: int = MAX_SESSIONS) -> dict[str, Any]:
    root = home / ".claude" / "projects"
    if not root.is_dir():
        return {"installed": False, "detected": False, "sessions": [], "why": "no ~/.claude/projects folder found"}
    target = _find_claude_dir(root, repo)
    if target is None:
        return {"installed": True, "detected": False, "sessions": [],
                "why": f"no Claude Code sessions recorded for {repo}"}
    try:
        files = sorted((p for p in target.glob("*.jsonl") if p.is_file()),
                       key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    except OSError as exc:
        return {"installed": True, "detected": False, "sessions": [], "why": f"could not read Claude folder: {exc}"}
    sessions: list[dict[str, Any]] = []
    for f in files:
        try:
            sessions.append(_parse_claude_file(f, repo, now))
        except OSError:
            continue
    return {"installed": True, "detected": bool(sessions), "dir": str(target), "sessions": sessions,
            "active": sum(1 for s in sessions if s["active"])}


def _cursor_slug(repo: Path) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "-", str(repo).strip("\\/")).strip("-").lower()


def _cursor_workspace(base: Path, want: str) -> tuple[str | None, float]:
    ws_id, ws_mtime = None, 0.0
    if not base.is_dir():
        return ws_id, ws_mtime
    try:
        entries = list(base.iterdir())
    except OSError:
        return ws_id, ws_mtime
    for d in entries:
        wj = d / "workspace.json"
        if not wj.is_file():
            continue
        try:
            doc = json.loads(wj.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        if _uri_to_path(doc.get("folder") or "") == want:
            db = d / "state.vscdb"
            mt = db.stat().st_mtime if db.is_file() else wj.stat().st_mtime
            if mt >= ws_mtime:
                ws_id, ws_mtime = d.name, mt
    return ws_id, ws_mtime


def _epoch(stamp: Any) -> float | None:
    """An entry's ISO time (``2026-11-30T09:01:22.123Z``) as seconds, or None when it says none."""
    try:
        t = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=dt.UTC)).timestamp()


def last_entry_at(path: Path, *, prefer: tuple[str, ...] = (), nbytes: int = 16_384) -> float | None:
    """The time of a JSON-lines session file's last entry that records one (its ``timestamp``), from its last few
    kilobytes, preferring entries whose ``type`` is in ``prefer`` (the agent's own work); None when no entry says one.
    When the window holds no whole timestamped row, or none of ``prefer`` (a large last work row, a big tool output),
    it grows up to ``TAIL_BYTES``. A copy, a sync or an editor only opening the folder again rewrites the file, never
    its entries (SW-swarm-4)."""
    try:
        size = path.stat().st_size
    except OSError:
        return None
    while True:
        rows = _timed_rows(path, size, nbytes)
        if rows is None:
            return None
        own = [o for o in rows if o.get("type") in prefer]
        if (own if prefer else rows) or nbytes >= min(size, TAIL_BYTES):
            break
        nbytes = min(nbytes * 4, TAIL_BYTES)
    return _epoch((own or rows or [{}])[-1].get("timestamp"))


def _timed_rows(path: Path, size: int, nbytes: int) -> list[dict[str, Any]] | None:
    """The whole rows with a time in a file's last ``nbytes`` (the first, partial one dropped); None when unreadable."""
    try:
        with path.open("rb") as fh:
            fh.seek(max(0, size - nbytes))
            lines = fh.read(nbytes).decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    rows = []
    for raw in lines[1:] if size > nbytes else lines:
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if isinstance(o, dict) and _epoch(o.get("timestamp")) is not None:
            rows.append(o)
    return rows


def _files(sd: Path) -> list[tuple[float, Path]]:
    """A folder's files, newest first by their modification time."""
    out = []
    try:
        for f in sd.rglob("*"):
            if f.is_file():
                out.append((f.stat().st_mtime, f))
    except OSError:
        pass
    return sorted(out, key=lambda x: x[0], reverse=True)


def _cursor_dir_stats(pdir: Path | None, ws_time: float) -> tuple[int, int, float, str]:
    """(transcripts, terminals, last active, its basis): the newest agent transcript's last recorded entry, else the
    newest transcript or terminal file's time, else the workspace's file time, which Cursor rewrites whenever it only
    opens the folder. The basis is "entry" or "file time", so a reader can say which it is."""
    if pdir is None:
        return 0, 0, ws_time, "file time"
    transcripts, terminals = _files(pdir / "agent-transcripts"), _files(pdir / "terminals")
    entry = last_entry_at(transcripts[0][1]) if transcripts else None
    if entry is not None:
        return len(transcripts), len(terminals), entry, "entry"
    files = [t for t, _ in transcripts[:1] + terminals[:1]]
    return len(transcripts), len(terminals), max(files) if files else ws_time, "file time"


def scan_cursor(repo: Path, *, home: Path, appdata: Path | None, now: float) -> dict[str, Any]:
    base = _cursor_appdata(home, appdata) / "Cursor" / "User" / "workspaceStorage"
    proj_root = home / ".cursor" / "projects"
    if not (base.is_dir() or proj_root.is_dir()):
        return {"installed": False, "detected": False, "sessions": [], "why": "Cursor workspace storage not found"}
    ws_id, ws_mtime = _cursor_workspace(base, _norm(repo))
    slugs = {_cursor_slug(repo), _cursor_slug(_resolve(repo))}
    pdir = next((d for d in proj_root.iterdir() if d.is_dir() and d.name.lower() in slugs), None) \
        if proj_root.is_dir() else None
    transcripts, terminals, latest, basis = _cursor_dir_stats(pdir, ws_mtime)
    if not ws_id and pdir is None:
        return {"installed": True, "detected": False, "sessions": [],
                "why": f"no Cursor workspace or project trace found for {repo}"}
    active = latest > 0 and (now - latest) <= ACTIVE_S
    sess = {"id": ws_id or (pdir.name if pdir else "cursor"), "harness": "cursor", "harness_label": "Cursor",
            "source": "local", "active": active, "started_at": None, "last_active_at": _stamp(latest or None),
            "mtime": latest, "last_active_basis": basis, "branch": None,
            "title": f"Cursor workspace ({terminals} terminal(s), {transcripts} transcript(s))",
            "last_prompt": None, "tools": {}, "files_touched": [], "terminals": terminals, "transcripts": transcripts}
    return {"installed": True, "detected": True, "workspace_id": ws_id, "sessions": [sess], "active": int(active)}


def _codex_head(path: Path) -> tuple[str | None, str | None, str]:
    try:
        with path.open("rb") as fp:
            head = fp.read(8192).decode("utf-8", "replace").splitlines()[:15]
    except OSError:
        return None, None, path.stem
    cwd, branch, sid = None, None, path.stem
    for raw in head:
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(o, dict):
            continue
        raw_pl = o.get("payload")
        pl: dict[str, Any] = raw_pl if isinstance(raw_pl, dict) else o
        if isinstance(pl.get("cwd"), str):
            cwd = pl["cwd"]
        raw_git = pl.get("git")
        if isinstance(raw_git, dict) and raw_git.get("branch"):
            branch = str(raw_git["branch"])
        if pl.get("id"):
            sid = str(pl["id"])
    return cwd, branch, sid


def scan_codex(repo: Path, *, home: Path, now: float, limit: int = 4) -> dict[str, Any]:
    root = home / ".codex" / "sessions"
    if not root.is_dir():
        return {"installed": False, "detected": False, "sessions": [], "why": "no ~/.codex/sessions folder found"}
    want = _norm(repo)
    try:
        candidates = sorted((p for p in root.rglob("*.jsonl") if p.is_file()),
                            key=lambda p: p.stat().st_mtime, reverse=True)[:40]
    except OSError:
        candidates = []
    found: list[dict[str, Any]] = []
    for f in candidates:
        cwd, branch, sid = _codex_head(f)
        if not (cwd and _norm(cwd) == want):
            continue
        try:
            mt = f.stat().st_mtime
        except OSError:
            continue
        entry = last_entry_at(f, prefer=CODEX_WORK)    # the session's own last entry, else the file's time (M-316)
        at = entry if entry is not None else mt
        found.append({"id": sid, "harness": "codex", "harness_label": "Codex", "source": "local",
                      "active": (now - at) <= ACTIVE_S, "started_at": None, "last_active_at": _stamp(at),
                      "last_active_basis": "entry" if entry is not None else "file time",
                      "mtime": at, "branch": branch, "title": f"Codex session {sid[:12]}",
                      "last_prompt": None, "tools": {}, "files_touched": []})
    sessions = sorted(found, key=lambda x: x["mtime"], reverse=True)[:limit]
    return {"installed": True, "detected": bool(sessions), "sessions": sessions,
            "active": sum(1 for s in sessions if s["active"])}


def _summarize(repo: Path, by_tool: dict[str, dict[str, Any]]) -> dict[str, Any]:
    sessions = sorted((s for t in by_tool.values() for s in t["sessions"]),
                      key=lambda s: float(s.get("mtime") or 0), reverse=True)
    for s in sessions:
        s.pop("mtime", None)
    cannot_see = [f"{name}: {info['why']}" for name, info in by_tool.items()
                  if info.get("installed") and not info.get("detected") and info.get("why")]
    if not any(info.get("detected") for info in by_tool.values()):
        cannot_see = [f"no local Claude Code, Cursor or Codex sessions were found for {repo}"]
    harnesses = {k: {"installed": v["installed"], "detected": v["detected"],
                     "sessions": len(v["sessions"]), "active": v.get("active", 0)}
                 for k, v in by_tool.items()}
    return {"measured": True, "working_copy": str(repo), "sessions": sessions[:10],
            "active_count": sum(1 for s in sessions if s.get("active")),
            "harnesses": harnesses, "cannot_see": cannot_see}


def scan(project: Any, *, home: Path | None = None, appdata: Path | None = None,
         now: float | None = None, fresh: bool = False) -> dict[str, Any]:
    """Read-only trace of local IDE & terminal coding agents working on ``project``'s repository."""
    repo, why = wip.working_copy(project)
    if repo is None:
        return {"measured": False, "working_copy": None, "why": why, "sessions": [], "active_count": 0,
                "harnesses": {}, "cannot_see": [f"local IDE/terminal sessions cannot be read: {why}"]}
    user_home = home if home is not None else Path.home()
    ts = time.time() if now is None else now
    key = (_norm(repo), _norm(user_home))
    use_cache = not fresh and home is None and appdata is None and now is None
    if use_cache and key in _cache and ts - _cache[key][0] < CACHE_S:
        return _cache[key][1]
    by_tool = {"claude-code": scan_claude(repo, home=user_home, now=ts),
               "cursor": scan_cursor(repo, home=user_home, appdata=appdata, now=ts),
               "codex": scan_codex(repo, home=user_home, now=ts)}
    out = _summarize(repo, by_tool)
    if use_cache:
        _cache[key] = (ts, out)
    return out


__all__ = ["scan", "scan_claude", "scan_codex", "scan_cursor"]
