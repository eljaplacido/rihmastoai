"""A board kept outside git over MCP (FR-XBD1-AC-5), registered on Rihma's MCP server through mcp/area_tools.py.

For boards Rihmasto cannot reach itself (a Claude artifact board, Notion, a tracker behind the agent's own
connector) a coding agent carries the plan and reports back; for any linked board an agent reads where it stands.

Reads: ``rihma_board_read`` (the link, the board's items as last read with their own words, the data model and the
drift) and ``rihma_board_outbox`` (what to change on the board, in its own words: the changes a person pushed for the
agent to carry, the plan's other differences, and how to report back).

Write, signed as the agent for the server's operator and recorded: ``rihma_board_report`` (the board's items as the
agent read them, which become the pull side, and which queued changes it applied).
"""

from __future__ import annotations

from typing import Any


def register(ns: dict[str, Any]) -> None:
    p, pid_arg = ns["_p"], ns["PID_ARG"]
    ns["TOOLS"].update({
        "rihma_board_read": {"title": "The external board", "read": True, "params": {"pid": pid_arg},
                             "description": "External board link, last read items, data model, drift and conflicts."},
        "rihma_board_outbox": {"title": "What to change on the board", "read": True, "params": {"pid": pid_arg},
                               "description": "Queued board changes for an agent to carry and report via "
                                              "rihma_board_report."},
        "rihma_board_report": {"title": "Report the board back", "read": False,
                               "params": {"pid": pid_arg,
                                          "items": p("JSON list of board items (id, title, status, code, owner, url).",
                                                     limit=2_000_000),
                                          "applied": p("Applied outbox change ids, comma-separated.",
                                                       required=False, limit=8000),
                                          "agent": p("Agent name.", required=False, limit=41)},
                               "description": "Report current external board items and applied outbox changes, "
                                              "signed for operator."},
    })
    ns["WRITE_ROUTES"]["rihma_board_report"] = "post_board_pull"
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]
    from mcp.area_tools import refusing

    for tool, fn in _handlers().items():
        setattr(cls, "tool_" + tool, refusing(fn, tool_error))


def _handlers() -> dict[str, Any]:
    from kernel import board_sync, external_board, external_board_agent

    def board_read(self: Any, pid: str) -> dict:
        project = self._project(pid)
        view = external_board.view(project)
        plan = board_sync.plan(project)
        return {"project": pid, "link": {k: view["link"].get(k) for k in ("linked", "kind", "address", "direction",
                                                                          "status_map", "status_map_scope")},
                "model": view["model"], "snapshot": view["snapshot"], "items": view["items"],
                "in_step": plan.get("in_step"), "drift": plan.get("drift"), "counts": plan.get("counts"),
                "why": plan.get("why"), "status_master": view["status_master"]}

    def board_outbox(self: Any, pid: str) -> dict:
        return external_board_agent.outbox(self._project(pid))

    def board_report(self: Any, pid: str, items: str, applied: str | None = None, agent: str | None = None) -> dict:
        project = self._project(pid)
        self._module_on("rihma_board_report", pid)
        self._granted(pid)
        done = [x.strip() for x in (applied or "").replace(";", ",").split(",") if x.strip()]
        out = external_board_agent.report(project, items, done, agent=(agent or "agent").lower(),
                                          person=self.person, persona=self.persona)
        return {"project": pid, "items": out["items"], "applied": out["applied"], "waiting": out["waiting"],
                "in_step": out["plan"].get("in_step"), "drift": out["plan"].get("drift"),
                "signed": self._signed(project, "board_report", f"{out['items']} items")}

    return {"board_read": board_read, "board_outbox": board_outbox, "board_report": board_report}


__all__ = ["register"]
