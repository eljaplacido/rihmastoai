"""What each lane of the swarm cost in its window (FR-SWV1-AC-8): measured, or not measured with why, never $0.

- a **Claude Code** or **Codex** session: its tokens from the window's start on (kernel/session_usage.py reads the
  transcript forward from a remembered offset, so the Swarm's ten-second re-read parses only what was added), priced
  with Agent operations' price table. A model with no price is "not measured: <model> has no price, set one on Agent
  operations"; a session read only from its last 64 MB says "partial";
- **Cursor**: not measured, Cursor keeps no token counts Rihmasto can read;
- **Rihma's agents** keep the cost their runs recorded in the ledger;
- **pipelines** run no model Rihmasto prices: not measured, said so.

``add`` (a step of kernel/swarm_plus.py) puts ``cost {usd, measured, partial, why}`` on every lane and
``summary.cost_window`` {usd: the measured sum, not_measured: how many lanes}. Reading only.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from kernel import session_usage

PIPELINE_WHY = "a pipeline runs no model Rihmasto prices"


def session_cost(project: Any, row: dict[str, Any], since: str, *, home: Path | None = None) -> dict[str, Any]:
    """A coding session's cost from ``since`` on."""
    got = session_usage.since(row, since, home=home)
    if not got.get("measured"):
        return {"usd": None, "measured": False, "partial": False, "why": f"not measured: {got.get('why')}",
                "tokens": None}
    priced = session_usage.priced({"measured": True, "by_model": got["by_model"]}, project.factory)
    tokens = (got.get("total") or {}).get("tokens")
    if not priced["measured"]:
        return {"usd": None, "measured": False, "partial": bool(got.get("partial")), "why": priced["why"],
                "how": priced.get("how"), "unpriced": priced.get("unpriced"), "tokens": tokens}
    return {"usd": round(float(priced["amount"]), 4), "measured": True, "partial": bool(got.get("partial")),
            "why": got.get("partial"), "note": priced.get("note"), "tokens": tokens}


def lane_cost(project: Any, lane: dict[str, Any], rows: dict[str, dict[str, Any]], since: str,
              home: Path | None) -> dict[str, Any] | None:
    """One lane's cost, or None for a lane that is no agent (People, a lane with no session)."""
    band = lane.get("band")
    if band == "rihma":
        usd = lane.get("cost_usd")
        return {"usd": round(float(usd or 0), 4), "measured": True, "partial": False, "why": None} if "cost_usd" in \
            lane else None
    if band == "pipelines":
        return {"usd": None, "measured": False, "partial": False, "why": f"not measured: {PIPELINE_WHY}"}
    if band != "coding" or not lane.get("session"):
        return None
    row = rows.get(lane["key"])
    if row is None:
        return {"usd": None, "measured": False, "partial": False, "why": "not measured: its session was not read"}
    return session_cost(project, row, since, home=home)


def add(project: Any, v: dict[str, Any], ctx: dict[str, Any]) -> None:
    """``cost`` on every lane and the window's measured sum with how many lanes were not measured."""
    rows = {s["lane"]: s for s in ctx["found"]["sessions"]}
    total, unmeasured = 0.0, 0
    for lane in v["lanes"]:
        got = lane_cost(project, lane, rows, v["since"], ctx.get("home"))
        if got is None:
            continue
        lane["cost"] = got
        if got["measured"]:
            total += float(got["usd"] or 0)
        elif lane.get("band") != "pipelines":
            unmeasured += 1
    v["summary"]["cost_window"] = {"usd": round(total, 4), "not_measured": unmeasured}


__all__ = ["add", "lane_cost", "session_cost"]
