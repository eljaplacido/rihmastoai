"""The tables of what each agent knows (FR-CTX2-AC-1, kernel/context_reach.py): the kinds of project knowledge, how a
context pack's part is classified into them, and which kinds each pack needs.

- ``KINDS``: thirteen kinds of knowledge a project holds, each with its plain label;
- ``SOURCE_KIND``: an ordered table over a part's ``source`` string (kernel/context_parts.py ``part``), the first
  match wins. Its kinds may be several (the brief carries the goal, the answers and the decisions), or none: the
  part is the code's own instructions, catalogue or facts. ``classify`` returns None for a source no rule names,
  and tests/test_context_reach.py fails on it, so a new part must be classified here;
- ``SNAPSHOT_KIND``: Ask Rihma's snapshot is one part; the keys it carries say which kinds reach the assistant;
- ``COMPRESSED_KIND``: a pack's ``compressed`` entries by what they name: a kind given but cut;
- ``NEEDS``: pack x kind: ``needed`` (held but not given is a gap), ``tool`` (the MCP tools answer it on request)
  or not needed (never a gap).

Tables only; nothing here reads a file.
"""

from __future__ import annotations

import re

KINDS: tuple[tuple[str, str], ...] = (
    ("goal", "Goal and request"), ("code", "Code"), ("conventions", "Rules for AI tools"),
    ("own_plans", "Own plans and requirements"), ("spec", "Spec and criteria"), ("tasks", "Tasks"),
    ("decisions", "Decisions"), ("questions", "Questions and assumptions"), ("structure", "Repository structure"),
    ("findings", "Assessment findings"), ("checks", "Checks and test results"), ("integrations", "Integrations"),
    ("incidents", "Incidents"))
LABEL = dict(KINDS)
KIND_IDS = tuple(k for k, _ in KINDS)

# Ordered: the first rule whose pattern is found in a part's source names its kinds; () is the code's own words.
SOURCE_KIND: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = tuple((re.compile(p), k) for p, k in (
    (r"agent_context|repo\.git at the base|kernel/ide\.py", ("conventions",)),
    (r"^kernel/assistant_snapshot\.py", ()),            # its kinds are read from what it carries (SNAPSHOT_KIND)
    (r"^kernel/integration_decl", ()),                  # how any integration is declared, not this project's
    (r"^kernel/copilot\.py facts", ("goal", "integrations")),   # title, stage, next step, declared integrations
    (r"^(kernel|mcp|cockpit)/|^project\.json(, kernel/|$)|^the code$|^the person chip$|^the stated test command",
     ()),
    (r"native_read|native_sources", ("own_plans",)),
    (r"canon/decisions", ("decisions",)),
    (r"canon/brief", ("goal", "questions", "decisions")),
    (r"canon/questions|canon/assumptions|^canon$", ("questions",)),
    (r"checkplan\.json", ("spec",)),
    (r"spec\.json", ("spec", "integrations")),
    (r"contract\.json(, project\.json)?, the product's main", ("tasks", "code")),
    (r"contract\.json|tasks\.json", ("tasks", "spec")),
    (r"material\.json|inventory|repo\.git", ("code",)),
    (r"the gate, the checks", ("checks", "findings", "structure")),
    (r"the last gate|checks/", ("checks",)),
    (r"source\.json|inputs\.json|outputs\.json|canon/goal|change card|^the person$|^the person's reason$|"
     r"^the coding agent$|the message's refs", ("goal",)),
    (r"alignment|structure", ("structure",)),
    (r"assessment", ("findings",)),
    (r"integration", ("integrations",)),
    (r"heal|incident", ("incidents",)),
))

# What Ask Rihma's snapshot carries, by its project keys (kernel/assistant_snapshot.py, kernel/assistant_live.py).
SNAPSHOT_KIND: dict[str, str] = {
    "open_questions": "questions", "assumptions": "questions", "decided_cards": "decisions", "tasks": "tasks",
    "native_sources": "own_plans", "assessment_findings": "findings", "recent_commits": "code",
    "evidence": "checks", "blocked_tasks": "tasks"}
SNAPSHOT_TOP: dict[str, str] = {"heal": "incidents"}

# A pack's compressed entries ("the request", "the folder's material", "the criteria, questions and plan" ...).
COMPRESSED_KIND: tuple[tuple[re.Pattern[str], str], ...] = tuple((re.compile(p, re.I), k) for p, k in (
    (r"\brequest\b", "goal"), (r"material", "code"), (r"requirement|criteria", "spec"),
    (r"question|assumption", "questions"), (r"\band plan\b|\btasks?\b", "tasks"), (r"decided|decision", "decisions"),
    (r"native|own plans", "own_plans"), (r"assessment|finding", "findings"), (r"incident|heal", "incidents"),
    (r"recent_commits", "code")))

NEEDED, TOOL = "needed", "tool"
_N = NEEDED


def _row(*needed: str, tool: tuple[str, ...] = ()) -> dict[str, str]:
    return {k: _N for k in needed} | dict.fromkeys(tool, TOOL)


# Which kinds each pack needs to do its work well; the rest it does not need (never a gap).
NEEDS: dict[str, dict[str, str]] = {
    "intake": _row("goal", "conventions", "own_plans", "questions"),
    "spec": _row("goal", "own_plans", "questions", "decisions", "integrations"),
    "holdout_author": _row("spec"),
    "builder": _row("tasks", "spec", "code", "conventions", "own_plans", "checks"),
    "verifier": _row("tasks", "spec"),
    "assistant": _row("goal", "tasks", "decisions", "questions", "own_plans", "findings", "checks", "incidents"),
    "goal": _row("goal", "integrations"),
    "channel": _row("tasks", "spec"),
    "handoff": _row("goal", "spec", "tasks", "questions", "own_plans", "conventions", "checks", "findings"),
    "mcp": _row(tool=KIND_IDS),
}


def classify(source: str) -> tuple[str, ...] | None:
    """The kinds a part's source names: a tuple (empty for the code's own words), or None when no rule names it."""
    s = str(source or "").strip()
    for pattern, kinds in SOURCE_KIND:
        if pattern.search(s):
            return kinds
    return None


def snapshot_kinds(content: str) -> set[str]:
    """The kinds Ask Rihma's snapshot part carries: its project keys that hold something."""
    import json

    text = str(content or "")
    at = text.find("{")
    try:
        snap = json.loads(text[at:]) if at >= 0 else {}
    except ValueError:
        return set()
    out = {k for key, k in SNAPSHOT_TOP.items() if snap.get(key)}
    proj = snap.get("project") if isinstance(snap, dict) else None
    if isinstance(proj, dict):
        out |= {k for key, k in SNAPSHOT_KIND.items() if proj.get(key)}
        if proj.get("id"):
            out.add("goal")         # the project's title, stage and what is happening now
    return out


def compressed_kinds(entries: list[dict[str, str]]) -> set[str]:
    """The kinds a pack's compressed entries name."""
    out: set[str] = set()
    for e in entries or []:
        what = str(e.get("what") or "")
        out |= {k for pattern, k in COMPRESSED_KIND if pattern.search(what)}
    return out


__all__ = ["COMPRESSED_KIND", "KINDS", "KIND_IDS", "LABEL", "NEEDED", "NEEDS", "SNAPSHOT_KIND", "SOURCE_KIND",
           "TOOL", "classify", "compressed_kinds", "snapshot_kinds"]
