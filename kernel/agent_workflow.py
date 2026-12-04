"""How a project's coding agents are set to work, beyond their skills, hooks and rules (FR-STA1-AC-21).

Read by rule from one folder (or Rihmasto's mirror of it), each with its file; nothing runs and nothing is written:

- ``evals``: the eval sets the agents are judged by: a golden set (golden.yaml, golden/*.jsonl, *.golden.json), a
  promptfoo configuration, or an eval suite (evals/, *.eval.yaml), each ``{path, kind, cases}`` where ``cases``
  counts a YAML list's items or a JSON array's length when it can be read, else None;
- ``tools``: the tools the agents are given (tools.yaml/json, .claude/tools, an agent tool registry), each
  ``{path, count}``;
- ``pr_template``: the pull request template with its headings and checklist lines (the first 20);
- ``branch_rule``: the branch convention that carries an item code (``s1-22-login``), when CLAUDE.md or AGENTS.md
  says one or the branches show one.
"""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from typing import Any

from kernel.work_structures import Source, _is_file, _text

GOLDEN = re.compile(r"(^|/)golden[\w.-]*\.(ya?ml|jsonl?)$|\.golden\.(ya?ml|jsonl?)$|(^|/)golden(sets?)?/[\w.-]+\."
                    r"(ya?ml|jsonl?)$", re.I)
PROMPTFOO = re.compile(r"(^|/)promptfoo(config)?[\w.-]*\.(ya?ml|json|js)$", re.I)
SUITE = re.compile(r"(^|/)evals?/[\w./-]+\.(ya?ml|jsonl?)$|\.evals?\.(ya?ml|jsonl?)$", re.I)
TOOLS = re.compile(r"(^|/)(agent[-_])?tools\.(ya?ml|json)$|(^|/)\.claude/tools/[\w.-]+$|(^|/)tool[-_]registry\.(ya?ml|"
                   r"json)$", re.I)
TEMPLATES = (".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md", "docs/pull_request_template.md",
             "pull_request_template.md", ".gitlab/merge_request_templates/default.md")
BRANCH_SAID = re.compile(r"branch(?:es)?\b[^\n]{0,80}?(?:item code|story code|task code|ticket|issue (?:key|number)|"
                         r"[A-Z]{1,6}-\d+|<code>|\{code\})", re.I)
MAX_EVALS = 30


def _cases(text: str, rel: str) -> int | None:
    low = rel.lower()
    if low.endswith(".jsonl"):
        return sum(1 for ln in text.splitlines() if ln.strip().startswith("{"))
    if low.endswith(".json"):
        try:
            doc = json.loads(text)
        except ValueError:
            return None
        rows = doc if isinstance(doc, list) else next((v for v in (doc or {}).values() if isinstance(v, list)), None) \
            if isinstance(doc, dict) else None
        return len(rows) if isinstance(rows, list) else None
    items = re.findall(r"^(?:-|\s{2}-)\s+\S", text, re.M)
    return len(items) or None


def evals(root: Source, files: list[str]) -> list[dict[str, Any]]:
    out = []
    for f in files:
        kind = "golden" if GOLDEN.search(f) else "promptfoo" if PROMPTFOO.search(f) else "eval-suite" \
            if SUITE.search(f) else None
        if kind and "node_modules/" not in f:
            out.append({"path": f, "kind": kind, "cases": _cases(_text(root, f, 512 * 1024), f)})
            if len(out) >= MAX_EVALS:
                break
    return out


def tools(root: Source, files: list[str]) -> list[dict[str, Any]]:
    out = []
    for f in [x for x in files if TOOLS.search(x)][:20]:
        text = _text(root, f, 256 * 1024)
        count: int | None = None
        try:
            doc = json.loads(text) if f.lower().endswith(".json") else None
            rows = doc.get("tools") if isinstance(doc, dict) else doc
            count = len(rows) if isinstance(rows, (list, dict)) else None
        except ValueError:
            count = None
        if count is None and not f.lower().endswith(".json"):
            count = len(re.findall(r"^\s*-\s+name\s*:", text, re.M)) or None
        out.append({"path": f, "count": count})
    return out


def pr_template(root: Source, files: list[str]) -> dict[str, Any] | None:
    rel = next((f for f in TEMPLATES if _is_file(root, f, files)), None)
    if rel is None:
        return None
    lines = [ln.strip() for ln in _text(root, rel, 64 * 1024).splitlines()
             if ln.lstrip().startswith(("#", "- [", "* [")) and ln.strip(" #")]
    return {"path": rel, "lines": lines[:20]}


def branch_rule(root: Source, files: list[str], codes: dict[str, list[str]] | None = None) -> dict[str, Any] | None:
    for rel in ("CLAUDE.md", "AGENTS.md", "CONTRIBUTING.md", ".github/CONTRIBUTING.md"):
        if not _is_file(root, rel, files):
            continue
        for i, ln in enumerate(_text(root, rel, 128 * 1024).splitlines(), 1):
            if BRANCH_SAID.search(ln):
                return {"said": ln.strip()[:200], "path": rel, "line": i}
    if codes:
        some = next(iter(codes.values()))[0]
        return {"said": f"{len(codes)} item code(s) carried by branch names, such as {some}", "path": None,
                "line": None}
    return None


def read(root: Source, files: list[str]) -> dict[str, Any]:
    """The evals, tools, PR template and branch rule of one folder."""
    return {"evals": evals(root, files), "tools": tools(root, files), "pr_template": pr_template(root, files),
            "branch_rule": branch_rule(root, files)}


def said(agent: dict[str, Any]) -> list[str]:
    """One line per part of an agent's workflow, for the status card and Ask Rihma."""
    ev, tl, tpl = agent.get("evals") or [], agent.get("tools") or [], agent.get("pr_template")
    out = [f"evals: {', '.join(e['path'] for e in ev[:4])}" if ev else "no eval set (golden set, promptfoo, evals/)"]
    out.append(f"tools: {', '.join(t['path'] for t in tl[:4])}" if tl else "no tools file")
    if tpl:
        out.append(f"PR template {PurePosixPath(tpl['path']).name}: {len(tpl.get('lines') or [])} headings and checks")
    return out


__all__ = ["branch_rule", "evals", "pr_template", "read", "said", "tools"]
