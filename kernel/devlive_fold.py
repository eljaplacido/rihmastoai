"""Development events folded into the rows the views already read (FR-DEV3).

- ``sessions``: one row per (machine, harness, session) **in kernel/agent_sessions.py's row shape** (lane, harness,
  cwd, active, started and last active, branch, last prompt, tools, files touched, what it does now, waiting, ended)
  plus ``machine``, ``source``, ``person`` and the tests it ran, so the Swarm, Board, Trace, live map and Ask read a
  session on another machine as they read one here;
- ``git_states``: the newest git state per (machine, folder), in kernel/wip.py ``read``'s shape (measured, branch,
  tracking, ahead and behind, changed counts, said, nudge);
- ``ide``: the newest IDE window per (machine, app, folder).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import wip
from kernel.agent_sessions import HARNESS_WORDS, lane_id
from kernel.local_agents import ACTIVE_S

LABELS = {**HARNESS_WORDS, "aider": "Aider", "gemini-cli": "Gemini CLI", "opencode": "OpenCode", "vscode": "VS Code",
          "jetbrains": "JetBrains", "other": "another tool"}
MAX_TESTS = 10
SESSIONLESS = ("git.state", "ide.active")


def label(harness: str) -> str:
    return LABELS.get(harness) or harness


def epoch(stamp: Any) -> float:
    try:
        t = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    return (t if t.tzinfo else t.replace(tzinfo=dt.UTC)).timestamp()


def _blank(r: dict[str, Any]) -> dict[str, Any]:
    return {"lane": lane_id(r["harness"], r["session"]), "id": r["session"], "harness": r["harness"],
            "harness_label": label(r["harness"]), "parsed": True, "cwd": r.get("cwd"), "active": False,
            "started_at": None, "last_active_at": None, "branch": None, "title": None, "last_prompt": None,
            "prompts": 0, "tools": {}, "files_touched": [], "now_doing": None, "todos": [], "context": None,
            "tool_pending": False, "waiting": False, "ended": False, "tests": [], "machine": r["machine"],
            "source": r.get("source"), "person": r.get("person"), "folder": None, "folder_path": r.get("cwd"),
            "match": None, "matched_by": None, "hint": r.get("hint"), "scope": r.get("scope") or [],
            "_waiting_at": None}


def _first(s: dict[str, Any], r: dict[str, Any]) -> None:
    """The fields any event fills when they are still empty, and who and where it came from."""
    for mine, theirs in (("cwd", "cwd"), ("folder_path", "cwd"), ("hint", "hint")):
        if not s[mine]:
            s[mine] = r.get(theirs)
    for key in ("source", "person"):
        if r.get(key):
            s[key] = r[key]
    at = str(r.get("at") or "")
    if at > str(s["last_active_at"] or ""):
        s["last_active_at"] = at
    if r["event"] == "session.started" and at and (not s["started_at"] or at < s["started_at"]):
        s["started_at"] = at
    if (r.get("git") or {}).get("branch"):
        s["branch"] = r["git"]["branch"]
    if r.get("files"):
        s["files_touched"] = list(dict.fromkeys([*s["files_touched"], *r["files"]]))[:20]


def _apply(s: dict[str, Any], r: dict[str, Any]) -> None:
    _first(s, r)
    kind, at = r["event"], r.get("at")
    if kind == "prompt.submitted":
        s["last_prompt"] = r.get("summary") or s["last_prompt"]
        s["prompts"] = max(int(s["prompts"]), int(r.get("count") or 0), 1)
    elif kind in ("tool.completed", "tool.failed") and r.get("tool"):
        s["tools"][r["tool"]] = s["tools"].get(r["tool"], 0) + 1
        s["now_doing"] = {"tool": r["tool"], "target": r.get("target"), "at": at, "failed": kind == "tool.failed"}
    elif kind == "test.ran" and r.get("test"):
        s["tests"].append({**r["test"], "runner": r.get("name") or r.get("tool"), "at": at})
    elif kind == "session.waiting":
        s["_waiting_at"] = at
    elif kind == "session.ended":
        s["ended"] = True


def _finish(s: dict[str, Any], now: float) -> dict[str, Any]:
    last = s["last_active_at"]
    waited = s.pop("_waiting_at")
    s["waiting"] = bool(waited) and not s["ended"] and str(waited) >= str(last)
    s["active"] = not s["ended"] and (now - epoch(last)) <= ACTIVE_S
    s["started_at"] = s["started_at"] or last
    s["tests"] = sorted(s["tests"], key=lambda t: str(t.get("at") or ""), reverse=True)[:MAX_TESTS]
    s["title"] = s["last_prompt"]
    return s


def sessions(records: list[dict[str, Any]], *, now: float) -> list[dict[str, Any]]:
    """One agent_sessions-shaped row per session, active first, then the newest."""
    by: dict[tuple[str, str, str], dict[str, Any]] = {}
    for r in sorted(records, key=lambda x: str(x.get("at") or "")):
        if r.get("event") in SESSIONLESS or not r.get("session"):
            continue
        key = (str(r["machine"]), str(r["harness"]), str(r["session"]))
        _apply(by.setdefault(key, _blank(r)), r)
    rows = [_finish(s, now) for s in by.values()]
    rows.sort(key=lambda s: (not s["active"], -epoch(s["last_active_at"])))
    return rows


def _age(at: Any, now: float) -> float | None:
    t = epoch(at) or None
    return None if t is None else max(0.0, now - t)


def _said(changed: dict[str, Any], total: int) -> str:
    kinds = ", ".join(f"{changed[k]} {k}" for k in wip.KINDS if changed.get(k))
    if not total:
        return "Nothing uncommitted"
    return f"{total} changed file{'s' if total != 1 else ''} not committed ({kinds})"


def _reading(r: dict[str, Any], now: float) -> dict[str, Any]:
    g = r.get("git") or {}
    changed = g.get("changed") or {}
    total = int(changed.get("total") or 0)
    out: dict[str, Any] = {
           "measured": True, "why": None, "applies": True, "path": r.get("cwd"), "machine": r.get("machine"),
           "branch": g.get("branch"), "tracking": g.get("tracking"), "ahead": g.get("ahead") or 0,
           "behind": g.get("behind") or 0, "last_commit_at": g.get("last_commit_at"),
           "last_commit_age_s": _age(g.get("last_commit_at"), now), "changed": changed, "work": changed,
           "areas": [], "piles": [], "oldest_change_at": g.get("oldest_change_at"),
           "oldest_change_age_s": _age(g.get("oldest_change_at"), now), "read_at": r.get("at"),
           "branches": g.get("branches") or [], "remote": g.get("remote")}
    old = out["oldest_change_age_s"] is not None and out["oldest_change_age_s"] >= wip.OLD_DAYS * 86400
    out["nudge"] = bool(total) and (total >= wip.LARGE or old)
    out["said"] = f"{_said(changed, total)}{wip._where(out)}."
    return out


def git_states(records: list[dict[str, Any]], *, now: float) -> list[dict[str, Any]]:
    """The newest git state per (machine, folder), as work-in-progress readings."""
    newest: dict[tuple[str, str], dict[str, Any]] = {}
    for r in records:
        if r.get("event") != "git.state" or not r.get("cwd"):
            continue
        key = (str(r.get("machine")), str(r["cwd"]))
        if str(r.get("at") or "") >= str(newest.get(key, {}).get("at") or ""):
            newest[key] = r
    return [_reading(r, now) for r in newest.values()]


def ide(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The newest IDE window per (machine, app, folder), the newest first."""
    newest: dict[tuple[str, str, str], dict[str, Any]] = {}
    for r in records:
        win = r.get("ide") or {}
        if r.get("event") != "ide.active" or not win.get("folder"):
            continue
        key = (str(r.get("machine")), str(win.get("app")), str(win["folder"]))
        if str(r.get("at") or "") >= str(newest.get(key, {}).get("at") or ""):
            newest[key] = {"machine": r.get("machine"), "app": win.get("app"), "app_label": label(str(win.get("app"))),
                           "folder": win["folder"], "at": r.get("at")}
    return sorted(newest.values(), key=lambda w: str(w["at"] or ""), reverse=True)


__all__ = ["epoch", "git_states", "ide", "label", "sessions"]
