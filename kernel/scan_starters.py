"""A starter for every gap a scan finds, built by rule from what the scan read (FR-STA1-AC-15).

``fix(gap, scan)`` gives ``{starter: {path, text}, change, ask}``: a file to copy into the project (the person copies
it; Rihmasto never writes into the project's folders), the words of a change card that files the gap for the
deciders (POST /api/projects/<pid>/changes, signed, then handed to a coding agent), and the question Ask Rihma
answers about it. The starters use what the scan found: the folders at the top of each read folder for CODEOWNERS
(with an ``@owner`` placeholder to replace), the declared deploy targets and CI files for DEPLOY.md, and the codes
of the items without criteria for an ``acceptance_criteria`` snippet. Every name is the project's own or a
placeholder; nothing is guessed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

TOP_DIRS = 12


def _tops(scan: dict[str, Any]) -> list[str]:
    """The folders at the top of each read folder (hidden ones and build output left out)."""
    out: list[str] = []
    for r in scan.get("roots") or []:
        try:
            kids = sorted(p.name for p in Path(str(r.get("path") or "")).iterdir() if p.is_dir()
                          and not p.name.startswith((".", "_")) and p.name not in ("node_modules", "dist", "build"))
        except OSError:
            kids = []
        out += [k for k in kids if k not in out]
    return out[:TOP_DIRS]


def _codeowners(scan: dict[str, Any]) -> dict[str, str]:
    rows = ["# Who reviews what: replace @owner with a person or team (the first match from the bottom wins).",
            "*                @owner"] + [f"/{d}/{' ' * max(1, 16 - len(d) - 2)}@owner" for d in _tops(scan)]
    return {"path": ".github/CODEOWNERS", "text": "\n".join(rows) + "\n"}


def _decisions() -> dict[str, str]:
    return {"path": "docs/decisions.md", "text": "# Decisions\n\nOne entry per decision, newest last; never edit an "
            "old one, supersede it.\n\n## D-0001 <the decision in one line>\n\n- Date: <YYYY-MM-DD>\n- Decided by: "
            "<person>\n- Context: <why it had to be decided>\n- Decision: <what was decided>\n- Consequences: <what "
            "follows, what it rules out>\n"}


def _deploy(scan: dict[str, Any]) -> dict[str, str]:
    targets = [d for d in scan.get("deploy") or [] if d.get("label")]
    ci = [f for c in scan.get("ci") or [] for f in (c.get("files") or [])][:6]
    lines = ["# Deploying", "", "## Targets", ""]
    lines += [f"- {d['label']}: declared in {', '.join((d.get('paths') or [])[:2]) or d.get('folder') or '?'}"
              for d in targets] or ["- <where it runs>"]
    lines += ["", "## How it ships", ""] + ([f"- CI: {f}" for f in ci] or ["- <the CI workflow that deploys it>"])
    lines += ["", "## Steps", "", "1. <build>", "2. <deploy>", "3. <check it is up>", "", "## Rolling back", "",
              "<how to go back to the last good version>", ""]
    return {"path": "DEPLOY.md", "text": "\n".join(lines)}


def _criteria(gap: dict[str, Any]) -> dict[str, str]:
    snippet = {code: {"acceptance_criteria": ["Given <a starting state>, when <the person acts>, then <what they see>"]}
               for code in (gap.get("evidence") or [])[:EVIDENCE_SHOWN]}
    paths = gap.get("paths") or []
    return {"path": (paths[0] if paths else "the item's own record"), "text": "Add to each item's record:\n"
            + json.dumps(snippet, indent=2) + "\n"}


def _tasks() -> dict[str, str]:
    return {"path": "TASKS.md", "text": "# Tasks\n\n| Code | Title | Status | Owner |\n|---|---|---|---|\n"
            "| T-1 | <the first piece of work> | todo | <person> |\n\n- [ ] T-2 <the next one> (owner: <person>)\n"}


def _sessions() -> dict[str, str]:
    return {"path": "CLAUDE.md", "text": "# Working here\n\nKeep a to-do list (TodoWrite) while you work, and end each "
            "session with the next steps under a 'Next' heading in your memory note.\n"}


EVIDENCE_SHOWN = 20
STARTERS = {"owners": lambda g, s: _codeowners(s), "decisions": lambda g, s: _decisions(),
            "deploy": lambda g, s: _deploy(s), "deploy_doc": lambda g, s: _deploy(s),
            "criteria": lambda g, s: _criteria(g), "work": lambda g, s: _tasks(),
            "sessions": lambda g, s: _sessions(), "session_work": lambda g, s: _sessions()}
ASKS = {"criteria": "add acceptance criteria", "owners": "how do I add owners?",
        "decisions": "how do I add a decisions log?", "deploy": "how do I add a deploy doc?",
        "deploy_doc": "how do I add a deploy doc?", "work": "how do I add a task list?"}


def fix(gap: dict[str, Any], scan: dict[str, Any]) -> dict[str, Any]:
    """``{starter, change, ask}`` for one gap; a gap with no starter (no folder) has only the ask."""
    build = STARTERS.get(str(gap.get("key")))
    starter = build(gap, scan) if build else None
    ev = gap.get("evidence") or []
    change = (f"Add {gap['what'].removeprefix('no ')}: {gap.get('how') or ''}".rstrip(": ") + "."
              + (f" Evidence: {', '.join(str(e) for e in ev[:10])}." if ev else "")
              + (f" Start from {starter['path']}." if starter else ""))
    return {"starter": starter, "change": change[:600],
            "ask": ASKS.get(str(gap.get("key")), f"what is missing: {gap['what']}")}


__all__ = ["STARTERS", "fix"]
