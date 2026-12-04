"""Data and context's AI tool conventions row (kernel/data_sources.py, FR-DAT1): what a project's code tells its
coding agents, counted as the AI tools view counts it (kernel/agent_rules_view.py), so the two never disagree.

The main folder's agent context is the one recorded when it was read (``material.json`` or ``agent_context.json``),
without a sample project's own files (kernel/agent_context.py ``sample_of``); each part's files are read as the AI
tools view reads them (kernel/agent_rules.py ``part_sources``: git, read-only, kept a minute).
"""

from __future__ import annotations

from typing import Any

from kernel.data_sources import _last, _mtime, _n


def conventions(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    """The AI tool conventions row: the main folder's recorded agent context and its parts' files."""
    doc = _recorded(project, ctx)
    parts = _part_rules(project)
    if not isinstance(doc, dict) and not parts:
        return {"present": False, "file": "agent_context.json", "detail": "no instructions for AI tools were found"}
    n = _own_counts(doc if isinstance(doc, dict) else {})
    seq, at = _last(ctx["idx"], ("agent_context_read", "material_scanned", "adopted"))
    found = bool(n["instructions"] or n["stated"] or n["skills"])
    said = (f"{_n(n['instructions'], 'instruction file')}, {_n(n['stated'], 'stated command')}, "
            f"{_n(n['skills'], 'skill')}, {_n(n['mcp'], 'tool server')}" if found else
            "its main folder holds no instructions for AI tools" if parts else
            "the code holds no instructions for AI tools (no AGENTS.md, CLAUDE.md, rules or skills)")
    return {"present": found or bool(parts), "file": "agent_context.json",
            "at": at or _mtime(project.path("agent_context.json")), "seq": seq, "taken_once": True,
            "detail": said + ("; in its parts: " + ", ".join(f"{s['label']} {_n(k, 'file')}" for s, k in parts)
                              if parts else "")}


def _recorded(project: Any, ctx: dict[str, Any]) -> Any:
    """The agent context last recorded: agent_context.json when its rules were recorded (``agent_context_read``) after
    the folder map was scanned, else the folder map's own (FR-DAT2-AC-1: a re-record changes the counts shown)."""
    mp = project.read("material.json", None) or {}
    own = project.read("agent_context.json", None)
    recorded = ctx["idx"].get("agent_context_read", (-1, None))[0]
    scanned = ctx["idx"].get("material_scanned", (-1, None))[0]
    if isinstance(own, dict) and recorded > scanned:
        return own
    return mp.get("agent_context") if isinstance(mp.get("agent_context"), dict) else own


def _own_counts(doc: dict[str, Any]) -> dict[str, int]:
    """What a recorded agent context holds, without a sample project's own files (kernel/agent_context.py
    ``sample_of``), so a record taken before that rule counts as the AI tools view does now."""
    from kernel.agent_context import sample_of

    def own(e: Any) -> bool:
        return isinstance(e, dict) and not sample_of(str(e.get("path") or e.get("file") or ""))
    return {k: sum(1 for e in doc.get(k) or [] if own(e)) for k in ("instructions", "stated", "skills", "mcp")}


def _part_rules(project: Any) -> list[tuple[dict[str, Any], int]]:
    """Each part that holds files for coding agents, with how many, read as its AI tools view reads them (kernel/
    agent_rules.py, kept a minute), so this row and that view count the same files."""
    from kernel import agent_rules, project_parts

    if not project_parts.parts(project):
        return []
    rows = [(s, sum((s.get("counts") or {}).values())) for s in agent_rules.part_sources(project) if s["read"]]
    return [(s, k) for s, k in rows if k]


__all__ = ["conventions"]
