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

from kernel.origin_files import Tree
from kernel.work_structures import MAX_FILES_READ, Source, _is_file, _line_of, _text, _words

DECISION = re.compile(r"\b(D-(?:[A-Z]{1,6}-)?\d{2,4}|ADR-\d{1,4})\b")
URL = re.compile(r"https?://[^\s)>\]\"'`]+")
TRACKERS = (("claude.ai/", "a Claude artifact"), ("atlassian.net", "Jira"), ("linear.app", "Linear"),
            ("trello.com", "Trello"), ("github.com/orgs/", "a GitHub project"), ("/projects/", "a GitHub project"),
            ("notion.so", "Notion"), ("notion.site", "Notion"), ("asana.com", "Asana"), ("monday.com", "monday"))
COLLECTION_WORDS = ("epic", "item", "card", "lane", "update", "question", "story", "sprint", "backlog", "board")
DOC_FILES = {"readme": "README", "deploy": "DEPLOY", "deployment": "DEPLOY", "architecture": "ARCHITECTURE",
             "config": "CONFIG", "qa": "QA", "changelog": "CHANGELOG", "handover": "HANDOVER", "sync": "SYNC",
             "contributing": "CONTRIBUTING", "security": "SECURITY"}
SKILL_DIRS = (".claude/skills", ".cursor/skills", ".agents/skills", "skills")


# -- owners, decisions, contracts, the agent's workflow, documents ---------------------------------------------

def _owners(root: Source, files: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"codeowners": None, "team_folders": []}
    for rel in ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS", ".gitlab/CODEOWNERS"):
        text = _text(root, rel, 256 * 1024)
        if text:
            rules = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
            owners = sorted({w for ln in rules for w in ln.split()[1:] if w.startswith("@") or "@" in w})
            out["codeowners"] = {"path": rel, "rules": len(rules), "owners": owners[:30]}
            break
    team = sorted({f.split("/")[2] for f in files if f.lower().startswith("docs/team/") and f.count("/") >= 3})
    out["team_folders"] = team[:30]
    return out


# Hand-over notes: any .md under a handover(s)/ or handoff(s)/ folder, and a HANDOVER*.md or HANDOFF*.md file at the
# root or anywhere else (FR-SRC2 finds root-level handoff notes; sweep SW-board-2).
HANDOVER = re.compile(r"(^|/)hand(over|off)s?/|(^|/)hand[-_]?(over|off)[\w.-]*\.md$")


def _decisions(root: Source, files: list[str]) -> dict[str, Any]:
    logs = [f for f in files if re.search(r"(^|/)(decisions?|adr|adrs)(/|\.md$|-log\.md$)", f.lower())
            or PurePosixPath(f).name.lower() in ("decisions.md", "decision-log.md", "decision_log.md")]
    ids: set[str] = set()
    first: dict[str, Any] | None = None
    for rel in logs[:MAX_FILES_READ]:
        text = _text(root, rel, 256 * 1024)
        got = DECISION.findall(text)
        ids.update(got)
        if got and first is None:
            first = {"path": rel, "line": _line_of(text, got[0])}
    handovers = sorted((f for f in files if HANDOVER.search(f.lower()) and f.lower().endswith(".md")
                        and "template" not in f.lower()), reverse=True)
    return {"ids": len(ids), "files": logs[:20], "first": first, "handovers": handovers[:10],
            "handover_count": len(handovers)}


def _contracts(files: list[str]) -> list[str]:
    names = {"contracts.md", "contract-registry.md", "contract.json"}
    return [f for f in files if PurePosixPath(f).name.lower() in names
            or re.search(r"(^|/)contracts?/registry\.(toml|ya?ml|json)$", f.lower())][:20]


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
    rules = [n for n in ("CLAUDE.md", "AGENTS.md", ".cursorrules", "GEMINI.md") if _is_file(root, n, files)]
    template = next((f for f in (".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md",
                                 "docs/pull_request_template.md") if _is_file(root, f, files)), None)
    return {"skills": _skills(root), "hooks": _hooks(root), "rules": rules, "pr_template": template}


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
                out.append({"url": url, "tracker": tracker, "path": rel, "line": i, "collections": cols})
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
    """Every signal of one folder (or mirror): owners, decisions, contracts, agent, boards, checkpoint, documents."""
    agent = _agent(root, files)
    return {"owners": _owners(root, files), "decisions": _decisions(root, files), "contracts": _contracts(files),
            "agent": agent, "boards": _boards(root, files, agent["skills"]), "checkpoint": _checkpoint(root, files),
            "docs": _docs(files)}


__all__ = ["read"]
