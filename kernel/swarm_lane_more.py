"""One coding session in depth, with what it used, what it cost and why it is flagged (FR-SWM2-AC-7), and what it
knows (FR-SWV1-AC-6): the drawer's read model.

``extra(project, row, full, reach, nudges)`` gives:

- ``usage``: kernel/session_usage.py ``of_session``, per day over the session's life (at most 30 days) and per model;
- ``cost``: ``session_usage.priced``: the amount per day and in all, or not measured with why and how to price it
  (the models with no price named), a local model "runs locally", a plan's model "covered by the plan";
- ``flags``: every reason the session needs a person, each ``{rule, said, evidence, fix, tone}``: waiting on you (its
  hook's notice), its context nearly full (the swarm's own rule, kernel/swarm_tracker.py ``_lane_needs``), a long
  step (a tool call running past two minutes, never said as a question), a nudge it cannot hear (with the reach's
  words and fix), a session older than its hooks, and a cost spike (today's tokens over three times its own seven-day
  median, both said; a warning only).

``drawer(project, lane)`` is kernel/swarm.py ``lane`` with ``extra``, ``known`` and ``handoff_diff``
(kernel/swarm_context.py). Reading only.
"""

from __future__ import annotations

import datetime as dt
import statistics
from pathlib import Path
from typing import Any

from kernel import session_usage, swarm_reach
from kernel.swarm_tracker import _lane_needs

SPIKE = 3
LIFE_DAYS = 30
TONE = {"waiting_on_you": "warning", "context_high": "warning", "long_step": "info", "not_hearing": "serious",
        "predates_hooks": "warning", "cost_spike": "warning"}


def _flag(rule: str, said: str, evidence: str, fix: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"rule": rule, "said": said, "evidence": evidence, "fix": fix, "tone": TONE[rule]}


_label = session_usage._label     # "Claude Code 1a2b3c4d", as the usage says it


def _spike(usage: dict[str, Any], today: str) -> dict[str, Any] | None:
    days = usage.get("days") or {}
    now_n = int((days.get(today) or {}).get("tokens") or 0)
    t = dt.date.fromisoformat(today)
    week = [int((days.get((t - dt.timedelta(days=i)).isoformat()) or {}).get("tokens") or 0) for i in range(1, 8)]
    median = statistics.median(week)
    if not now_n or not median or now_n <= SPIKE * median:
        return None
    return _flag("cost_spike", f"It used {now_n:,} tokens today, over {SPIKE} times its usual day",
                 f"today {now_n:,} tokens; its 7-day median {int(median):,}")


def _nudge_flags(nudges: list[dict[str, Any]], reach: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for n in nudges:
        if n.get("state") == "sent" and n.get("stalled"):
            out.append(_flag("not_hearing", f"{n['id']} waits {n.get('waited_min')} min and it cannot hear it",
                             str(reach.get("said") or reach.get("word") or ""),
                             reach.get("fix") or swarm_reach.COPY_FIX))
    return out


def _need_flags(row: dict[str, Any], full: dict[str, Any], presence: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The swarm's own Needs you rules (kernel/swarm_tracker.py ``_lane_needs``) on this session, with evidence."""
    pres = presence or {}
    shaped = {"key": row.get("lane"), "label": _label(row), "context": full.get("context"),
              "now_doing": full.get("now_doing"), "state": "waiting_on_you" if pres.get("waiting") else None}
    tok = (full.get("context") or {}).get("tokens")
    tokens = f"{int(tok):,} tokens in context" if tok is not None else "context nearly full"
    return [_flag(n["rule"], n["said"], str((pres.get("note") if n["rule"] == "waiting_on_you" else tokens)
                                            or "its hook said it waits for you")) for n in _lane_needs(shaped)]


def _step_flags(full: dict[str, Any], reach: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    if full.get("tool_pending") and full.get("active"):
        doing = full.get("now_doing") or {}
        out.append(_flag("long_step", f"It is on a long step: {doing.get('tool') or 'a tool call'} has run over two "
                                      "minutes", f"{doing.get('tool') or ''} {doing.get('target') or ''}".strip()))
    if reach.get("predates"):
        out.append(_flag("predates_hooks", "It started before Rihmasto's hooks: it hears you from its next session",
                         str(reach.get("said") or ""), reach.get("fix") or swarm_reach.COPY_FIX))
    return out


def flags(row: dict[str, Any], full: dict[str, Any], reach: dict[str, Any], nudges: list[dict[str, Any]],
          presence: dict[str, Any] | None, usage: dict[str, Any], today: str) -> list[dict[str, Any]]:
    """Every reason this session needs a person, the worst first."""
    out = _need_flags(row, full, presence) + _step_flags(full, reach) + _nudge_flags(nudges, reach)
    spike = _spike(usage, today) if usage.get("measured") else None
    out += [spike] if spike else []
    order = ["not_hearing", "waiting_on_you", "context_high", "predates_hooks", "cost_spike", "long_step"]
    return sorted(out, key=lambda f: order.index(f["rule"]))


def extra(project: Any, row: dict[str, Any], full: dict[str, Any], reach: dict[str, Any],
          nudges: list[dict[str, Any]], *, presence: dict[str, Any] | None = None, home: Path | None = None
          ) -> dict[str, Any]:
    """The session's usage, its cost and why it is flagged."""
    now = project.factory.clock.stamp()
    usage = session_usage.of_session(row, home=home, days=LIFE_DAYS, now=now)
    cost = session_usage.priced(usage, project.factory)
    return {"usage": usage, "cost": cost, "flags": flags(row, full, reach, nudges, presence, usage, now[:10])}


def drawer(project: Any, lane_key: str, *, home: Path | None = None) -> dict[str, Any]:
    """The drawer's read model: kernel/swarm.py ``lane``, then usage, cost, flags, what it knows, its hand-off."""
    from kernel import agent_sessions, swarm, swarm_context

    d = swarm.lane(project, lane_key, home=home)
    row = next((s for s in agent_sessions.sessions(project, home=home)["sessions"] if s["lane"] == lane_key), None)
    if row is None:    # it was there a moment ago (swarm.lane found it): read again
        return d
    d |= extra(project, row, d["session"], d["reach"], d["nudges"], presence=d.get("presence"), home=home)
    d["known"] = swarm_context.known(project, row | {"context": d["session"].get("context")}, home=home)
    d["handoff_diff"] = swarm_context.handoff_diff(project, row)
    return d


__all__ = ["drawer", "extra", "flags"]
