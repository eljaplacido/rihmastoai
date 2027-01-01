"""Every coding-agent session that worked on a project, one by one (the agent swarm, FR-SWM1).

kernel/local_agents.py reads one working copy and keeps a few sessions per tool, so forty-six Claude Code sessions
of one build run read as one, and work started in a part of the project, or in the folder that holds it, is not
seen at all. This module reads a project's sessions the way the swarm draws them, one lane per session:

- the folders are the project's own (kernel/project_origin.py ``folders``: the main source, the working copy and
  every part), and the Claude Code session folders are those whose sessions recorded one of them as their working
  directory, or a folder inside one, or the folder that holds one (kernel/origin_sessions.py). A session started in
  the folder that holds the project is kept only when it touched a file under one of the project's folders, and it
  says so ("matched by: parent folder");
- each Claude Code session is its own row, keyed ``claude-code:<the first 8 characters of its id>``: the newest
  ``PARSED`` of a folder are read (the first rows and the last ``TAIL_BYTES`` only, so a session of hundreds of
  megabytes costs a few hundred kilobytes) for its title, last prompt, branch, the tools it used, the files it
  touched, what it is doing now (its last tool call), its own to-do list (the last ``TodoWrite``, or the tasks it
  made with ``TaskCreate`` and ``TaskUpdate``) and how full its context was at its last turn (``message.usage``);
  older ones are listed from the file's dates alone;
- a Cursor workspace opened on one of the folders is one row, as is each Codex session whose working directory is
  one of them;
- what cannot be seen is said: a folder that is not on this computer (and the machine its origin names), a tool
  installed here that has no reader (OpenCode's and the Antigravity CLI's own stores are read:
  kernel/sessions_opencode.py, kernel/sessions_agy.py; a store in a format not read yet is said).

Reading only, with answers kept ``CACHE_S`` seconds. Titles and prompts keep the 140 redacted characters
kernel/local_agents.py keeps; nothing else of a conversation is read into Rihmasto.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

from kernel import cursor_work, origin_sessions, project_origin
from kernel import local_agents as la
from kernel.insights.lines import count

CACHE_S = 30
LISTED = 20                  # a Claude Code folder's sessions listed, the newest first
PARSED = 8                   # of those, read for their title, tools, to-dos and context
TAIL_BYTES = 512 * 1024      # how much of a session's end is read
DETAIL_TAIL = 2 * 1024 * 1024   # one session opened in the drawer: a longer tail, to find its to-do list
MAX_TODOS = 30
HARNESS_WORDS = {"claude-code": "Claude Code", "cursor": "Cursor", "codex": "Codex", "opencode": "OpenCode",
                 "agy": "Antigravity CLI"}
# Context windows Rihmasto knows by a model's name; any other model's fill is said in tokens, its window unknown.
WINDOWS = (("[1m]", 1_000_000), ("-1m", 1_000_000))
_cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}


def clear_cache() -> None:
    _cache.clear()


plural = count   # n and the word, as a person writes it ("1 session", "3 sessions")


def user_home() -> Path:
    """The person's home the coding agents keep their sessions in (``RIHMA_AGENTS_HOME`` names another, for a test
    or a demo home)."""
    return Path(os.environ.get("RIHMA_AGENTS_HOME") or os.path.expanduser("~"))


def lane_id(harness: str, sid: str) -> str:
    """The swarm's key for one session: its tool and the first 8 characters of its id."""
    return f"{harness}:{str(sid)[:8]}"


# -- one Claude Code session ----------------------------------------------------------------------------------------

def _tail_lines(path: Path, size: int, nbytes: int) -> list[str]:
    with path.open("rb") as fh:
        start = max(0, size - nbytes)
        fh.seek(start)
        lines = fh.read(nbytes).decode("utf-8", "replace").splitlines()
    return lines[1:] if start > 0 and lines else lines


def _short_target(name: str, inp: dict[str, Any]) -> str | None:
    """What a tool call was about, in a few characters: a file's name, a command's first words, a pattern."""
    for key in ("file_path", "path", "notebook_path"):
        if isinstance(inp.get(key), str) and inp[key]:
            return Path(inp[key].replace("\\", "/")).name
    if isinstance(inp.get("command"), str):
        return la._clean_text(inp["command"], 60)
    for key in ("pattern", "description", "subject", "prompt", "url", "query"):
        if isinstance(inp.get(key), str) and inp[key]:
            return la._clean_text(inp[key], 60)
    return None


def _todo(t: dict[str, Any]) -> dict[str, Any]:
    return {"content": la._clean_text(t.get("content") or t.get("activeForm"), 140) or "",
            "status": str(t.get("status") or "pending")}


def _todos_from(name: str, inp: dict[str, Any], tasks: dict[str, dict[str, Any]]) -> list[dict[str, Any]] | None:
    """A whole to-do list (TodoWrite), or None after updating the task list (TaskCreate, TaskUpdate)."""
    if name == "TodoWrite" and isinstance(inp.get("todos"), list):
        return [_todo(t) for t in inp["todos"] if isinstance(t, dict)]
    tid = str(inp.get("taskId") or inp.get("id") or "")
    if name == "TaskCreate":
        tasks[tid or str(len(tasks) + 1)] = _todo({"content": inp.get("subject") or inp.get("description"),
                                                   "status": inp.get("status")})
    elif name == "TaskUpdate" and tid in tasks and inp.get("status"):
        tasks[tid]["status"] = str(inp["status"])
    return None


def _usage(msg: dict[str, Any]) -> int | None:
    u = msg.get("usage")
    if not isinstance(u, dict):
        return None
    keys = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")
    return sum(int(u.get(k) or 0) for k in keys if isinstance(u.get(k), (int, float)))


def window_of(model: str | None) -> int | None:
    low = str(model or "").lower()
    return next((n for mark, n in WINDOWS if mark in low), None)


def _rows(lines: list[str]) -> list[dict[str, Any]]:
    out = []
    for raw in lines:
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if isinstance(o, dict):
            out.append(o)
    return out


def _blocks(o: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    msg = said if isinstance(said := o.get("message"), dict) else {}
    content = parts if isinstance(parts := msg.get("content"), list) else []
    return msg, [b for b in content if isinstance(b, dict)]


def _scan_tail(lines: list[str], repo: Path, cwd: str | None = None) -> dict[str, Any]:
    """Everything the swarm reads from a session's last rows; ``cwd``, where it worked, reads its relative paths."""
    state: dict[str, Any] = {"last_at": None, "branch": None, "title": None, "prompt": None, "tools": {},
                             "files": [], "seen": set(), "cwd": cwd, "turn_at": None}
    got: dict[str, Any] = {"now_doing": None, "todos": None, "context": None, "pending": False}
    tasks: dict[str, dict[str, Any]] = {}
    tests: dict[str, dict[str, Any]] = {}       # the test runs it made, by tool call (FR-DEV3)
    for o in _rows(lines):
        la._claude_tail_entry(o, repo, state)
        state["turn_at"] = o.get("timestamp") if o.get("type") in TURNS and o.get("timestamp") else state["turn_at"]
        msg, blocks = _blocks(o)
        for blk in blocks:
            _test_block(o, blk, tests)
            if blk.get("type") == "tool_use":
                inp = took if isinstance(took := blk.get("input"), dict) else {}
                name = str(blk.get("name") or "tool")
                got.update(now_doing={"tool": name, "target": _short_target(name, inp), "at": o.get("timestamp")},
                           pending=True)
                got["todos"] = _todos_from(name, inp, tasks) or got["todos"]
            elif blk.get("type") == "tool_result":
                got["pending"] = False
        if o.get("type") == "assistant" and (n := _usage(msg)) is not None:
            got["context"] = {"tokens": n, "model": msg.get("model"), "at": o.get("timestamp")}
    todos = got["todos"] if got["todos"] is not None else list(tasks.values())
    return {"state": state, "now_doing": got["now_doing"], "todos": todos[:MAX_TODOS], "context": got["context"],
            "tool_pending": got["pending"], "tests": sorted(tests.values(), key=lambda t: str(t["at"] or ""),
                                                            reverse=True)[:10]}


def _test_block(o: dict[str, Any], blk: dict[str, Any], tests: dict[str, dict[str, Any]]) -> None:
    """A shell call that runs tests (kernel/devprobe.py ``test_kind``), and its outcome and counts from its result."""
    from kernel import devprobe

    inp = blk["input"] if isinstance(blk.get("input"), dict) else {}
    runner = devprobe.test_kind(inp.get("command")) if blk.get("type") == "tool_use" else None
    if runner:
        tests[str(blk.get("id"))] = {"command": la._clean_text(inp.get("command"), 120), "runner": runner,
                                     "outcome": "unknown", "at": o.get("timestamp")}
    elif blk.get("type") == "tool_result" and str(blk.get("tool_use_id")) in tests:
        t = tests[str(blk.get("tool_use_id"))]
        content = blk.get("content")
        text = content if isinstance(content, str) else json.dumps(content)[-4096:]
        t.update(devprobe.test_counts(text) or {}, outcome="failed" if blk.get("is_error") else "passed")
        t["outcome"] = "failed" if t.get("failed") else t["outcome"]


def _head(path: Path) -> tuple[str | None, str | None, str | None]:
    """When the session started, its branch and the working directory it recorded first."""
    started = branch = cwd = None
    try:
        with path.open("rb") as fh:
            head = fh.read(la.HEAD_BYTES).decode("utf-8", "replace").splitlines()[:40]
    except OSError:
        return None, None, None
    for raw in head:
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if isinstance(o, dict):
            started = started or (str(o["timestamp"]) if o.get("timestamp") else None)
            branch = branch or (str(o["gitBranch"]) if o.get("gitBranch") else None)
            cwd = cwd or (str(o["cwd"]) if isinstance(o.get("cwd"), str) else None)
    return started, branch, cwd


def _context_said(ctx: dict[str, Any] | None) -> dict[str, Any] | None:
    if not ctx:
        return None
    window = window_of(ctx.get("model"))
    pct = round(100 * ctx["tokens"] / window) if window else None
    return ctx | {"window": window, "pct": pct}


def _last_at(stamp: Any, mtime: float) -> tuple[str | None, float]:
    """A session's last moment: its last recorded entry's own time (SW-swarm-4: a copy, a sync or a resume listing
    touches every file at once), else the file's modification time when no entry says one."""
    try:
        t = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        epoch = (t if t.tzinfo else t.replace(tzinfo=dt.UTC)).timestamp()
    except ValueError:
        epoch = mtime
    return la._stamp(epoch), epoch


# The entries that are the session's own work: a prompt or a reply. Claude Code also appends attachments and system
# rows when a session is only opened or listed again, at that moment, to several sessions at once.
TURNS = ("user", "assistant")


def _last_stamp(path: Path, size: int) -> Any:
    """The time of the last prompt or reply, else of the last entry that records one, from a session file's last few
    kilobytes."""
    rows = [o for o in _rows(_tail_lines(path, size, 16_384)) if o.get("timestamp")]
    turns = [o for o in rows if o.get("type") in TURNS]
    return (turns or rows or [{}])[-1].get("timestamp")


def claude_session(path: Path, repo: Path, now: float, *, tail: int = TAIL_BYTES) -> dict[str, Any]:
    """One Claude Code session read in full (its first rows and its last ``tail`` bytes)."""
    st = path.stat()
    started, branch, cwd = _head(path)
    got = _scan_tail(_tail_lines(path, st.st_size, tail), repo, cwd)
    s = got["state"]
    last, at = _last_at(s["turn_at"] or s["last_at"], st.st_mtime)
    return {"lane": lane_id("claude-code", path.stem), "id": path.stem, "harness": "claude-code",
            "harness_label": "Claude Code", "parsed": True, "transcript": str(path), "cwd": cwd,
            "active": (now - at) <= la.ACTIVE_S, "started_at": started,
            "last_active_at": last, "branch": s["branch"] or branch, "title": s["title"],
            "last_prompt": s["prompt"], "tools": s["tools"], "files_touched": s["files"], "size_bytes": st.st_size,
            "now_doing": got["now_doing"], "todos": got["todos"], "context": _context_said(got["context"]),
            "tool_pending": got["tool_pending"] and (now - at) > 120, "tests": got["tests"]}


def _listed_only(path: Path, now: float) -> dict[str, Any]:
    st = path.stat()
    started, branch, cwd = _head(path)
    last, at = _last_at(_last_stamp(path, st.st_size), st.st_mtime)
    return {"lane": lane_id("claude-code", path.stem), "id": path.stem, "harness": "claude-code",
            "harness_label": "Claude Code", "parsed": False, "transcript": str(path), "cwd": cwd,
            "active": (now - at) <= la.ACTIVE_S, "started_at": started,
            "last_active_at": last, "branch": branch, "title": None, "last_prompt": None,
            "tools": {}, "files_touched": [], "size_bytes": st.st_size, "now_doing": None, "todos": [],
            "context": None, "tool_pending": False}


def _under(files: list[str]) -> bool:
    """Whether a session touched a file under the folder it was read against (local_agents keeps those relative)."""
    return any(f and not (f.startswith("/") or (len(f) > 1 and f[1] == ":")) for f in files)


def _claude(found: list[dict[str, Any]], now: float) -> tuple[list[dict[str, Any]], list[str]]:
    rows, notes = [], []
    for d in found:
        folder = Path(d["path"])
        try:
            files = sorted((p for p in Path(d["dir"]).glob("*.jsonl") if p.is_file()),
                           key=lambda p: p.stat().st_mtime, reverse=True)[:LISTED]
        except OSError:
            continue
        skipped = 0
        for i, f in enumerate(files):
            try:
                row = claude_session(f, folder, now) if i < PARSED else _listed_only(f, now)
            except OSError:
                continue
            if d["match"] == "parent" and not (row["parsed"] and _under(row["files_touched"])):
                skipped += 1      # a session of the folder above: the project's only when it touched its files
                continue
            rows.append(row | {"folder": d["folder"], "folder_path": d["path"], "match": d["match"],
                               "matched_by": _matched_by(d, row)})
        if skipped:
            notes.append(f"{plural(skipped, 'Claude Code session')} in {d['cwd']} (the folder above {d['folder']}) "
                         "touched no file of this project, so they are left out")
    return rows, notes


def _matched_by(d: dict[str, Any], row: dict[str, Any]) -> str:
    if d["match"] == "parent":
        n = sum(1 for f in row["files_touched"] if _under([f]))
        return f"parent folder, {plural(n, 'file')} under {d['folder']}"
    return {"same": f"its folder ({d['folder']})", "inside": f"a folder inside {d['folder']}"}[d["match"]]


def _cursor(project: Any, cursor: dict[str, Any], home: Path, appdata: Path | None, now: float) -> list[dict[str, Any]]:
    rows, done = [], set()
    dirs = {t.get("path"): t.get("dir") for t in cursor.get("transcripts") or []}   # its own to-dos (CO-6)
    for w in list(cursor.get("found") or []) + list(cursor.get("transcripts") or []):
        path = w.get("path")
        if not path or path in done:
            continue
        done.add(path)
        got = la.scan_cursor(Path(path), home=home, appdata=appdata, now=now)
        for s in got.get("sessions") or []:
            s.pop("mtime", None)
            said = f"Cursor workspace: {plural(int(s.get('terminals') or 0), 'terminal')}, " \
                   f"{plural(int(s.get('transcripts') or 0), 'agent transcript')}"
            rows.append(s | {"lane": lane_id("cursor", s["id"]), "parsed": True, "folder": w.get("folder"),
                             "title": said, "folder_path": path, "match": w.get("match") or "same",
                             "matched_by": f"Cursor opened {w.get('folder')}", "now_doing": None,
                             "todos": cursor_work.lane_todos(dirs.get(path) or w.get("dir")),
                             "context": None, "tool_pending": False})
    return rows


def _codex(folders: list[dict[str, Any]], home: Path, now: float) -> list[dict[str, Any]]:
    rows = []
    for f in folders:
        if not f["here"]:
            continue
        for s in la.scan_codex(Path(f["path"]), home=home, now=now).get("sessions") or []:
            s.pop("mtime", None)
            rows.append(s | {"lane": lane_id("codex", s["id"]), "parsed": True, "folder": f["label"],
                             "folder_path": f["path"], "match": "same", "matched_by": f"its folder ({f['label']})",
                             "now_doing": None, "todos": [], "context": None, "tool_pending": False})
    return rows


def installed(home: Path, appdata: Path | None = None) -> dict[str, bool]:
    """The coding agents found on this computer, whether or not they worked on the project."""
    app = la._cursor_appdata(home, appdata)
    return {"claude-code": (home / ".claude").is_dir() or shutil.which("claude") is not None,
            "cursor": (app / "Cursor").is_dir() or (home / ".cursor").is_dir(),
            "codex": (home / ".codex").is_dir(),
            "opencode": (home / ".config" / "opencode").is_dir() or (home / ".local" / "share" / "opencode").is_dir(),
            "agy": (home / ".gemini" / "antigravity").is_dir() or (home / ".gemini" / "antigravity-cli").is_dir()}


NO_READER: dict[str, str] = {}    # OpenCode and the Antigravity CLI are read now (kernel/sessions_opencode.py, _agy.py)


def _elsewhere(project: Any) -> list[str]:
    """The machine the project's origin is on, when it is another one: agents working there are not seen here."""
    try:
        org = project_origin.origin(project)
    except (OSError, ValueError, KeyError):
        return []
    if org.get("kind") != "machine":
        return []
    known = org.get("machine")
    if known:     # its development is read, or why not, said by the machine's reading level (FR-DEV3)
        state = __import__("kernel.devlive", fromlist=["machine_state"]).machine_state(project.factory, known)
        if state["level"] not in ("off", "unreachable"):
            return []
    how = (f"it is registered: {state['said']}" if known else
           "Rihmasto does not know that machine yet: add it in Settings > Machines (ask Rihma \"add the "
           f"{org.get('host')} as a machine\") and test that it can be reached")
    return [f"This project's origin is on {org.get('host')} ({org.get('url')}): agents working there are not seen "
            f"from this computer; {how}"]


def _cannot(project: Any, folders: list[dict[str, Any]], tools: dict[str, bool]) -> list[str]:
    out = [f"{f['label']} ({f['path']}) is not on this computer" for f in folders if not f["here"]
           and not f.get("machine")]     # a folder on a registered machine is said by its reading (FR-DEV3)
    heard = __import__("kernel.devlive", fromlist=["reported_harnesses"]).reported_harnesses(project.factory)
    return out + _elsewhere(project) + [NO_READER[t] for t, on in tools.items() if on and t in NO_READER
                                        and t not in heard]


def _read(project: Any, home: Path, appdata: Path | None, ts: float) -> dict[str, Any]:
    folders = project_origin.folders(project)
    here = [{"path": f["path"], "label": f["label"]} for f in folders if f["here"]]
    found = origin_sessions.sessions(here, home=home, appdata=appdata) if here else {
        "claude_code": {"found": []}, "cursor": {"found": [], "transcripts": []}}
    claude, notes = _claude(found["claude_code"].get("found") or [], ts)
    rows = claude + _cursor(project, found["cursor"], home, appdata, ts) + _codex(folders, home, ts)
    for reader in ("sessions_opencode", "sessions_agy"):      # OpenCode and the Antigravity CLI (FR-SWM2-AC-12)
        got, said = __import__(f"kernel.{reader}", fromlist=["read"]).read(folders, home, ts)
        rows, notes = rows + got, notes + said
    extra = __import__("kernel.devlive", fromlist=["remote_rows"]).remote_rows(project, now=ts)   # FR-DEV3: the buffer
    rows += extra["sessions"]
    notes += extra["cannot_see"]
    rows.sort(key=lambda r: (not r["active"], -_epoch(r.get("last_active_at"))))
    tools = installed(home, appdata)
    return {"folders": folders, "sessions": rows, "installed": tools,
            "cannot_see": _cannot(project, folders, tools) + notes, "read_at": la._stamp(ts)}


def sessions(project: Any, *, home: Path | None = None, appdata: Path | None = None, now: float | None = None,
             fresh: bool = False) -> dict[str, Any]:
    """The project's sessions, the newest first, with the folders read and what cannot be seen."""
    home = home if home is not None else user_home()
    ts = time.time() if now is None else now
    key = (project.pid, str(home))
    hit = _cache.get(key)
    if not fresh and now is None and hit and ts - hit[0] < CACHE_S:
        return hit[1]
    out = _read(project, home, appdata, ts)
    if now is None:
        _cache[key] = (ts, out)
    return out


VIEW_SESSIONS = 20


def project_view(project: Any, *, home: Path | None = None, appdata: Path | None = None) -> dict[str, Any]:
    """The project's sessions in the shape the Board, the Trace, the live map and Ask read (``measured``,
    ``sessions``, ``active_count``, ``harnesses``, ``cannot_see``): one source of coding-agent sessions for every
    view, the same the Swarm draws (sweep SW-swarm-1)."""
    try:
        got = sessions(project, home=home, appdata=appdata)
    except (OSError, ValueError, RuntimeError, KeyError) as e:
        return {"measured": False, "sessions": [], "active_count": 0, "harnesses": {},
                "cannot_see": [f"the coding agents' sessions could not be read: {e}"[:200]]}
    rows = got["sessions"][:VIEW_SESSIONS]
    here = [f for f in got["folders"] if f.get("here")]
    harnesses: dict[str, dict[str, Any]] = {}
    for r in got["sessions"]:
        h = harnesses.setdefault(r["harness"], {"label": r["harness_label"], "sessions": 0, "active": 0})
        h["sessions"] += 1
        h["active"] += 1 if r.get("active") else 0
    measured = bool(here) or any(r.get("machine") for r in got["sessions"])     # FR-DEV3: a machine's rows count
    return {"measured": measured, "working_copy": here[0]["path"] if here else None,
            "folders": [f["path"] for f in here], "sessions": rows, "total": len(got["sessions"]),
            "active_count": sum(1 for r in got["sessions"] if r.get("active")), "harnesses": harnesses,
            "cannot_see": got["cannot_see"]}


def _epoch(stamp: Any) -> float:
    try:
        return dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def detail(row: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    """One session read again for the drawer, with a longer tail so its to-do list and context are found."""
    if row.get("harness") != "claude-code" or not row.get("transcript"):
        return row
    try:
        again = claude_session(Path(row["transcript"]), Path(row.get("folder_path") or "."),
                               time.time() if now is None else now, tail=DETAIL_TAIL)
    except OSError:
        return row
    keep = {k: row[k] for k in ("folder", "folder_path", "match", "matched_by") if k in row}
    return again | keep


__all__ = ["claude_session", "clear_cache", "detail", "installed", "lane_id", "project_view", "sessions",
           "window_of"]
