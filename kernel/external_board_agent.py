"""The agent-carried adapter (FR-XBD1-AC-5): a board Rihmasto cannot reach itself, kept in step by a coding agent.

A Claude artifact board, a Notion database or a tracker behind an agent's own connector is out of Rihmasto's reach,
but not out of an agent's. Rihmasto stays the glue: it says what should change, the agent reads and writes the board
and reports back, over MCP (mcp/board_tools.py) or the same calls from any agent.

- ``outbox(project)``: what to carry, in the board's own words: the changes a person pushed and that wait for the
  agent (``queued``), the plan's other deltas, the link and the board's data model, and how to report back.
- ``queue(project, changes, person, persona)``: a person's signed push of a board only an agent reaches puts the
  changes in the outbox (``external_board.outbox.json``), recorded as ``board_sync_queued``.
- ``report(project, items, applied, agent, person, persona)``: the agent reports the board's current items (they
  become the pull side: the snapshot, via ``agent``) and which queued changes it applied, signed as the agent for the
  operator, recorded as ``board_sync_reported``. Applied changes leave the outbox and count as in step.
"""

from __future__ import annotations

import json
from typing import Any

from kernel import board_link, external_board

OUTBOX = "external_board.outbox.json"
MAX_ITEMS = external_board.MAX_ITEMS
HOW = ("Read the board with your own tools, then call rihma_board_report with items (a JSON list: id, title, "
       "status as the board says it, and code, owner, url when it has them) and applied (the outbox ids you "
       "changed on the board). Change only what the outbox's queued list says; a person pushed each.")


def _read(project: Any) -> dict[str, Any]:
    got = project.read(OUTBOX, {}) or {}
    return got if isinstance(got, dict) else {}


def queue(project: Any, changes: list[dict[str, Any]], *, person: str, persona: str) -> dict[str, Any]:
    """A person's push for an agent to carry; signed and recorded."""
    box = _read(project)
    waiting = {c["delta"]: c for c in box.get("queued") or [] if isinstance(c, dict) and c.get("delta")}
    at = project.factory.clock.stamp()
    for c in changes:
        waiting[c["delta"]] = {**c, "at": at, "by": {"person": person, "persona": persona}}
    box["queued"] = list(waiting.values())[:500]
    project.write(OUTBOX, box)
    project.log("board_sync_queued", {"count": len(changes), "waiting": len(box["queued"]), "person": person,
                                      "persona": persona})
    return {"queued": [c["delta"] for c in changes], "applied": [], "refused": [],
            "said": f"{len(changes)} handed to the agent that keeps the board; it reports back when done"}


def outbox(project: Any) -> dict[str, Any]:
    """What an agent carries to the board and how it reports back; reading writes nothing."""
    from kernel import board_sync

    link = board_link.get(project)
    p = board_sync.plan(project)
    box = _read(project)
    return {"project": project.pid, "board": {k: link.get(k) for k in ("kind", "address", "direction",
                                                                        "status_map")},
            "model": external_board.model(project), "queued": box.get("queued") or [],
            "plan": [{k: d.get(k) for k in ("id", "kind", "external_id", "code", "title", "their_word", "to_word",
                                            "said")} for d in p["deltas"]],
            "last_report": box.get("last_report"), "how": HOW,
            "said": "no board is linked" if not link["linked"] else
            f"{len(box.get('queued') or [])} change(s) wait for the agent; {p.get('drift') or 0} differ"}


def _items(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise ValueError("items is a JSON list of the board's items (id, title, status)") from None
    if not isinstance(raw, list) or not all(isinstance(x, dict) for x in raw):
        raise ValueError("items is a list of the board's items (id, title, status)")
    return raw[:MAX_ITEMS]


def report(project: Any, items: Any, applied: list[str] | None, *, agent: str, person: str,
           persona: str) -> dict[str, Any]:
    """The agent's read of the board and what it applied; signed as the agent for the operator."""
    from kernel import board_sync

    who = board_link._signed(person, persona)
    link = board_link.get(project)
    if link.get("kind") != "agent":
        raise ValueError("this project's board is not one an agent carries: link it with kind agent first")
    mdl = external_board.model(project)
    rows = [external_board.normalise(r, link["status_map"], mdl) for r in _items(items) if
            any(r.get(k) for k in ("title", "name", "summary"))]
    by = {"person": who, "persona": persona, "agent": str(agent or "agent")[:41]}
    external_board.keep_snapshot(project, rows, "agent", by=by)
    box = _read(project)
    done = {str(x) for x in applied or []}
    left = [c for c in box.get("queued") or [] if c.get("delta") not in done]
    st = board_sync.state(project)
    for c in box.get("queued") or []:
        if c.get("delta") in done and c.get("external_id"):
            st.setdefault("synced", {})[str(c["external_id"])] = {"ours": c.get("to_column"),
                                                                 "theirs": c.get("to_column"),
                                                                 "at": project.factory.clock.stamp()}
    st["last_pull"] = {"at": project.factory.clock.stamp(), "by": by, "via": "agent", "count": len(rows),
                       "why": None}
    board_sync._keep(project, st)
    box["queued"] = left
    box["last_report"] = {"at": project.factory.clock.stamp(), "by": by, "items": len(rows),
                          "applied": sorted(done)[:200]}
    project.write(OUTBOX, box)
    project.log("board_sync_reported", {"agent": by["agent"], "items": len(rows), "applied": len(done),
                                        "waiting": len(left), "person": who, "persona": persona})
    return {"items": len(rows), "applied": sorted(done), "waiting": len(left), "plan": board_sync.plan(project)}


__all__ = ["HOW", "OUTBOX", "outbox", "queue", "report"]
