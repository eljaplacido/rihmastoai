"""Ask Rihma about the coding agents' context and who did what (FR-AGR1, UI and chat parity).

By rule, from the area's own read model (kernel/agent_rules_view.py, kernel/who_did.py), no model needed:

- "which agents read which rules?", "what rules does Cursor get here?", "does Claude Code have the project's
  rules?", "why is Cursor working blind here?": the project's rules per agent (the agent the question names first,
  with why), what is missing, and Rihma's fix proposed (``apply_fixes``), with Take me there on the AI tools view;
- "which projects lack agent rules?", "agent context across projects", "do my agents follow the same rules on every
  project?": every project's state, those without a record, without any rule file or with an agent that reads
  nothing named, the fixes proposed for all of them at once;
- "do the agents' rules drift?", "are the agent rules in sync?": each disagreement with its files, and the fix, or
  where the change already handed to an agent stands;
- on a project Rihmasto builds itself, each of these says so (its agents get context packs) instead of a fix;
- "record the agent rules": the ``record_agent_rules`` operation proposed, signed on Confirm;
- "who did what here?", "who worked on this project this week?": people and agents with what each did, the
  busiest first, Take me there on Who acted where every row opens its records.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import devask  # "what did the agents do since yesterday?" is the development trace's (FR-DEV1)
from kernel.insights.lines import count as plural

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "record_agent_rules": ("Record the rules the coding agents read", "POST", "/api/projects/{pid}/agent-rules/record",
                           (), (), "agent_rules_record"),
}
_AGENT = r"(?:coding )?(?:agents?|claude(?: code)?|cursor|codex|copilot|gemini|opencode)"
RULES = re.compile(r"\bwhich (?:coding )?agents? reads? (?:which|what) rules\b|"
                   r"\bwhat (?:rules|instructions|context) (?:do(?:es)?|did) (?:my |the |our )?" + _AGENT +
                   r" (?:get|read|follow|see|have)\b|\b(?:agents?'?|agent) (?:rules|instructions|context) (?:here|"
                   r"of this|for this|now)\b|\bdo(?:es)? (?:my |the )?" + _AGENT + r" (?:have|get|read|see) (?:the |"
                   r"its |our )?(?:project'?s? )?(?:rules|instructions)\b|\bagenttien säännöt\b|"
                   r"\bwhy\b.{0,30}" + _AGENT +
                   r".{0,30}\b(?:blind|no rules?|without (?:the |any )?rules|reads? (?:no|none))\b", re.I)
ACROSS = re.compile(r"\b(?:which|what) projects? (?:lack|lacks|have no|has no|are missing|is missing|miss)\b.{0,20}"
                    r"\b(?:agent|agents'?)\b.{0,12}\b(?:rules|context|instructions)\b|\bagent (?:rules|context) "
                    r"(?:across|in every|for every|for all)\b|\bagents?\b.{0,40}\b(?:same|consistent) (?:rules|"
                    r"instructions)\b.{0,30}\b(?:every|all|each) projects?\b|\b(?:agents?'? )?(?:rules|instructions)\b"
                    r".{0,30}\bacross (?:my |all |the )?projects\b", re.I)
DRIFT = re.compile(r"\b(?:do|are|did)\b.{0,25}\b(?:agents?'? )?rules\b.{0,15}\b(?:drift\w*|disagree\w*|agree|"
                   r"in sync|consistent|conflict\w*)\b|\b(?:agent )?rules? drift\b|\bdrift\w* (?:in|of|between) "
                   r"(?:the )?(?:agents?'? )?rules\b", re.I)
RECORD = re.compile(r"\b(?:record|generate|create|refresh|read)\b.{0,20}\b(?:agent'?s?'? )(?:rules|context)\b", re.I)
WHO = re.compile(r"\bwho did what\b|\bwho (?:has )?(?:worked|acted|been working|did the most)\b.{0,30}"
                 r"\b(?:here|this project|on it|this week|today|lately|most)\b|\bwhat did (?:each|every|the) "
                 r"(?:people|persons?|agents?|people and agents)\b.{0,10}\bdo\b|\bkuka teki mitä\b", re.I)


def _out(text: str, route: str, control: str, propose: list[Any], pid: str | None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": ["the coding agents' rules" if control != "who_did" else "the ledger"],
            "by": "rule", "matches": [control]}


def _here(factory: Any, project: Any, question: str) -> Any:
    """The project the question is about: one it names by title, else the open one (as Data and context reads it)."""
    from kernel.data_chat import _here as here

    return here(factory, project, question)


def _fixes(factory: Any, project: Any, persona: str, only: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Rihma's agent-context fixes, proposed as ``apply_fixes`` (the open project's, or every project's)."""
    from kernel import (
        agent_rules_score,  # noqa: F401  (registers the area's fixes)
        assistant_ops,
        fixes_hub,
    )

    out = []
    for f in [f for f in fixes_hub.suggest(factory, project) if f["area"] == "context"
              and (not only or f["id"] in only)][:2]:
        p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [f["id"]], "projects": f["projects"]},
                                   persona=persona, project=project,
                                   summary=f"{f['title']}: {plural(len(f['projects']), 'project')}")
        if p:
            out.append(p)
    return out


def _agent_line(r: dict[str, Any]) -> str:
    n = r["counts"]["instructions"]
    extra = ", ".join(plural(r["counts"][g], w) for g, w in (("skills", "skill"), ("agents", "subagent"),
                                                               ("mcp", "tool server file")) if r["counts"][g])
    used = (f", {plural(len(r['sessions']), 'session')} here" if r["sessions"] else "") + (
        f", {plural(r['posts'], 'post')} in the channel" if r["posts"] else "")
    return f"{r['word']}: {plural(n, 'rule file')}" + (f" and {extra}" if extra else "") + used


def _named_agent(question: str) -> str | None:
    """The coding agent a question names, if any ("what rules does Cursor get here?")."""
    from kernel.agent_rules import AGENTS

    low = question.lower()
    return next((a for a in AGENTS if re.search(r"\b" + re.escape(a.split("-")[0]) + r"\b", low)), None)


def built_here(project: Any) -> dict[str, Any]:
    """A project Rihmasto builds itself: no coding agents' rule files of its own; Rihma's agents get context packs."""
    title = project.meta.get("title") or project.pid
    return _out(f"{title} is built by Rihmasto itself, so it has no coding agents' rule files of its own: Rihma's "
                "agents work on it with the context packs the Context view shows. To see what an outside team's "
                "agents are given, bring in existing code (adopt or attach it).", f"#/p/{project.pid}/context",
                "ai_tools", [], project.pid)


def rules_answer(factory: Any, project: Any, persona: str, question: str = "") -> dict[str, Any]:
    from kernel import agent_rules_view as arv

    v = arv.view(project)
    title = v["title"]
    named = _named_agent(question)
    first = next((r for r in v["agents"] if r["agent"] == named), None)
    rows = ([first] if first else []) + [r for r in v["agents"] if r is not first][:5]
    lines = (first["why"][:1].upper() + first["why"][1:] + ". " if first else "") + "; ".join(map(_agent_line, rows))
    rec = v["record"]
    text = (f"{title}: {v['lede']['tells']} {lines}. Rihmasto's record: {rec['why']}."
            + (f" Next: {v['lede']['do']}." if v["lede"]["do"] else " Nothing to set right."))
    return _out(text, f"#/p/{project.pid}/aitools", "ai_tools", _fixes(factory, project, persona), project.pid)


def drift_answer(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import agent_rules_view as arv

    v = arv.view(project)
    found = v["drift"]
    if not found:
        return _out(f"{v['title']}: the agents' rules agree: the rule files name the same test command, the one the "
                    "project's tests run with, and Rihmasto's current contract.", f"#/p/{project.pid}/aitools",
                    "ai_tools", [], project.pid)
    said = " ".join(f"{n}. {d['said']}." for n, d in enumerate(found[:3], 1))
    given = v["handed"].get("align")
    if given:
        state = "delivered" if given["state"] == "delivered" else "not delivered yet"
        return _out(f"{v['title']}: {plural(len(found), 'disagreement')} in the rules the agents get. {said} The "
                    f"change was handed to {given['target']} on {str(given['at'])[:10]} ({given['id']}), {state}: "
                    "follow it on the Swarm.", f"#/p/{project.pid}/swarm", "ai_tools", [], project.pid)
    return _out(f"{v['title']}: {plural(len(found), 'disagreement')} in the rules the agents get. {said} Rihma can "
                "hand the fix to the coding agent working there: confirm below.", f"#/p/{project.pid}/aitools",
                "ai_tools", _fixes(factory, project, persona, ("context.align",)), project.pid)


def across_answer(factory: Any, persona: str) -> dict[str, Any]:
    from kernel import scorecard

    grid = scorecard.grid(factory, area="context")
    rows = grid["rows"]
    missing = [r["title"] for r in rows if r["cells"].get("recorded", {}).get("state") == "gap"]
    bare = [f"{r['title']} ({r['cells']['agents']['label']})" for r in rows
            if r["cells"].get("agents", {}).get("state") == "gap"]
    differ = [r["title"] for r in rows if r["cells"].get("drift", {}).get("state") == "look"]
    none = [r["title"] for r in rows if r["cells"].get("rules", {}).get("state") == "suggested"]
    text = (f"Agent context on {plural(len(rows), 'project')}: "
            + (f"{len(missing)} without Rihmasto's record of their agents' rules ({', '.join(missing[:6])}); "
               if missing else "every one with rules has its record; ")
            + (f"no rule file for coding agents at all on {', '.join(none[:6])}; " if none else "")
            + (f"an agent works with no rule it reads on {', '.join(bare[:4])}; " if bare else "")
            + (f"the rules disagree on {', '.join(differ[:4])}; " if differ else "")
            + "Rihma's fixes are below, each signed once for every project it fits.")
    return _out(text, "#/agentops", "fixes_apply", _fixes(factory, None, persona), None)


def record_answer(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops

    p = assistant_ops.proposal(factory, "record_agent_rules", {}, persona=persona, project=project,
                               summary=f"Record the rules the coding agents read ({project.meta.get('title')})")
    return _out("Rihmasto reads the rule files of the main source and every part where they are, and records them in "
                "its own agent_context.json (nothing is written in the project's folders). Confirm below.",
                f"#/p/{project.pid}/aitools", "agent_rules_record", [p] if p else [], project.pid)


def who_answer(factory: Any, project: Any) -> dict[str, Any]:
    from kernel import who_did

    d = who_did.actors(project, "7d")
    rows = d["actors"][:5]
    said = "; ".join(f"{r['name']} ({r['word']}): {plural(r['count'], 'record')}, mostly {r['top']}" for r in rows)
    text = (f"{d['title']} in the last 7 days: {plural(len(d['actors']), 'person or agent', 'people and agents')} "
            f"acted, {plural(d['total'], 'record')} in all. {said}. Take me there opens Who acted, where each row "
            "opens its records." if rows else
            f"{d['title']}: nobody acted in the last 7 days. Who acted shows the longer past.")
    return _out(text, f"#/p/{project.pid}/who", "who_did", [], project.pid)


def _asks_who(q: str) -> bool:
    """Who did what here; "what did the agents do since yesterday?" stays the development trace's (FR-DEV1)."""
    return bool(WHO.search(q)) and devask.asks(q) != "agents"


def _rules_q(q: str) -> bool:
    return bool(RECORD.search(q) or DRIFT.search(q) or RULES.search(q))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The area's answer, or None when the question is not one of its own."""
    from kernel import agent_rules_view as arv

    q = str(question or "")
    if ACROSS.search(q):
        return across_answer(factory, persona)
    here = _here(factory, project, q)
    if here is None:     # no project in view (or Rihmasto's own records): the area's question is every project's
        return across_answer(factory, persona) if _rules_q(q) else None
    if _asks_who(q):
        return who_answer(factory, here)
    if _rules_q(q) and not arv.applies(here):
        return built_here(here)        # its own records have no agents' rules: never a KeyError or a dead proposal
    if RECORD.search(q):
        return record_answer(factory, here, persona)
    if DRIFT.search(q):
        return drift_answer(factory, here, persona)
    if RULES.search(q):
        return rules_answer(factory, here, persona, q)
    return None


__all__ = ["OPS", "answer"]
