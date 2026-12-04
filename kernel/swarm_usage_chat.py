"""Ask Rihma what the coding agents used and why a session is flagged (FR-SWM2-AC-1, FR-SWM2-AC-7), by rule.

- "how much did my agents use today?", "tokens per day", "which session used the most?": the last seven days'
  totals (kernel/session_usage.py ``daily``), today's top session with its lane, and its cost or why it is not
  measured; the next step is to price the model (``set_model_price``, Agent operations) or open the session. Take me
  there opens the Swarm on its usage tile (control swarm_usage);
- "why is session 1a2b3c4d flagged?", "how much has the claude session used?", "what did that session cost?": that
  session's flags with their evidence and fix, its tokens per day, and its cost or why not, from the drawer's read
  model (kernel/swarm_lane_more.py). A flag's fix is proposed only when it is Connect it (apply_fixes); a nudge
  not heard says to copy it in.
"""

from __future__ import annotations

import re
from typing import Any

USAGE = re.compile(r"\bhow (?:much|many tokens?) (?:did|have|has) (?:my |the |our )?(?:coding )?agents? "
                   r"(?:use|used|spend|spent)\b|\btokens? per day\b|\bwhich session used the most\b|"
                   r"\bagent tokens?\b(?: today)?|\bdaily (?:agent )?usage\b", re.I)
FLAGGED = re.compile(r"\bwhy is (?P<who>.{1,50}?) flagged\b", re.I)
SESSIONISH = re.compile(r"\bsessions?\b|\bagents?\b|\bclaude|\bcursor\b|\bcodex\b|\bopencode\b|\b[0-9a-f]{8}\b", re.I)
USED = re.compile(r"\bhow much has (?:the |that |this )?(?P<who>.{1,40}?) (?:session )?used\b|"
                  r"\bwhat did (?:the |that |this )?(?P<who2>.{0,40}?)session(?: (?P<sid>[0-9a-f]{8}))? cost\b", re.I)


def _more() -> Any:
    from kernel import swarm_more_chat

    return swarm_more_chat


def _money(cost: dict[str, Any]) -> str:
    if cost.get("measured"):
        note = f" ({cost['note']})" if cost.get("note") else ""
        return f"${float(cost.get('amount') or 0):.2f}{note}"
    return str(cost.get("why") or "not measured")


def _price_step(factory: Any, persona: str, models: list[str]) -> str:
    if not models:
        return ""
    return (f" To measure it, price {models[0]} on Agent operations, or say \"set the price of {models[0]} to <in> "
            "and <out> per million tokens\".")


def usage(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import agent_sessions, session_usage

    d = session_usage.daily(project)
    lines = [d["said"]]
    if d["measured"]:
        lines.append("Per day: " + ", ".join(f"{x['day'][5:]} {x['tokens']:,}" for x in d["by_day"]) + ".")
    top = d["today"].get("top")
    unpriced: list[str] = []
    if top:
        row: dict[str, Any] = next((s for s in agent_sessions.sessions(project)["sessions"]
                                    if s["lane"] == top["lane"]), {})
        u = session_usage.of_session(row, days=1, now=project.factory.clock.stamp())
        cost = session_usage.priced(u, factory)
        unpriced = cost.get("unpriced") or []
        lines.append(f"Today's top session, {top['label']}, cost {_money(cost)}.")
    for nm in d["not_measured"][:3]:
        lines.append(f"Not measured: {nm['label']}: {nm['why']}.")
    tail = _price_step(factory, persona, unpriced) or (" Open the session on the Swarm to see its days."
                                                        if top else "")
    route = _more().here(project, f"focus={top['lane']}" if top else "")
    return _more().out("\n".join(lines) + tail, route, [], "swarm_usage")


def _flags_text(d: dict[str, Any]) -> list[str]:
    if not d.get("flags"):
        return ["Nothing flags it now."]
    return ["Why it is flagged:"] + [f"- {f['said']} ({f['evidence']})" for f in d["flags"]]


def _tokens_text(usage: dict[str, Any]) -> list[str]:
    days = usage.get("days") or {}
    if days:
        return ["Tokens per day: " + ", ".join(f"{k[5:]} {t['tokens']:,}" for k, t in sorted(days.items())[-7:]) + "."]
    return [] if usage.get("measured") else [f"Tokens not measured: {usage.get('why')}."]


def _connect_props(factory: Any, project: Any, persona: str, d: dict[str, Any]) -> list[dict[str, Any]]:
    """Connect it, proposed when a flag's fix is to connect the session's tool."""
    from kernel import swarm_chat

    if any((f.get("fix") or {}).get("kind") == "connect" for f in d.get("flags") or []):
        return swarm_chat._connect(factory, project, persona)
    return []


def one(factory: Any, project: Any, persona: str, who: str, flagged: bool) -> dict[str, Any]:
    from kernel import swarm_lane_more

    v = _more()._view(project, "30d")
    lane = _more().pick_lane(v, who) or (_more().pick_lane(v, "") if not _more().sid_of(who) else None)
    if lane is None:
        named = _more().sid_of(who) or who.strip()
        return _more().out(f"No session {named} was seen on this project in the last 30 days.",
                           _more().here(project), [], None)
    d = swarm_lane_more.drawer(project, lane["key"])
    lines = [f"{lane['label']}:"] + (_flags_text(d) if flagged else []) + _tokens_text(d.get("usage") or {})
    lines.append(f"Cost: {_money(d.get('cost') or {})}.")
    props = _connect_props(factory, project, persona, d)
    lines.append("Connecting it lets it hear you: confirm below, signed." if props else "")
    tail = _price_step(factory, persona, (d.get("cost") or {}).get("unpriced") or [])
    return _more().out("\n".join(x for x in lines if x) + tail, _more().here(project, f"focus={lane['key']}"), props,
                       "swarm_usage")


def answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    m = FLAGGED.search(q)
    if m and SESSIONISH.search(m.group("who")):
        return one(factory, project, persona, m.group("who"), True)
    m = USED.search(q)
    if m and SESSIONISH.search(m.group(0)):
        return one(factory, project, persona, " ".join(x for x in (m.group("who"), m.group("who2"), m.group("sid"))
                                                       if x), False)
    if USAGE.search(q):
        return usage(factory, project, persona)
    return None


def writes(q: str) -> bool:
    return False


__all__ = ["answer", "usage", "writes"]
