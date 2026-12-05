"""Ask Rihma about every agent across every project (FR-SWV1-AC-8), by rule from kernel/swarm_across.py.

Asked with no project open, or saying across, every or all projects:

- "what are my agents doing across projects?": each project's sentence and the lanes that need you or work now;
  when agents somewhere cannot hear a nudge, Connect it across projects is proposed (``apply_fixes``, as the Agent
  activity grid's Connect all);
- "which coding session costs the most?", "cost per lane this week": the lanes by measured cost, the ones not
  measured counted
  beside with why (never $0);
- "which projects have agents waiting on me?": each project with lanes waiting or stuck, and the lanes.

Take me there opens Agent activity (``#/agents``) with the filters in the query (control swarm_across).
"""

from __future__ import annotations

import re
from typing import Any

ACROSS = re.compile(r"\b(?:across|every|all|each)(?: of)?(?: my| the| our)? projects?\b|\bwhich projects?\b", re.I)
DOING = re.compile(r"\bwhat (?:are|is) (?:my|the|our|all)? ?(?:coding )?agents? (?:doing|working on|up to)\b", re.I)
COST = re.compile(r"\bwhich (?:coding )?(?:agent|session|lane) costs? (?:the )?most\b|"
                  r"\bmost expensive (?:coding )?(?:agent|session|lane)\b|\bcost per (?:agent|session|lane)\b", re.I)
WAITING = re.compile(r"\bwhich projects? (?:have|has) agents? waiting on me\b|\bagents? waiting on me\b", re.I)
WEEK = re.compile(r"\bweek\b|\b7 ?d(?:ays)?\b", re.I)
MONTH = re.compile(r"\bmonth\b|\b30 ?d(?:ays)?\b", re.I)


def _out(text: str, query: str, propose: list | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": "#/agents" + (f"?{query}" if query else ""),
                                         "control": "swarm_across"},
            "propose": propose or [], "dropped": [], "sources": ["the agent swarm across projects"], "by": "rule",
            "matches": ["swarm", "swarm_across"]}


def _window(q: str) -> str:
    return "30d" if MONTH.search(q) else "7d" if WEEK.search(q) else "24h"


def _usd(r: dict[str, Any]) -> str:
    c = r.get("cost") or {}
    return f"${float(c.get('usd') or 0):.2f}" if c.get("measured") else "not measured"


def doing(factory: Any, persona: str, window: str) -> dict[str, Any]:
    from kernel import swarm_across, swarm_chat_more

    a = swarm_across.across(factory, window)
    lines = [a["said"]]
    for r in [x for x in a["lanes"] if x["state"] in ("waiting", "stuck", "active")][:8]:
        lines.append(f"- {r['project_title']}: {r['label']} is {r['state']}" + (f" on \"{str(r['title'])[:60]}\""
                                                                             if r.get("title") else "") + ".")
    deaf = [r for r in a["lanes"] if (r.get("reach") or {}).get("level") in ("copy_only",)]
    props = swarm_chat_more.connect_all(factory, persona)["propose"] if deaf else []
    if props:
        lines.append(f"{len(deaf)} agent lane(s) cannot hear a nudge: Connect it across projects is proposed below, "
                     "signed once.")
    return _out("\n".join(lines), f"window={window}", props)


def cost(factory: Any, window: str) -> dict[str, Any]:
    from kernel import swarm_across

    a = swarm_across.across(factory, window)
    priced = sorted((r for r in a["lanes"] if (r.get("cost") or {}).get("measured") and r["band"] != "pipelines"),
                    key=lambda r: -float(r["cost"]["usd"] or 0))
    lines = [f"What the agents cost in the last {window} across projects: ${a['totals']['usd']:.2f} measured."]
    lines += [f"- {r['project_title']}: {r['label']} {_usd(r)}" for r in priced[:6]]
    unmeasured = [r for r in a["lanes"] if r.get("cost") and not r["cost"].get("measured") and r["band"] != "pipelines"]
    if unmeasured:
        lines.append(f"{len(unmeasured)} lane(s) not measured, never counted as $0; "
                     f"for example {unmeasured[0]['label']}"
                     f": {unmeasured[0]['cost'].get('why')}.")
    return _out("\n".join(lines), f"window={window}")


def waiting(factory: Any) -> dict[str, Any]:
    from kernel import swarm_across

    a = swarm_across.across(factory, "24h")
    need = [r for r in a["lanes"] if r["state"] in ("waiting", "stuck")]
    if not need:
        return _out("No agent waits on you on any project now.", "state=waiting")
    by: dict[str, list[str]] = {}
    for r in need:
        by.setdefault(r["project_title"], []).append(f"{r['label']} ({r['state']})")
    lines = [f"{len(by)} project(s) have agents waiting on you:"] + [f"- {p}: {', '.join(v)}" for p, v in by.items()]
    return _out("\n".join(lines), "state=waiting")


def answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Across projects: asked with no project open, or saying across, every or all projects."""
    if not q or (project is not None and not ACROSS.search(q)):
        return None
    if WAITING.search(q):
        return waiting(factory)
    if COST.search(q):
        return cost(factory, _window(q))
    if DOING.search(q):
        return doing(factory, persona, _window(q))
    return None


__all__ = ["answer", "cost", "doing", "waiting"]
