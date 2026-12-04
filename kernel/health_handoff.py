"""Hand a failing Health check to a coding agent (FR-HLT2): the brief's own section for the check.

The project's brief (kernel/agent_bridge.py) listed a failing check as its key and a short summary: no cause, no
files, no fix, no way to verify. Here, from Health's Explain (kernel/health_fixes.py ``explain``):

- ``section(project, key)``: the check, its label and state; the cause (its title, how real it is, the fix in words);
  the titles of Rihma's fixes; the files as ``file:lines`` with the rule's reason (only hits confirmed real or to look
  at, never a value); the last 40 evidence lines; the runner's commands with their folders; the GitHub repository and
  whether the project is confidential. KeyError for an unknown check; ValueError when it passes (nothing to hand);
- ``render(section)``: Markdown with The failing check, Why it fails, Where, The fix, How to verify (the stated
  command and Health's Run again);
- ``goal_line(section)``: ``Make <label> pass on <title>: <cause>``;
- ``record(...)``: the hand-off recorded as any hand-off is (the channel and ``agent_handoff``), naming the check.

The routes (cockpit/bridge_routes.py ``get_handoff``/``post_handoff`` with ``check``), the command line
(``rihmasto handoff <pid> --check <key>``) and Ask Rihma ("hand the secrets failure to Claude Code") use these.
"""

from __future__ import annotations

import re
from typing import Any

KEY = re.compile(r"[a-z0-9_.:-]{1,60}\Z")
EVIDENCE = 40


def valid(key: Any) -> str:
    text = str(key or "").strip()
    if not KEY.match(text):
        raise ValueError("check is a check's key, such as secrets or probe:prod")
    return text


def _where(d: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for f in d.get("files") or []:
        if f.get("realness") not in ("real", "look"):
            continue
        lines = [str(n) for n in (f.get("lines") or []) if n][:8]
        rows.append({"file": f.get("file"), "lines": lines, "said": f.get("said"), "reason": f.get("reason")})
    return rows


def _commands(d: dict[str, Any]) -> list[dict[str, str]]:
    runner = d.get("runner") or {}
    return [{"command": str(r.get("command")), "cwd": str(r.get("cwd") or "")} for r in runner.get("roots") or []
            if r.get("command")]


def section(project: Any, key: str) -> dict[str, Any]:
    """The hand-off section for one check of the project (see the module's words)."""
    from kernel import health_fixes

    d = health_fixes.explain(project, valid(key))
    if d.get("state") == "ok":
        raise ValueError("it passes: nothing to hand off")
    c = d.get("cause") or {}
    repo = (d.get("repo") or {}).get("slug") or (d.get("how") or {}).get("repo")
    return {"check": d["check"], "label": d.get("label") or d["check"], "state": d.get("state"),
            "project": project.pid, "title": project.meta.get("title") or project.pid,
            "cause": {"id": c.get("id"), "title": c.get("title") or d.get("summary") or "it does not pass",
                      "realness": c.get("realness_said"), "fix": c.get("fix") or "read the evidence and fix what it "
                                                                                  "names"},
            "fixes": [f.get("title") for f in d.get("fixes") or [] if f.get("title")],
            "where": _where(d), "evidence": list(d.get("evidence") or [])[-EVIDENCE:],
            "commands": _commands(d), "repo": repo, "summary": d.get("summary"),
            "confidential": bool(project.meta.get("confidential"))}


def goal_line(s: dict[str, Any]) -> str:
    return f"Make {s['label']} pass on {s['title']}: {s['cause']['title']}"


def render(s: dict[str, Any]) -> str:
    """The section as Markdown, after the project's brief."""
    out = ["", "## The failing check", f"- {s['label']} ({s['check']}) on {s['title']}: {s['state']}"]
    if s.get("summary"):
        out.append(f"- Last result: {s['summary']}")
    out += ["", "## Why it fails", f"- {s['cause']['title']}" + (f" ({s['cause']['realness']})"
                                                                     if s["cause"].get("realness") else "")]
    out += ["", "## Where"]
    out += [f"- {w['file']}" + (f":{','.join(w['lines'])}" if w["lines"] else "") + f": {w['reason'] or w['said']}"
            for w in s["where"]] or ["- the evidence below names it"]
    if s.get("repo"):
        out.append(f"- GitHub {s['repo']}")
    if s["evidence"]:
        out += ["", "```", *s["evidence"], "```"]
    out += ["", "## The fix", f"- {s['cause']['fix']}"]
    out += [f"- Rihma can also: {t}" for t in s["fixes"]]
    out += ["", "## How to verify"]
    out += [f"- `{c['command']}`" + (f" in `{c['cwd']}`" if c["cwd"] else "") for c in s["commands"]]
    out.append(f"- Then run the check again on Health ({s['check']}, Run again) and report back in the agent channel.")
    if s["confidential"]:
        out.append("- Confidential project: give this only to an agent on a local model.")
    return "\n".join(out) + "\n"


def with_check(project: Any, b: dict[str, Any], key: str) -> tuple[dict[str, Any], str]:
    """The brief with the check's section and goal: ``(brief, markdown)``."""
    from kernel import agent_bridge as bridge

    s = section(project, key)
    b = {**b, "goal": goal_line(s), "check": s}
    return b, bridge.render(b) + render(s)


def record(project: Any, b: dict[str, Any], text: str, *, to: str, person: str, persona: str, via: str,
           filed: str | None = None, runner: str | None = None) -> dict[str, Any]:
    """A hand-off of a check, recorded as any hand-off: the channel's message and ``agent_handoff`` naming it (and
    the change it was filed as, when the builder cell runs it)."""
    from kernel import agent_bridge as bridge
    from kernel import agent_channel as ch

    s = b["check"]
    msg = ch.post(project, author=ch.person(person, persona), kind="handoff",
                  text=bridge.handoff_said(to, via, None, filed, runner) + f" For the failing check {s['check']}.",
                  refs={"cards": [filed] if filed else [], "tasks": [],
                        "criteria": [c["id"] for c in b.get("criteria") or []][:20]})
    project.log("agent_handoff", {"to": to, "via": via, "person": person, "persona": persona, "change": None,
                                  "check": s["check"], "cause": s["cause"].get("id"), "sha256": bridge.digest(text),
                                  "message": msg["id"], **({"filed": filed} if filed else {})})
    return msg


__all__ = ["goal_line", "record", "render", "section", "valid", "with_check"]
