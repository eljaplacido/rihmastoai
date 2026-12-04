"""The swarm as the cockpit and Ask Rihma read it (FR-SWV1): kernel/swarm.py's view, then each enrichment step.

``view(project, window)`` is ``swarm.view`` (lanes, links, tracker, Needs you, summary) and, in order:

1. kernel/swarm_seen.py: each session's heartbeat, when an agent that cannot be heard was last seen, older sessions
   kept as hatched lanes, and what a nudge does now on every reach;
2. kernel/swarm_links.py: hand-off arrows from People to the session that took it;
3. kernel/swarm_cost.py: what each lane cost in the window;
4. kernel/swarm_attention.py: the standing rules and snoozes, which quiet Needs you items (never a lane);
5. kernel/swarm_strip.py: offline, failures today, cost today, and the flags the strip filters by;
6. kernel/swarm_idle.py: the idle lane lines with their prefilled nudge;
7. kernel/swarm_graph.py: each session's goal and the goals.

``said`` is said again from the summary the steps left. kernel/swarm.py is not changed by them; a step that cannot
read what it needs leaves its part out and says why in ``cannot_see``, so the view never fails because of one.
Reading only.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel import (
    agent_sessions,
    swarm,
    swarm_attention,
    swarm_cost,
    swarm_graph,
    swarm_idle,
    swarm_links,
    swarm_seen,
    swarm_strip,
)

Step = Callable[[Any, dict[str, Any], dict[str, Any]], None]
STEPS: list[tuple[str, Step]] = [
    ("last seen", swarm_seen.annotate), ("hand-off arrows", swarm_links.add), ("cost", swarm_cost.add),
    ("attention rules", swarm_attention.apply), ("summary strip", swarm_strip.add), ("idle lines", swarm_idle.add),
    ("goals", swarm_graph.add_goals),
]


def view(project: Any, window: str = "24h", *, home: Path | None = None, now: str | None = None) -> dict[str, Any]:
    """The swarm with every enrichment step applied."""
    v = swarm.view(project, window, home=home, now=now)
    ctx = {"home": home, "found": agent_sessions.sessions(project, home=home)}
    for name, step in STEPS:
        try:
            step(project, v, ctx)
        except (OSError, ValueError, KeyError, TypeError) as exc:   # one step's gap never hides the swarm
            v.setdefault("cannot_see", []).append(f"the swarm's {name} could not be read: {exc}"[:200])
    v.setdefault("quieted", [])
    v.setdefault("idle", [])
    v.setdefault("goals", [])
    v["said"] = said(project, v)
    return v


def said(project: Any, v: dict[str, Any]) -> str:
    """kernel/swarm.py's sentence from the summary as the steps left it, with what is offline and failed today."""
    out = swarm.said(project, v["summary"], v["stuck"])
    s = v["summary"]
    more = []
    if s.get("offline"):
        more.append(f"{s['offline']} offline")
    if s.get("failures_today"):
        more.append(f"{s['failures_today']} failure(s) today")
    if s.get("quieted"):
        more.append(f"{s['quieted']} quieted by your rules")
    return out[:-1] + " (" + ", ".join(more) + ")." if more and out.endswith(".") else out


__all__ = ["STEPS", "said", "view"]
