"""What else a project's folder says about how its work is organised (FR-STA1), beside its items and epics
(kernel/work_structures.py): its owners, its decisions and hand-overs, its contracts, its coding agents' skills,
hooks and rules, a board it keeps outside git, a run's checkpoint, and its delivery documents.

Read by rule from the folder (or Rihmasto's mirror of it), each with the file and line it was read from. Nothing is
written anywhere; a file that cannot be read gives nothing, never a guess.
"""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from typing import Any

from kernel import agent_workflow, pr_links, work_ownership
from kernel.origin_files import Tree
from kernel.work_structures import MAX_FILES_READ, Source, _is_file, _text, _words

URL = re.compile(r"https?://[^\s)>\]\"'`]+")
TRACKERS = (("claude.ai/", "a Claude artifact"), ("atlassian.net", "Jira"), ("linear.app", "Linear"),
            ("trello.com", "Trello"), ("github.com/orgs/", "a GitHub project"), ("/projects/", "a GitHub project"),
            ("notion.so", "Notion"), ("notion.site", "Notion"), ("asana.com", "Asana"), ("monday.com", "monday"))
COLLECTION_WORDS = ("epic", "item", "card", "lane", "update", "question", "story", "sprint", "backlog", "board")
DOC_FILES = {"readme": "README", "deploy": "DEPLOY", "deployment": "DEPLOY", "architecture": "ARCHITECTURE",
             "config": "CONFIG", "qa": "QA", "changelog": "CHANGELOG", "handover": "HANDOVER", "sync": "SYNC",
             "contributing": "CONTRIBUTING", "security": "SECURITY", "runbook": "RUNBOOK", "release": "RELEASE",
             "releasing": "RELEASE", "operations": "OPERATIONS"}   # delivery documents (FR-OBD1-AC-7)
SKILL_DIRS = (".claude/skills", ".cursor/skills", ".agents/skills", "skills")


# -- the agent's workflow, documents (owners, decisions and contracts: kernel/work_ownership.py) -----------------

def _skills(root: Source) -> list[dict[str, str]]:
    if isinstance(root, Tree):
        return []                      # a mirror lists no hidden folders: its skills are read from a folder only
    out: list[dict[str, str]] = []
    for d in SKILL_DIRS:
        base = root / d
        try:
            kids = sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
        except OSError:
            kids = []
        out.extend({"name": p.name, "path": f"{d}/{p.name}/SKILL.md"} for p in kids if (p / "SKILL.md").is_file())
    return out[:60]


def _hooks(root: Source) -> list[str]:
    for rel in (".claude/settings.json", ".claude/settings.local.json"):
        try:
            doc = json.loads(_text(root, rel, 256 * 1024) or "null")
        except ValueError:
            continue
        hooks = doc.get("hooks") if isinstance(doc, dict) else None
        if isinstance(hooks, dict) and hooks:
            return sorted(str(k) for k in hooks)
    return []


def _agent(root: Source, files: list[str]) -> dict[str, Any]:
    """Skills, hooks and rules files, and its evals, tools, PR template and branch rule (kernel/agent_workflow.py)."""
    rules = [n for n in ("CLAUDE.md", "AGENTS.md", ".cursorrules", "GEMINI.md") if _is_file(root, n, files)]
    return {"skills": _skills(root), "hooks": _hooks(root), "rules": rules} | agent_workflow.read(root, files)


def _prs(root: Source) -> dict[str, Any] | None:
    """A git folder's pull requests (kernel/pr_links.py); none read from a mirror or a folder inside another."""
    return None if isinstance(root, Tree) or not (root / ".git").exists() else pr_links.read(root)


def _tracker(url: str) -> str | None:
    low = url.lower()
    name = next((n for needle, n in TRACKERS if needle in low), None)
    return None if name == "a GitHub project" and "github.com" not in low else name


def _board_links(rel: str, text: str, seen: set[str]) -> list[dict[str, Any]]:
    low = text.lower()
    cols = sorted({w for w in COLLECTION_WORDS if re.search(rf"\b{w}s?\b", low)})
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        for url in URL.findall(line):
            url = url.rstrip(".,;:")
            tracker = _tracker(url)
            if tracker and url not in seen:
                seen.add(url)
                out.append({"url": url, "tracker": tracker, "path": rel, "line": i, "collections": cols,
                            "model": __import__("kernel.board_model", fromlist=["read"]).read(text)})   # STA1-AC-18
    return out


def _boards(root: Source, files: list[str], skills: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Trackers the project names with the collections they keep: a board kept outside git."""
    docs = [f for f in files if f.lower().endswith(".md") and (f.count("/") == 0 or f.lower().startswith(("docs/",
                                                                                                         ".claude/")))]
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for rel in ([s["path"] for s in skills] + docs)[:MAX_FILES_READ]:
        text = _text(root, rel, 128 * 1024)
        if any(w in text.lower() for w in ("board", "backlog", "kanban", "tracker", "epics")):
            out += _board_links(rel, text, seen)
    return out[:10]


def _phase(key: Any, ph: dict[str, Any]) -> dict[str, str]:
    return {"id": str(ph.get("id") or key), "status": _words(ph.get("status"), 30),
            "decision": _words(ph.get("decision") or ph.get("verdict"), 40),
            "name": _words(ph.get("name") or ph.get("title"), 80)}


def _checkpoint(root: Source, files: list[str]) -> dict[str, Any] | None:
    """A run's checkpoint (pipeline/checkpoint.json): its phases with their status and decision."""
    rel = next((f for f in files if f.lower().endswith("pipeline/checkpoint.json") or f.lower() == "checkpoint.json"),
               None)
    try:
        doc = json.loads(_text(root, rel) or "null") if rel else None
    except ValueError:
        doc = None
    phases = doc.get("phases") if isinstance(doc, dict) else None
    pairs = phases.items() if isinstance(phases, dict) else enumerate(phases if isinstance(phases, list) else [])
    rows = [_phase(k, ph) for k, ph in pairs if isinstance(ph, dict)]
    return {"path": rel, "phases": rows[:30]} if rows else None


def _docs(files: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for f in files:
        if f.count("/") > 1:
            continue
        stem = PurePosixPath(f).stem.lower()
        if PurePosixPath(f).suffix.lower() in (".md", ".rst", ".txt", "") and stem in DOC_FILES:
            out.setdefault(DOC_FILES[stem], f)
    return out


def read(root: Source, files: list[str]) -> dict[str, Any]:
    """Every signal of one folder (or mirror): owners, decisions, contracts (kernel/work_ownership.py), agent, its
    pull requests, boards, checkpoint, documents."""
    agent, prs = _agent(root, files), _prs(root)
    agent["prs_read"] = {k: v for k, v in prs.items() if k != "prs"} if prs else None
    return {"owners": work_ownership.owners(root, files), "decisions": work_ownership.decisions(root, files),
            "contracts": work_ownership.contracts(root, files), "agent": agent, "prs": (prs or {}).get("prs") or [],
            "boards": _boards(root, files, agent["skills"]), "checkpoint": _checkpoint(root, files),
            "docs": _docs(files)}


__all__ = ["read"]
