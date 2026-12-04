"""Ask Rihma what a coding agent session knows (FR-SWV1-AC-6), by rule from kernel/swarm_context.py.

- "what does the Claude Code session 1a2b3c4d know?", "which rules did it load?": the rule files it loaded (and the
  personal ones, named, never read), the specs and contracts it read, its skills and Rihma tools, its token budget;
- "what did the hand-off lose?": its newest hand-off's brief keys, carried and seen or dropped.

When the hand-off dropped something, ``nudge_agent`` is proposed to that session with the dropped items named (the
person confirms it, signed): "Your hand-off H also carries: FR-X-AC-1, ... Read them with rihma_handoff". Take me
there opens the session's drawer on the Swarm (control swarm_known).
"""

from __future__ import annotations

import re
from typing import Any

AGENT_CUE = re.compile(r"\b(?:sessions?|agents?|claude(?: code)?|cursor|codex|opencode|antigravity|agy|"
                       r"[0-9a-f]{8})\b", re.I)
KNOW = re.compile(r"\bwhat does (?:the |that |this )?(?P<who>[\w -]{0,40}?)\s*(?:session)?\s*(?P<sid>[0-9a-f]{8})?"
                  r"\s*(?:session )?know\b|\bwhich rules (?:did|does) (?P<who2>[\w -]{1,40}?) (?:load|read)\b|"
                  r"\bwhat (?:did|does) (?:the |its |my )?hand-?off (?:lose|drop|miss)\b|"
                  r"\bwhat (?:context )?(?:was|got) dropped\b", re.I)
LOSS = re.compile(r"hand-?off|dropped", re.I)


def _more() -> Any:
    from kernel import swarm_more_chat

    return swarm_more_chat


def _row(project: Any, lane_key: str) -> dict[str, Any] | None:
    from kernel import agent_sessions

    return next((s for s in agent_sessions.sessions(project)["sessions"] if s["lane"] == lane_key), None)


def _knows(k: dict[str, Any]) -> list[str]:
    rules = ", ".join(r["path"] + (" (Rihmasto's section)" if r.get("rihmasto") else "") for r in k["rules"][:6])
    lines = [k["said"], f"Rules it loaded: {rules}." if rules else
             f"Rules it loaded: none found on its folder path{': ' + k['rules_why'] if k.get('rules_why') else ''}."]
    if k["personal"]:
        lines.append("Personal files, never read by Rihmasto: " + ", ".join(p["path"] for p in k["personal"]) + ".")
    if k["specs"]:
        lines.append("Specs and contracts it read: " + ", ".join(
            f"{s['path']} (first {str(s.get('first_at') or '')[11:16]})" for s in k["specs"][:6]) + ".")
    if k["skills"] or k["mcp_tools"]:
        lines.append("Skills and Rihma tools: " + ", ".join([*k["skills"], *k["mcp_tools"]]) + ".")
    b = k.get("budget") or {}
    if b.get("tokens"):
        lines.append(f"Its context: {int(b['tokens']):,} tokens" + (f" ({b['pct']}%)" if b.get("pct") else "") + ".")
    return lines


def _missing_nudge(factory: Any, project: Any, persona: str, lane: dict[str, Any], diff: dict[str, Any]
                   ) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    if not diff.get("dropped"):
        return []
    text = (f"Your hand-off {diff['handoff']} also carries: {', '.join(diff['dropped'][:10])}. Read them with "
            "rihma_handoff over MCP before you go on, and say in the agent channel what changes.")
    p = assistant_ops.proposal(factory, "nudge_agent", {"project": project.pid, "to": lane["harness"],
                                                        "session": str(lane["session"])[:8], "text": text,
                                                        "kind": "instruct"},
                               persona=persona, project=project, summary=f"Hand {lane['label']} the missing context")
    return [p] if p else []


def _matches_agent(m: re.Match[str]) -> bool:
    if LOSS.search(m.group(0)):
        return True
    if m.group("who2") is not None:
        w2 = m.group("who2").strip()
        return bool(AGENT_CUE.search(w2) or (w2.lower() == "it" and "did" in m.group(0).lower()))
    return bool(m.group("sid") or AGENT_CUE.search(m.group(0)))


def answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import swarm_context

    m = KNOW.search(q)
    if not m or not _matches_agent(m):
        return None
    v = _more()._view(project, "30d")
    words = " ".join(x for x in (m.group("who"), m.group("sid"), m.group("who2")) if x) or q
    lane = _more().pick_lane(v, words) or _more().pick_lane(v, "")
    if lane is None:
        return _more().out("No coding agent session was seen on this project in the last 30 days, so there is nothing "
                           "it knows to show.", _more().here(project), [], "swarm_known")
    row = _row(project, lane["key"]) or {}
    k = swarm_context.known(project, row)
    diff = swarm_context.handoff_diff(project, row)
    loss_only = bool(LOSS.search(q)) and not (m.group("who") or m.group("sid") or m.group("who2"))
    lines = [] if loss_only else _knows(k)
    lines.insert(0, f"{lane['label']}:")
    lines.append(f"Hand-off: {diff['said']}")
    props = _missing_nudge(factory, project, persona, lane, diff)
    if props:
        lines.append("I prefilled a nudge that hands it the missing items: confirm below, signed.")
    return _more().out("\n".join(lines), _more().here(project, f"focus={lane['key']}"), props, "swarm_known")


def writes(q: str) -> bool:
    return False


__all__ = ["answer", "writes"]
