"""Rihmasto's development probe (FR-DEV3, FR-DEV4): what coding agents, git and IDEs on one machine do now.

One stdlib-only file importing nothing of Rihmasto, because the same code is piped over the person's own ssh to a
remote ``python3 -I -`` (the pull), run by a person elsewhere as the relay (``--post``), run by hand for an import
(``--print``), and imported here: the same events (dev-event/1) on every path. It reads only fixed places (Claude
Code and Codex session files, VS Code family and JetBrains state, git's own status: names and counts, never content),
never ``~/.ssh``, a token file or a working tree's files, writes nothing, and keeps a prompt to 140 redacted
characters. Python 3.8 or later: no ``removeprefix``, no ``datetime.UTC``, no ``match``.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

PARAMS_JSON = None    # the ssh pull replaces this exact line with a JSON string literal (kernel/devlive_remote.py)
VERSION = 1
SECRET_LIKE = re.compile(r"(?i)(?:sk-[a-z0-9]{16,}|ghp_[a-z0-9]{20,}|bearer\s+\S{12,}|api[_-]?key\s*[:=]\s*\S+"
                         r"|rihma_[a-z_]*token\s*=\s*\S+|x-rihmasto-token\s*:\s*\S+"   # a relay or push token too
                         r"|(?-i:\b[a-z]{2}_(?=[A-Za-z0-9_-]*[A-Z])[A-Za-z0-9_-]{20,}))")
MAX_SESSIONS, MAX_FOLDERS, MAX_FILES, MAX_TESTS = 12, 12, 20, 10
HEAD_BYTES, TAIL_BYTES, XML_MAX, MAX_OUT_BYTES = 32 * 1024, 256 * 1024, 512 * 1024, 2_000_000
GIT_TIMEOUT, DEADLINE_S, GIT_KINDS = 5, 12, ("modified", "added", "deleted", "renamed", "conflicted", "untracked")
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "str_replace_editor", "apply_patch")
SHELL_TOOLS = ("Bash", "shell", "PowerShell", "run_terminal_cmd")
TEST_RUNNERS = (
    ("pytest", r"(?:^|\s)(?:python3?\s+-m\s+)?pytest\b"), ("unittest", r"\bpython3?\s+-m\s+unittest\b"),
    ("npm test", r"\b(?:npm|pnpm|yarn)\s+(?:run\s+)?test\b"), ("jest", r"\bnpx\s+jest\b|(?:^|\s)jest\b"),
    ("vitest", r"\bvitest\b"), ("playwright", r"\bplaywright\s+test\b"), ("go test", r"\bgo\s+test\b"),
    ("cargo test", r"\bcargo\s+test\b"), ("dotnet test", r"\bdotnet\s+test\b"),
    ("maven", r"\bmvnw?\s+(?:\S+\s+)*(?:test|verify)\b"), ("gradle", r"\bgradlew?\s+(?:\S+\s+)*test\b"),
    ("rspec", r"\brspec\b"), ("phpunit", r"\bphpunit\b"), ("mix test", r"\bmix\s+test\b"),
    ("swift test", r"\bswift\s+test\b"), ("ctest", r"\bctest\b"), ("make test", r"\bmake\s+test\b"),
    ("tox", r"(?:^|\s)tox\b"), ("nox", r"(?:^|\s)nox\b"))
_RUNNERS = [(name, re.compile(rx)) for name, rx in TEST_RUNNERS]
_COUNTS = (re.compile(r"(\d+)\s+passed"), re.compile(r"(\d+)\s+failed"), re.compile(r"Ran\s+(\d+)\s+tests?"),
           re.compile(r"failures=(\d+)"), re.compile(r"Tests:\s+(?:(\d+)\s+failed,\s+)?(\d+)\s+passed"))
IDE_APPS = (("Code", "vscode"), ("Code - Insiders", "vscode-insiders"), ("VSCodium", "vscodium"),
            ("Cursor", "cursor"), ("Windsurf", "windsurf"))
UTC = datetime.timezone.utc   # noqa: UP017 - the probe runs on Python 3.8, which has no datetime.UTC

def clean(value: Any, limit: int = 140) -> str | None:
    """Redacted (secret-like text), on one line, cut at ``limit``; None when there is no text."""
    if not isinstance(value, str):
        return None
    text = " ".join(SECRET_LIKE.sub("[redacted]", value).split()).strip()
    return (text[:limit].rstrip() + "..." if len(text) > limit else text) or None

def stamp(epoch: float | None) -> str | None:
    return datetime.datetime.fromtimestamp(epoch, UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if epoch else None

def epoch_of(text: Any) -> float | None:
    try:
        t = datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=UTC)).timestamp()

def test_kind(command: Any) -> str | None:
    """The test runner a shell command is (``pytest``, ``go test``), or None."""
    text = str(command or "")
    return next((name for name, rx in _RUNNERS if rx.search(text)), None)

def test_counts(text: Any) -> dict[str, int] | None:
    """Passed and failed numbers from a runner's summary line (the last 4 KB only), or None."""
    tail = str(text or "")[-4096:]
    passed = [int(m) for m in _COUNTS[0].findall(tail)]
    failed = [int(m) for m in _COUNTS[1].findall(tail)]
    ran = _COUNTS[2].findall(tail)
    if ran:
        bad = sum(int(m) for m in _COUNTS[3].findall(tail))
        return {"passed": max(0, int(ran[-1]) - bad), "failed": bad}
    jest = _COUNTS[4].findall(tail)
    if jest:
        return {"passed": int(jest[-1][1]), "failed": int(jest[-1][0] or 0)}
    if passed or failed:
        return {"passed": passed[-1] if passed else 0, "failed": failed[-1] if failed else 0}
    return None

def event_id(*parts: Any) -> str:
    """A stable id: the same state read again is a duplicate, a changed state is a new event."""
    return hashlib.sha256("\0".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:24]

def _event(kind, at, harness, session, cwd, what):
    body = json.dumps(what, sort_keys=True)
    eid = event_id(harness, session or "", kind, at or "", hashlib.sha256(body.encode("utf-8")).hexdigest())
    ev = {"v": VERSION, "id": eid, "at": at, "event": kind, "agent": {"harness": harness, "reporter": "probe"},
          "where": {}, "what": what}
    ev["agent"].update({"session": session} if session else {})
    ev["where"].update({"cwd": cwd} if cwd else {})
    return ev

def _load(raw):
    try:
        return json.loads(raw)
    except ValueError:
        return None

def _rows(lines):
    return [o for o in (_load(raw) for raw in lines) if isinstance(o, dict)]

def _edges(path):
    """The first ``HEAD_BYTES`` and the last ``TAIL_BYTES`` of a JSONL file, as lines."""
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        head = fh.read(HEAD_BYTES).decode("utf-8", "replace").splitlines()
        if size <= HEAD_BYTES:
            return head, head
        start = max(0, size - TAIL_BYTES)
        fh.seek(start)
        tail = fh.read(TAIL_BYTES).decode("utf-8", "replace").splitlines()
    return head, (tail[1:] if start > 0 and tail else tail)

def _newest(paths, since, limit):
    found = []
    for p in paths:
        try:
            mt = os.path.getmtime(p)
        except OSError:
            continue
        if since is None or mt >= since:
            found.append((mt, p))
    return [p for _, p in sorted(found, reverse=True)[:limit]]

def _glob(root, depth_pattern):
    import glob
    return glob.glob(os.path.join(root, *depth_pattern), recursive="**" in depth_pattern)

def _rel(path, cwd):
    """A file relative to the session's folder when under it, else its base name only."""
    raw = str(path).replace("\\", "/")
    base = str(cwd or "").replace("\\", "/").rstrip("/")
    if base and raw.lower().startswith(base.lower() + "/"):
        return raw[len(base) + 1:]
    if not (raw.startswith("/") or re.match(r"[A-Za-z]:/", raw)):
        return raw
    return raw.rsplit("/", 1)[-1]

def _text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""

def _claude_use(o, blk, st):
    name = str(blk.get("name") or "tool")
    inp = blk.get("input") if isinstance(blk.get("input"), dict) else {}
    target = inp.get("file_path") or inp.get("path") or inp.get("command") or inp.get("pattern")
    st["now"] = {"tool": name, "target": clean(str(target or ""), 60), "at": o.get("timestamp"),
                 "id": blk.get("id"), "failed": False}
    edited = (inp.get("file_path") or inp.get("path")) if name in EDIT_TOOLS else None
    if edited:
        rel = _rel(edited, st["cwd"])
        if rel not in st["files"] and len(st["files"]) < MAX_FILES:
            st["files"].append(rel)
        st["files_at"] = o.get("timestamp")
    runner = test_kind(inp.get("command")) if name in SHELL_TOOLS else None
    if runner:
        st["tests"][blk.get("id")] = {"command": clean(inp.get("command"), 120), "runner": runner,
                                      "outcome": "unknown", "at": o.get("timestamp")}

def _claude_result(blk, st):
    tid, err, test = blk.get("tool_use_id"), bool(blk.get("is_error")), st["tests"].get(blk.get("tool_use_id"))
    if st["now"] and st["now"].get("id") == tid:
        st["now"]["failed"] = err
    if test is not None:
        test["outcome"] = "failed" if err else "passed"
        content = blk.get("content")
        got = test_counts(content if isinstance(content, str) else _text_of(content))
        if got:
            test.update(got, outcome="failed" if got["failed"] else test["outcome"])

def _claude_prompt(o, content, st):
    if o.get("type") == "user" and _text_of(content).strip() and not o.get("isMeta"):
        st["prompt"], st["prompt_at"] = _text_of(content), o.get("timestamp")
        st["prompts"] += 1
    elif o.get("type") == "last-prompt" and o.get("lastPrompt"):
        st["prompt"] = str(o["lastPrompt"])

def _claude_row(o, st):
    st["last"] = o.get("timestamp") or st["last"]
    if isinstance(o.get("cwd"), str) and o["cwd"]:
        st["cwd"] = o["cwd"]
    if o.get("gitBranch"):
        st["branch"] = str(o["gitBranch"])
    msg = o.get("message") if isinstance(o.get("message"), dict) else {}
    content = msg.get("content")
    _claude_prompt(o, content, st)
    st["waiting"] = o.get("type") == "system" and bool(re.search(r"permission|waiting for", json.dumps(o)[:2000]))
    for blk in content if isinstance(content, list) else []:
        kind = blk.get("type") if isinstance(blk, dict) else None
        _claude_use(o, blk, st) if kind == "tool_use" else _claude_result(blk, st) if kind == "tool_result" else None

def _claude_one(path, words):
    head, tail = _edges(path)
    first = _rows(head[:40])
    sid = os.path.splitext(os.path.basename(path))[0]
    st = {"cwd": None, "branch": None, "last": None, "prompt": None, "prompt_at": None, "prompts": 0, "files": [],
          "files_at": None, "now": None, "tests": {}, "waiting": False}
    started = next((o.get("timestamp") for o in first if o.get("timestamp")), None)
    st["cwd"] = next((o["cwd"] for o in first if isinstance(o.get("cwd"), str)), None)
    branch0 = next((str(o["gitBranch"]) for o in first if o.get("gitBranch")), None)
    for o in _rows(tail):
        _claude_row(o, st)
    last = st["last"] or stamp(os.path.getmtime(path))
    return sid, started or last, branch0, st, last, words

def _claude_tail(h, sid, cwd, st, last):
    out = []
    for t in sorted(st["tests"].values(), key=lambda t: str(t.get("at") or ""), reverse=True)[:MAX_TESTS]:
        test = {k: t[k] for k in ("command", "outcome", "passed", "failed") if k in t}
        out.append(_event("test.ran", t.get("at") or last, h, sid, cwd,
                          {"tool": "Bash", "target": t.get("command"), "test": test, "runner": t.get("runner")}))
    if st["now"]:
        kind = "tool.failed" if st["now"]["failed"] else "tool.completed"
        out.append(_event(kind, st["now"].get("at") or last, h, sid, cwd,
                          {"tool": st["now"]["tool"], "target": st["now"]["target"]}))
    if st["waiting"]:
        out.append(_event("session.waiting", last, h, sid, cwd, {}))
    return out

def _claude_events_of(sid, started, branch0, st, last, words):
    h, cwd, branch = "claude-code", st["cwd"], st["branch"] or branch0
    out = [_event("session.started", started, h, sid, cwd, {"git": {"branch": branch}} if branch else {})]
    if st["prompt"] and words != "none":
        out.append(_event("prompt.submitted", st["prompt_at"] or last, h, sid, cwd,
                          {"summary": clean(st["prompt"]), "count": st["prompts"]}))
    if st["files"]:
        out.append(_event("file.changed", st["files_at"] or last, h, sid, cwd, {"files": st["files"]}))
    return out + _claude_tail(h, sid, cwd, st, last)

def claude_events(home: Any, since: float | None = None, limit: int = MAX_SESSIONS,
                  words: str = "summary") -> list[dict[str, Any]]:
    """Events of the newest Claude Code sessions in ``home`` (``~/.claude/projects``), newest first."""
    root = os.path.join(str(home), ".claude", "projects")
    out = []
    for path in _newest(_glob(root, ("*", "*.jsonl")), since, limit):
        try:
            out.extend(_claude_events_of(*_claude_one(path, words)))
        except (OSError, ValueError):
            continue
    return out

def codex_events(home: Any, since: float | None = None, limit: int = MAX_SESSIONS) -> list[dict[str, Any]]:
    root = os.path.join(str(home), ".codex", "sessions")
    out = []
    for path in _newest(_glob(root, ("**", "rollout-*.jsonl")), since, limit):
        try:
            head, _ = _edges(path)
        except OSError:
            continue
        sid, cwd, branch, at = os.path.basename(path)[:-6], None, None, None
        for o in _rows(head[:15]):
            pl = o.get("payload") if isinstance(o.get("payload"), dict) else o
            cwd = pl.get("cwd") if isinstance(pl.get("cwd"), str) else cwd
            sid = str(pl.get("id") or sid)
            at = at or pl.get("timestamp") or o.get("timestamp")
            git = pl.get("git") if isinstance(pl.get("git"), dict) else {}
            branch = branch or (str(git["branch"]) if git.get("branch") else None)
        last = stamp(os.path.getmtime(path))
        out.append(_event("session.started", at or last, "codex", sid, cwd, {"git": {"branch": branch}} if branch
                          else {}))
        out.append(_event("other", last, "codex", sid, cwd, {}))     # its last activity: the file's own time
    return out

def _appdata(home, appdata):
    if appdata or sys.platform == "win32":
        return str(appdata or os.environ.get("APPDATA") or os.path.join(str(home), "AppData", "Roaming"))
    return os.path.join(str(home), *(("Library", "Application Support") if sys.platform == "darwin" else (".config",)))

def _uri_path(uri):
    if not isinstance(uri, str) or not uri.startswith("file://"):
        return None
    raw = urllib.parse.unquote(urllib.parse.urlsplit(uri).path)
    return raw[1:] if len(raw) >= 3 and raw[0] == "/" and raw[2] == ":" else raw

def _vscode(base, app, since):
    out = []
    for ws in _glob(os.path.join(base, "User", "workspaceStorage"), ("*", "workspace.json")):
        db = os.path.join(os.path.dirname(ws), "state.vscdb")
        try:
            mt = os.path.getmtime(db if os.path.exists(db) else ws)
            with open(ws, "rb") as fh:
                doc = json.loads(fh.read(65536).decode("utf-8", "replace"))
        except (OSError, ValueError):
            continue
        folder = _uri_path(doc.get("folder") if isinstance(doc, dict) else None)
        if folder and (since is None or mt >= since):
            out.append(_event("ide.active", stamp(mt), app, None, folder, {"ide": {"app": app, "folder": folder}}))
    return out

def _jetbrains(base, since):
    out = []
    for xml in _glob(os.path.join(base, "JetBrains"), ("*", "options", "recentProjects.xml")):
        try:
            if os.path.getsize(xml) > XML_MAX:
                continue
            tree = ET.parse(xml)
        except (OSError, ET.ParseError):
            continue
        for entry in tree.iter("entry"):
            folder = str(entry.get("key") or "").replace("$USER_HOME$", "~")
            meta = entry.find("value/RecentProjectMetaInfo")
            opt = meta.find("option[@name='activationTimestamp']") if meta is not None else None
            try:
                at = int(opt.get("value")) / 1000.0 if opt is not None else None
            except (TypeError, ValueError):
                at = None
            if folder and at and (since is None or at >= since):
                out.append(_event("ide.active", stamp(at), "jetbrains", None, folder,
                                  {"ide": {"app": "jetbrains", "folder": folder}}))
    return out

def ide_events(home: Any, appdata: Any = None, since: float | None = None) -> list[dict[str, Any]]:
    """The IDE windows opened on folders: VS Code family workspaces and JetBrains recent projects."""
    base = _appdata(home, appdata)
    out = []
    for folder, app in IDE_APPS:
        out.extend(_vscode(os.path.join(base, folder), app, since))
    return out + _jetbrains(base, since)

def _git(folder, *args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    try:
        got = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
                              "--no-optional-locks", *args], cwd=os.path.expanduser(folder), stdin=subprocess.DEVNULL,
                             capture_output=True, timeout=GIT_TIMEOUT, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return got.stdout if got.returncode == 0 else None

def _kind(entry):
    """kernel/wip.py's kinds, from one porcelain v2 entry."""
    if entry[:2] in ("? ", "u ", "2 "):
        return {"? ": "untracked", "u ": "conflicted", "2 ": "renamed"}[entry[:2]]
    xy = entry[2:4] if len(entry) > 4 else ".."
    return "added" if "A" in xy else "deleted" if "D" in xy else "modified"

def _status(folder):
    raw = _git(folder, "status", "--porcelain=v2", "--branch", "-z", "--untracked-files=all")
    if raw is None:
        return None
    heads, counts, skip = {}, dict.fromkeys(GIT_KINDS, 0), 0
    for part in raw.decode("utf-8", "replace").split("\0"):
        if skip:
            skip -= 1
            continue
        if part.startswith("# branch."):
            key, _, value = part[len("# branch."):].partition(" ")
            heads[key] = value
        elif part[:2] in ("1 ", "2 ", "u ", "? "):
            counts[_kind(part)] += 1
            skip = 1 if part.startswith("2 ") else 0
    counts["total"] = sum(counts.values())
    return heads, counts

def _remote(folder):
    raw = (_git(folder, "config", "--get", "remote.origin.url") or b"").decode("utf-8", "replace").strip()
    return re.sub(r"//[^/@\s]+@", "//", raw)[:200] or None

def _branches(folder):
    fmt = "--format=%(refname:short)%00%(committerdate:unix)%00%(upstream:track)"
    raw = _git(folder, "for-each-ref", "--count=10", "--sort=-committerdate", fmt, "refs/heads")
    out = []
    for line in (raw or b"").decode("utf-8", "replace").splitlines():
        name, _, rest = line.partition("\0")
        when, _, track = rest.partition("\0")
        ahead = re.search(r"ahead (\d+)", track)
        behind = re.search(r"behind (\d+)", track)
        out.append({"name": name[:120], "last_commit_at": stamp(int(when)) if when.isdigit() else None,
                    "ahead": int(ahead.group(1)) if ahead else 0, "behind": int(behind.group(1)) if behind else 0})
    return out

def git_state(folder: str) -> dict[str, Any] | None:
    """One working copy's git state (counts, branch, ahead/behind, branches), or None when it is not one."""
    got = _status(folder)
    if got is None:
        return None
    heads, counts = got
    ab = re.match(r"\+(\d+) -(\d+)", heads.get("ab", ""))
    last = (_git(folder, "log", "-1", "--format=%ct") or b"").decode().strip()
    return {"branch": None if heads.get("head") in (None, "(detached)") else heads.get("head"),
            "tracking": heads.get("upstream"), "ahead": int(ab.group(1)) if ab else 0,
            "behind": int(ab.group(2)) if ab else 0, "changed": counts, "remote": _remote(folder),
            "last_commit_at": stamp(int(last)) if last.isdigit() else None, "branches": _branches(folder)}

def git_events(folders: list[Any], since: float | None = None) -> list[dict[str, Any]]:
    out = []
    for folder in list(dict.fromkeys(os.path.expanduser(str(f)) for f in folders if f))[:MAX_FOLDERS]:   # ~/src/x
        state = git_state(folder) if os.path.isdir(folder) else None
        if state is not None:      # a re-read within ten minutes is the same event
            out.append(_event("git.state", stamp(int(time.time() // 600) * 600), "git", None, folder, {"git": state}))
    return out

def collect(params: dict[str, Any]) -> list[dict[str, Any]]:
    """Every collector's events within the deadline, newest first."""
    home = params.get("home") or os.path.expanduser("~")
    since = epoch_of(params["since"]) if params.get("since") else None
    want = set(params.get("harnesses") or ("claude-code", "codex", "ide"))
    t0, out, appdata = time.monotonic(), [], params.get("appdata")
    steps = (("claude-code", lambda: claude_events(home, since, words=params.get("words") or "summary")),
             ("codex", lambda: codex_events(home, since)), ("ide", lambda: ide_events(home, appdata, since)))
    for name, step in steps:
        if name in want and time.monotonic() - t0 < float(params.get("deadline") or DEADLINE_S):
            out.extend(step())
    folders = [e["where"].get("cwd") for e in out if e["event"] == "session.started"]
    out.extend(git_events(list(params.get("folders") or []) + folders, since))
    return sorted(out, key=lambda e: str(e.get("at") or ""), reverse=True)

def emit(events: list[dict[str, Any]], out: Any) -> None:
    """JSON lines on ``out``, ASCII only, cut at ``MAX_OUT_BYTES`` with a last ``{"partial": true}`` line."""
    used = 0
    for ev in events:
        line = json.dumps(ev, ensure_ascii=True, sort_keys=True) + "\n"
        if used + len(line) > MAX_OUT_BYTES:
            out.write('{"partial": true}\n')
            return
        out.write(line)
        used += len(line)

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None

def post_url_ok(url: Any) -> bool:
    parts = urllib.parse.urlsplit(str(url or ""))
    loop = parts.hostname in ("127.0.0.1", "localhost", "::1")
    return parts.scheme == "https" or (parts.scheme == "http" and loop)

def post(url: str, token: str, events: list[dict[str, Any]]) -> tuple[int, dict[str, Any]]:
    """POST the events as JSON lines with the relay token; (status, answer). No redirect is followed."""
    if not post_url_ok(url):
        return 0, {"error": "post to an https address, or http on this computer only"}
    body = "".join(json.dumps(e, ensure_ascii=True) + "\n" for e in events).encode("ascii")
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/x-ndjson", "X-Rihmasto-Token": token})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read(65536).decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as exc:
        return exc.code, {"error": exc.reason}
    except (OSError, ValueError) as exc:
        return 0, {"error": str(exc)[:200]}

def _relay(args, params):
    token = os.environ.get(args.token_env or "", "")
    if not token:
        sys.stderr.write("set the token in the environment variable named by --token-env\n")
        return 2
    wait = 0
    while True:
        status, answer = post(args.post, token, collect(params))
        sys.stderr.write(f"posted: {status} {json.dumps(answer)[:200]}\n")
        if args.once or not args.every:
            return 0 if status == 200 else 1
        wait = args.every if status == 200 else min(max(wait * 2, args.every), 3600)
        time.sleep(wait)

def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="devprobe", description="What coding agents, git and IDEs do here now.")
    ap.add_argument("--print", action="store_true", help="print the events as JSON lines")
    ap.add_argument("--post", help="the cockpit's intake address (https, or http on this computer)")
    ap.add_argument("--token-env", help="the environment variable that holds the relay token")
    ap.add_argument("--every", type=int, default=0, help="post again every N seconds")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--folder", action="append", default=[], help="a working copy to read git state of")
    ap.add_argument("--since-hours", type=float, default=24.0)
    args = ap.parse_args(argv)
    params = {"folders": args.folder, "since": stamp(time.time() - args.since_hours * 3600)}
    if args.post:
        return _relay(args, params)
    emit(collect(params), sys.stdout)
    return 0

def _stdin_main(text):
    """The pull's transport: parameters are data, a JSON string decoded here, never code."""
    try:
        params = json.loads(text)
    except ValueError:
        sys.stdout.write('{"error": "the parameters are not JSON"}\n')
        return 2
    emit(collect(params if isinstance(params, dict) else {}), sys.stdout)
    return 0

if __name__ == "__main__":
    sys.exit(_stdin_main(PARAMS_JSON) if PARAMS_JSON is not None else main())
