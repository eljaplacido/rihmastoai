"""What a coding agent session knows (FR-SWV1-AC-6): the rules it loaded, the specs and contracts it read, the skills
and Rihma tools it used, its token budget, and what a hand-off brief gave it against what it took in.

``known(project, row)`` reads the session's own folder and transcript, never its words:

- **rules loaded**: the rule files on the session's folder path inside the project, from the project's folder down to
  where it works, that its tool reads (kernel/agent_rules.py ``reads``): every CLAUDE.md and the .claude/rules of
  Claude Code; AGENTS.md for Codex, Cursor and OpenCode; Cursor's .cursor/rules that always apply or whose globs match
  a file it touched. Rihmasto's own section counts as Rihmasto's when the folder carries its session-start hook.
  Personal files (CLAUDE.local.md, ~/.claude/CLAUDE.md) are listed as "personal, never read": Rihmasto names them
  and never opens them;
- **specs and contracts it read**: its Read, Grep and Glob calls in the transcript's tail on a path that names a spec,
  a contract, a requirement, an ADR, a decision or criteria, with when first;
- the **skills** it invoked and the **Rihma tools** (rihma_*, over MCP) it used, and its **token budget** (its
  context at its last turn).

``handoff_diff(project, row)`` finds the newest hand-off this session took (kernel/swarm_links.py ``taker``), rebuilds
its brief's keys (kernel/agent_bridge.py ``brief``: the criteria ids, the convention files, the tasks of those
criteria) and marks each carried and seen (the session read the file, or the id is in its prompts, its work or its
channel posts), carried but dropped, or seen but not carried. It keeps no brief text. Reading only.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any

SPEC = re.compile(r"(spec|contract|requirement|adr|decision|criteri)", re.I)
READS = ("Read", "Grep", "Glob")
IDS = re.compile(r"\b(FR-[A-Z0-9]+-AC-\d+)\b")
PERSONAL = "personal, never read"
MAX_ROWS = 40


def _folder_of(project: Any, row: dict[str, Any]) -> tuple[Path | None, Path | None]:
    """The project folder the session works in, and where it works (its cwd), both on this computer."""
    from kernel import project_origin
    from kernel.local_agents import _norm

    where = row.get("cwd") or row.get("folder_path")
    if not where:
        return None, None
    cwd = _norm(where)
    for f in project_origin.folders(project):
        root = _norm(f["path"])
        if f.get("here") and (cwd == root or cwd.startswith(root + "/")):
            return Path(f["path"]), Path(f["path"], *[x for x in cwd[len(root):].split("/") if x])
    root_p = Path(str(row.get("folder_path") or where))
    return root_p, root_p


def _ancestry(root: Path, cwd: Path) -> list[Path]:
    rel = cwd.parts[len(root.parts):] if cwd != root and len(cwd.parts) > len(root.parts) else ()
    return [root, *(root.joinpath(*rel[:i + 1]) for i in range(len(rel)))]


def _cursor_applies(path: Path, touched: list[str]) -> bool:
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:2000]
    except OSError:
        return False
    if re.search(r"^alwaysApply:\s*true\b", head, re.M):
        return True
    m = re.search(r"^globs:\s*(.+)$", head, re.M)
    globs = [g.strip().strip("\"'") for g in (m.group(1).split(",") if m else []) if g.strip()]
    return any(fnmatch.fnmatch(t, g) for g in globs for t in touched)


def _candidates(d: Path) -> list[Path]:
    out = [d / "CLAUDE.md", d / "AGENTS.md"]
    for sub, pat in ((d / ".claude" / "rules", "*.md"), (d / ".cursor" / "rules", "*.mdc")):
        if sub.is_dir():
            out += sorted(sub.glob(pat))
    return [p for p in out if p.is_file()]


def _rule_row(project: Any, root: Path, d: Path, p: Path, harness: str, touched: list[str]) -> dict[str, Any] | None:
    from kernel import agent_rules, swarm_reach

    rel = p.relative_to(root).as_posix()
    why = agent_rules.reads(harness, rel)
    if why is None or (p.suffix == ".mdc" and not _cursor_applies(p, touched)):
        return None
    out = {"path": rel, "why": why}
    if p.name == "CLAUDE.md":
        try:
            own = bool(agent_rules.SECTION.search(p.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            own = False
        if own and swarm_reach.folder_hooks(d, project.pid).get("section"):
            out["rihmasto"] = "Rihmasto's own section: its session-start hook is in this folder"
    return out


def rules_loaded(project: Any, row: dict[str, Any], *, home: Path | None = None) -> dict[str, Any]:
    """The rule files the session's tool reads on its folder path, and the personal ones named, never read."""
    from kernel.agent_sessions import user_home

    harness = str(row.get("harness") or "claude-code")
    root, cwd = _folder_of(project, row)
    if root is None or cwd is None or not root.is_dir():
        return {"rules": [], "personal": [], "why": "the session's folder is not on this computer"}
    touched = [str(f) for f in row.get("files_touched") or []]
    rules, personal = [], []
    for d in _ancestry(root, cwd):
        for p in _candidates(d):
            got = _rule_row(project, root, d, p, harness, touched)
            if got:
                rules.append(got)
        if (d / "CLAUDE.local.md").is_file():
            personal.append({"path": (d / "CLAUDE.local.md").relative_to(root).as_posix(), "said": PERSONAL})
    mine = (home if home is not None else user_home()) / ".claude" / "CLAUDE.md"
    if harness == "claude-code" and mine.is_file():
        personal.append({"path": "~/.claude/CLAUDE.md", "said": PERSONAL})
    return {"rules": rules, "personal": personal, "why": None}


def _tail(row: dict[str, Any]) -> list[dict[str, Any]]:
    from kernel import agent_sessions as ags

    path = Path(str(row.get("transcript") or ""))
    if not row.get("transcript") or not path.is_file():
        return []
    try:
        return ags._rows(ags._tail_lines(path, path.stat().st_size, ags.DETAIL_TAIL))
    except OSError:
        return []


def _target(inp: dict[str, Any]) -> str:
    return str(inp.get("file_path") or inp.get("path") or inp.get("pattern") or "")


def _tool_use(w: dict[str, Any], name: str, inp: dict[str, Any], at: Any, root: Path | None) -> None:
    """One tool call: a read of a spec or contract (with when first), a skill, or a Rihma tool."""
    target = _target(inp)
    if name in READS and target:
        w["read"].append(target.replace("\\", "/"))
        rel = _rel(target, root)
        if SPEC.search(rel) and rel not in w["specs"]:
            w["specs"][rel] = {"path": rel, "first_at": at, "tool": name}
    elif name == "Skill":
        w["skills"].add(str(inp.get("skill") or inp.get("command") or "a skill"))
    elif name.startswith("mcp__") and "rihma" in name.lower():
        w["tools"].add(name.split("__")[-1])


def _work(row: dict[str, Any], root: Path | None) -> dict[str, Any]:
    """Specs read, skills and Rihma tools used, and the words of its prompts and work, from the transcript's tail."""
    from kernel.agent_sessions import _blocks

    w: dict[str, Any] = {"specs": {}, "skills": set(), "tools": set(), "text": [], "read": []}
    for o in _tail(row):
        msg, blocks = _blocks(o)
        if isinstance(msg.get("content"), str):
            w["text"].append(msg["content"])
        for b in blocks:
            raw = b.get("input")
            inp: dict[str, Any] = raw if isinstance(raw, dict) else {}
            w["text"].append(str(b.get("text") or "") + " " + str(inp))
            if b.get("type") == "tool_use":
                _tool_use(w, str(b.get("name") or ""), inp, o.get("timestamp"), root)
    return {"specs": list(w["specs"].values())[:MAX_ROWS], "skills": sorted(w["skills"]),
            "mcp_tools": sorted(w["tools"]), "text": " ".join(w["text"]), "read": w["read"]}


def _rel(target: str, root: Path | None) -> str:
    t = target.replace("\\", "/")
    if root is not None:
        r = str(root).replace("\\", "/").rstrip("/") + "/"
        if t.lower().startswith(r.lower()):
            return t[len(r):]
    return t


def known(project: Any, row: dict[str, Any], *, home: Path | None = None) -> dict[str, Any]:
    """What the session knows: its rules, the specs it read, its skills and Rihma tools, its budget."""
    loaded = rules_loaded(project, row, home=home)
    root, _ = _folder_of(project, row)
    work = _work(row, root)
    n = len(loaded["rules"])
    said = (f"It loaded {n} rule file{'s' if n != 1 else ''}, read {len(work['specs'])} spec or contract file(s)"
            f" and used {len(work['skills'])} skill(s).")
    return {"harness": row.get("harness"), "rules": loaded["rules"], "personal": loaded["personal"],
            "rules_why": loaded["why"], "specs": work["specs"], "skills": work["skills"],
            "mcp_tools": work["mcp_tools"], "budget": row.get("context"), "said": said}


# -- the hand-off it took -------------------------------------------------------------------------------------------

def _taken_by(project: Any, row: dict[str, Any]) -> dict[str, Any] | None:
    from kernel import swarm_links, swarm_tracker

    now = project.factory.clock.stamp()
    for t in swarm_tracker.handoffs(project, now):        # the newest first
        took = swarm_links.taker(project, t)
        if took and took["lane"] == row.get("lane"):
            return t | {"taker": took}
    return None


def _keys(project: Any, change: str | None) -> list[tuple[str, str]]:
    from kernel import agent_bridge

    try:
        b = agent_bridge.brief(project, change=change)
    except ValueError:
        b = agent_bridge.brief(project, change=None) if change else {}
    crit = [c["id"] for c in b.get("criteria") or []]
    keys = [("criterion", c) for c in crit]
    keys += [("convention", str(p)) for p in ((b.get("conventions") or {}).get("instructions") or [])]
    keys += [("task", t["id"]) for t in b.get("plan") or [] if set(t.get("criteria") or []) & set(crit)
             and t.get("status") != "done"][:10]
    return keys[:MAX_ROWS]


def _posts(project: Any, row: dict[str, Any], since: str) -> str:
    from kernel import agent_channel as ch

    tool = str(row.get("harness") or "").split("-")[0]
    return " ".join(str(m.get("text") or "") for m in ch.read(project).get("messages") or []
                    if m["author"]["kind"] == "agent" and str(m["at"]) >= since
                    and str(m["author"].get("harness") or m["author"].get("name") or "").lower().startswith(tool))


def handoff_diff(project: Any, row: dict[str, Any]) -> dict[str, Any]:
    """The newest hand-off this session took: each key of its brief carried and seen, or dropped; ids it saw that
    the brief did not carry."""
    t = _taken_by(project, row)
    if t is None:
        return {"handoff": None, "rows": [], "dropped": [], "said": "No hand-off reached this session."}
    keys = _keys(project, t.get("change"))
    root, _ = _folder_of(project, row)
    work = _work(row, root)
    words = work["text"] + " " + _posts(project, row, str(t["at"]))
    rows = []
    for kind, key in keys:
        seen = key in words or (kind == "convention" and any(r.endswith(key) for r in work["read"]))
        rows.append({"kind": kind, "key": key, "state": "carried_seen" if seen else "dropped"})
    carried = {k for _, k in keys}
    rows += [{"kind": "criterion", "key": i, "state": "seen_not_carried"}
             for i in sorted(set(IDS.findall(words)) - carried)][:10]
    dropped = [r["key"] for r in rows if r["state"] == "dropped"]
    said = (f"{t['id']} handed {len(keys)} item(s); the session took in {len(keys) - len(dropped)}"
            + (f" and dropped {len(dropped)}: {', '.join(dropped[:5])}" if dropped else "") + ".")
    return {"handoff": t["id"], "at": t["at"], "change": t.get("change"), "inferred": t["taker"]["inferred"],
            "rows": rows, "dropped": dropped, "said": said}


__all__ = ["PERSONAL", "handoff_diff", "known", "rules_loaded"]
