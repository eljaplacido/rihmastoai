"""What each coding agent is given on a project, now against what it should be (FR-AGR1, FB-0014).

The owner (2026-11-30): every tab populated per project, with its current state, what is missing, where and how to
fix it. For the agents' own context that means, read here by rule and never run:

- **where the rules are**: the project's main source and every part (kernel/project_origin.py ``folders``), each
  read from its committed revision (the folder's HEAD on this computer, else Rihmasto's own mirror of main, else
  the material brought in), with what kernel/agent_context.py recognises there: rule files, skills, subagents,
  commands, hooks and permissions, tool servers;
- **which agent reads which rules** (``READS``): Claude Code reads CLAUDE.md and its .claude folder, Codex, Cursor,
  GitHub Copilot and OpenCode read AGENTS.md, Cursor its .cursor folder, Gemini CLI its GEMINI.md, and so on, each
  with why. An agent counts as working here when one of its sessions ran in the project's folders on this computer
  (kernel/agent_sessions.py) or it posted to the project's channel; an agent working here with no rule it reads is
  a gap;
- **what Rihmasto recorded** (``agent_context.json``, written at adoption and by ``record``) against the code now:
  missing, behind (files added or gone since), or current;
- **drift**: the rule files at a project's root telling different agents different test commands; the rules telling
  agents a test command other than the one a person set for the project (kernel/runner_record.py); Rihmasto's own
  section in a rule file naming an older contract than the project's.

``view`` answers all of it for one project; ``record`` writes ``agent_context.json`` (the main source in the shape
kernel/ide.py ``record`` writes, and each part's) and logs ``agent_context_read`` with who asked. Reading writes
nothing: folders are read through git or a walk, and answers are kept ``CACHE_S`` seconds per folder and revision.
"""

from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path, PurePosixPath
from typing import Any

from kernel import agent_context as ac
from kernel import agent_sessions, project_origin
from kernel.agent_context_use import stated_commands
from kernel.insights.lines import count as plural

FILE = "agent_context.json"
CACHE_S = 60
GIT_TIMEOUT = 20
GROUPS = (("instructions", "Rules"), ("skills", "Skills"), ("agents", "Subagents"), ("commands", "Commands"),
          ("settings", "Hooks and permissions"), ("mcp", "Tool servers"))
AGENTS = {"claude-code": "Claude Code", "codex": "Codex", "cursor": "Cursor", "copilot": "GitHub Copilot",
          "gemini": "Gemini CLI", "opencode": "OpenCode", "windsurf": "Windsurf", "cline": "Cline"}
# Which agent reads which file, by its lower-case path, and why: the agents' own documented places.
READS = tuple((agent, re.compile(rule), why) for agent, rule, why in (
    ("claude-code", r"(^|/)claude\.md$", "Claude Code reads every CLAUDE.md from the root down to where it works"),
    ("claude-code", r"(^|/)\.claude/", "Claude Code reads its own .claude folder: rules, skills, subagents, "
                                       "commands, hooks"),
    ("claude-code", r"(^|/)\.mcp\.json$", "Claude Code starts the tool servers of .mcp.json once a person approves"),
    ("claude-code", r"(^|/)(?<!\.agents/)skills/[^/]+/skill\.md$", "a skills folder: Claude Code reads it when the "
                                                                    "repository is installed as a plugin"),
    ("codex", r"(^|/)\.agents/skills/", "Codex reads the shared skills of .agents/skills"),
    ("codex", r"(^|/)agents\.md$", "Codex reads AGENTS.md from the root down to where it works"),
    ("cursor", r"(^|/)agents\.md$", "Cursor reads AGENTS.md as project rules"),
    ("cursor", r"(^|/)(\.cursor/|\.cursorrules$)", "Cursor reads its .cursor folder (rules, commands, tool servers)"),
    ("copilot", r"(^|/)\.github/(copilot-instructions\.md|instructions/)", "GitHub Copilot reads its instructions "
                                                                           "in .github"),
    ("copilot", r"(^|/)agents\.md$", "GitHub Copilot's coding agent reads AGENTS.md"),
    ("copilot", r"(^|/)\.vscode/mcp\.json$", "Copilot in VS Code starts the tool servers of .vscode/mcp.json"),
    ("gemini", r"(^|/)gemini\.md$", "Gemini CLI reads GEMINI.md"),
    ("opencode", r"(^|/)agents\.md$", "OpenCode reads AGENTS.md"),
    ("windsurf", r"(^|/)\.windsurf(rules$|/)", "Windsurf reads its rules"),
    ("cline", r"(^|/)\.clinerules", "Cline reads .clinerules"),
))
OPENCODE_FALLBACK = "OpenCode reads CLAUDE.md when the project has no AGENTS.md"
AGENT_POSTS = ("channel_posted", "agent_progress", "dev_session_recorded", "agent_handoff")
SECTION = re.compile(r"<!--\s*rihmasto:begin\s+([a-z0-9_-]+)\s*-->")
SECTION_REV = re.compile(r"### The contract \(revision ([^)]*)\)")
_cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}


def clear_cache() -> None:
    _cache.clear()


# -- reading a source ------------------------------------------------------------------------------------------------

def _git(folder: Path, *args: str, stdin: bytes | None = None) -> bytes | None:
    """A read-only git command's output, or None when it fails or takes too long."""
    try:
        proc = subprocess.run(["git", "-c", "core.hooksPath=", "-C", str(folder), *args], input=stdin,
                              capture_output=True, timeout=GIT_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _blobs(repo: Path, sha: str, names: list[str]) -> dict[str, bytes]:
    """Many files of one revision in one ``git cat-file --batch``: {path: bytes}."""
    if not names:
        return {}
    out = _git(repo, "cat-file", "--batch", stdin="".join(f"{sha}:{n}\n" for n in names).encode("utf-8")) or b""
    got: dict[str, bytes] = {}
    at = 0
    for name in names:
        end = out.find(b"\n", at)
        if end < 0:
            break
        head = out[at:end].split()
        if len(head) < 3 or head[1] != b"blob":
            at = end + 1
            continue
        size = int(head[2])
        got[name] = out[end + 1:end + 1 + size]
        at = end + 1 + size + 1
    return got


def _from_git(repo: Path, rev: str) -> dict[str, Any] | None:
    """The agent context of a committed revision, every file read in one batch; None when git cannot read it."""
    sha = (_git(repo, "rev-parse", "--verify", "--quiet", rev + "^{commit}") or b"").decode().strip()
    if not sha:
        return None
    hit = _cache.get((str(repo), sha))
    if hit and time.time() - hit[0] < CACHE_S * 10:
        return hit[1]
    listed = _git(repo, "ls-tree", "-r", "-z", "--name-only", sha)
    if listed is None:
        return None
    names = [n.decode("utf-8", "surrogateescape") for n in listed.split(b"\0") if n]
    picked = [(rel, sub) for rel in names if (sub := ac.sub_kind(rel))][:ac.MAX_FILES]
    blobs = _blobs(repo, sha, [rel for rel, sub in picked if sub not in ("personal", "skill_file")])
    ctx = ac.assemble([ac.read_entry(rel, sub, blobs.get(rel), keep_text=True) for rel, sub in picked],
                      keep_text=True) | {"revision": sha}
    _cache[(str(repo), sha)] = (time.time(), ctx)
    return ctx


def _from_folder(path: Path) -> dict[str, Any]:
    hit = _cache.get((str(path), "walk"))
    if hit and time.time() - hit[0] < CACHE_S:
        return hit[1]
    ctx = ac.from_folder(path, keep_text=True)
    _cache[(str(path), "walk")] = (time.time(), ctx)
    return ctx


def _sections(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """Rihmasto's own section in a rule file: the project it names and the contract revision it was copied at."""
    out = []
    for e in ctx.get("instructions") or []:
        text = e.get("text") or ""
        found = SECTION.search(text)
        if found:
            rev = SECTION_REV.search(text[found.end():])
            out.append({"file": e["path"], "pid": found.group(1), "revision": rev.group(1).strip() if rev else ""})
    return out


def _root_tests(ctx: dict[str, Any]) -> dict[str, list[str]]:
    """The test commands each rule file at the root states, per file (none deduplicated across files)."""
    out = {}
    for e in ctx.get("instructions") or []:
        if "/" not in e["path"] and e.get("text"):
            tests = [s["command"] for s in stated_commands([e]) if s["kind"] == "test"]
            if tests:
                out[e["path"]] = tests
    return out


def _lean(ctx: dict[str, Any], confidential: bool) -> dict[str, Any]:
    """The context without any file's text (and, on a confidential project, without what the files say)."""
    keep = {g: [{k: v for k, v in e.items() if k != "text" and not (confidential and k in ("description", "title"))}
                for e in ctx.get(g) or []] for g, _ in GROUPS}
    return {**{k: v for k, v in ctx.items() if k not in keep and k != "personal"}, **keep,
            "sections": _sections(ctx), "root_tests": _root_tests(ctx)}


def _source(key: str, label: str, read_from: str, ctx: dict[str, Any] | None, project: Any, **more: Any
            ) -> dict[str, Any]:
    if ctx is None:
        return {"key": key, "label": label, "read": False, "read_from": read_from, **more}
    lean = _lean(ctx, bool(project.meta.get("confidential")))
    return {"key": key, "label": label, "read": True, "read_from": read_from, "ctx": lean,
            "counts": {g: len(lean.get(g) or []) for g, _ in GROUPS}, **more}


def _read_folder(f: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    path = Path(f["path"])
    if f.get("kind") == "git" or (path / ".git").exists():
        ctx = _from_git(path, "HEAD")
        return ctx, f"the last commit in {f['path']}"
    return _from_folder(path), f"the files of {f['path']}"


def _main(project: Any, folder: dict[str, Any] | None) -> dict[str, Any]:
    if folder is not None and folder["here"]:
        ctx, said = _read_folder(folder)
        if ctx is not None:
            return _source("main", "main", said, ctx, project, path=folder["path"])
    mirror = project.path("repo.git")
    if mirror.is_dir() and (ctx := _from_git(mirror, "main")) is not None:
        return _source("main", "main", "Rihmasto's own copy of its code (main), as last synced", ctx, project)
    attached = project.meta.get("attached") or {}
    if attached.get("repo") and Path(attached["repo"]).is_dir():
        ctx = _from_git(Path(attached["repo"]), attached.get("branch") or "HEAD")
        said = f"the last commit on {attached.get('branch') or 'its branch'} in {attached['repo']}"
        return _source("main", "main", said, ctx, project, path=attached["repo"])
    brought = (project.read("material.json", None) or {}).get("agent_context")
    if isinstance(brought, dict):
        return _source("main", "main", "the material brought in", ac.assemble([]) | brought, project)
    why = (f"its folder {folder['path']} is not on this computer and Rihmasto keeps no copy of its code"
           if folder else "no folder, repository or material was recorded for it")
    return _source("main", "main", why, None, project)


def sources(project: Any) -> list[dict[str, Any]]:
    """The places the project's agent rules live, the main source first, then each part, each read or with why not."""
    folders = project_origin.folders(project)
    main = next((f for f in folders if f["role"] == "main"), None)
    return [_main(project, main), *part_sources(project, folders)]


def part_sources(project: Any, folders: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Each part's agent rules, read or with why not (no part: [])."""
    out: list[dict[str, Any]] = []
    for f in project_origin.folders(project) if folders is None else folders:
        if f["role"] != "part":
            continue
        if not f["here"]:
            out.append(_source(f"part:{f['label']}", f["label"], f"{f['path']} is not on this computer"
                               + (f" (it is on {f['machine']})" if f.get("machine") else ""), None, project,
                               path=f["path"]))
            continue
        ctx, said = _read_folder(f)
        out.append(_source(f"part:{f['label']}", f["label"], said if ctx is not None else
                           f"{f['path']} could not be read", ctx, project, path=f["path"]))
    return out


# -- who reads what --------------------------------------------------------------------------------------------------

def reads(agent: str, path: str, has_agents_md: bool = True) -> str | None:
    """Why ``agent`` reads the file at ``path``, or None when it does not."""
    low = path.replace("\\", "/").lower()
    why = next((w for a, rule, w in READS if a == agent and rule.search(low)), None)
    if why is None and agent == "opencode" and not has_agents_md and PurePosixPath(low).name == "claude.md":
        return OPENCODE_FALLBACK
    return why


def _entries(srcs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every recognised file of every source read, with its group and source."""
    out = []
    for s in srcs:
        for g, _ in GROUPS:
            for e in (s.get("ctx") or {}).get(g) or []:
                out.append({"group": g, "path": e["path"], "source": s["label"], "tool": e.get("tool"),
                            "about": e.get("applies_to") or e.get("description") or e.get("name") or ""})
    return out


def _posts(project: Any) -> list[tuple[str, str | None]]:
    """(agent, when) for each post or progress report a coding agent made in the project's ledger."""
    out = []
    for record in project.ledger().records():
        ev = (record.get("event") if isinstance(record, dict) else None) or {}
        pl = ev.get("payload") if isinstance(ev, dict) else None
        if isinstance(pl, dict) and ev.get("kind") in AGENT_POSTS:
            who = next((str(pl[k]) for k in ("agent", "harness", "author") if str(pl.get(k) or "") in AGENTS), None)
            if who:
                out.append((who, ev.get("at")))
    return out


def used(project: Any, *, home: Path | None = None) -> dict[str, Any]:
    """The coding agents seen working on the project: their sessions on this computer (each with its swarm lane)
    and their posts in its channel; and the tools installed here."""
    found = agent_sessions.sessions(project, home=home)
    by: dict[str, dict[str, Any]] = {}
    hide = bool(project.meta.get("confidential"))
    for s in found["sessions"]:
        row = by.setdefault(s["harness"], {"sessions": [], "posts": 0, "last_at": None})
        row["sessions"].append({"lane": s.get("lane") or agent_sessions.lane_id(s["harness"], str(s["id"])),
                                "id": str(s["id"])[:8], "active": bool(s.get("active")),
                                "last_at": s.get("last_active_at"), "title": None if hide else s.get("title")})
        row["last_at"] = max(filter(None, (row["last_at"], s.get("last_active_at"))), default=None)
    for who, at in _posts(project):
        row = by.setdefault(who, {"sessions": [], "posts": 0, "last_at": None})
        row["posts"] += 1
        row["last_at"] = max(filter(None, (row["last_at"], at)), default=None)
    return {"agents": by, "installed": found.get("installed") or {}, "cannot_see": found.get("cannot_see") or []}


def _judged(word: str, rules: int, working: bool, installed: bool) -> dict[str, str]:
    """An agent's state on the project and its reason: its rules, a gap when it works here blind, else suggested."""
    if rules:
        return {"state": "ok", "why": f"{word} reads {plural(rules, 'rule file')} here"}
    if working:
        return {"state": "gap", "why": f"{word} works here and reads none of the project's rules"}
    if installed:
        return {"state": "suggested", "why": f"{word} is on this computer; no rule here is written for it"}
    return {"state": "na", "why": f"no rule here is written for {word}"}


def agent_rows(srcs: list[dict[str, Any]], seen: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per coding agent that works here, has rules or is installed here: what it reads, group by group."""
    files = _entries(srcs)
    has_agents_md = any(PurePosixPath(f["path"].lower()).name == "agents.md" for f in files)
    rows = []
    for agent, word in AGENTS.items():
        mine = [f | {"why": why} for f in files if (why := reads(agent, f["path"], has_agents_md))]
        use = seen["agents"].get(agent) or {"sessions": [], "posts": 0, "last_at": None}
        working = bool(use["sessions"] or use["posts"])
        if not (mine or working or seen["installed"].get(agent)):
            continue
        groups = {g: [f for f in mine if f["group"] == g] for g, _ in GROUPS}
        installed = bool(seen["installed"].get(agent))
        rows.append({"agent": agent, "word": word, "working": working, "installed": installed,
                     "sessions": use["sessions"], "posts": use["posts"], "last_at": use["last_at"], "files": groups,
                     "counts": {g: len(v) for g, v in groups.items()},
                     **_judged(word, len(groups["instructions"]), working, installed)})
    rows.sort(key=lambda r: (not r["working"], not r["counts"]["instructions"], r["word"]))
    return rows


__all__ = ["AGENTS", "FILE", "GROUPS", "READS", "agent_rows", "clear_cache", "reads", "sources", "used"]
