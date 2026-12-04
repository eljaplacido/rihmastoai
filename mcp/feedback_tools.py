"""A coding agent files feedback on Rihmasto over MCP (M-105, M-262, FR-FBL2), registered through mcp/area_tools.py.

``rihma_feedback_report`` (write): what the agent found wrong, missing or unclear, recorded in the feedback loop as
received, ``source: agent``, signed for the person the server runs for (its operator and persona) with the agent and
its harness kept beside it. It is then listed by ``rihma_feedback_open`` and on Your feedback, where a person takes,
fixes, confirms, closes or reopens it. An agent never confirms or closes an item: ``rihma_feedback_fixed`` says only
being fixed or fixed, and only a person closes.
"""

from __future__ import annotations

from typing import Any


def register(ns: dict[str, Any]) -> None:
    """Add the tool to the server's table and its handler to its class (``ns``: the server's globals)."""
    p, pid_arg = ns["_p"], ns["PID_ARG"]
    ns["TOOLS"]["rihma_feedback_report"] = {
        "title": "Report feedback on Rihmasto", "read": False,
        "params": {"pid": pid_arg,
                   "words": p("What is wrong, missing or unclear.", limit=2000),
                   "where": p("Where seen (view, route, tool).", required=False, limit=300),
                   "project": p("Project id.", required=False, limit=81),
                   "agent": p("Agent name.", required=False, limit=60),
                   "harness": p("Harness.", required=False, limit=60)},
        "description": "File feedback on Rihmasto itself (tracked on Your feedback; pid is the Rihmasto project)."}
    ns["WRITE_ROUTES"]["rihma_feedback_report"] = "post_feedback_loop"
    from mcp.area_tools import refusing

    ns["RihmaMCP"].tool_feedback_report = refusing(feedback_report, ns["ToolError"])


def feedback_report(self: Any, pid: str, words: str, where: str | None = None, project: str | None = None,
                    agent: str | None = None, harness: str | None = None) -> dict:
    from kernel import feedback_loop

    self._project(pid)
    self._module_on("rihma_feedback_report", pid)
    self._granted(pid)
    said = {"agent": agent or "agent", "harness": harness, "view": where}
    item = feedback_loop.report(self.kernel_factory, words=words, person=self.person, persona=self.persona,
                                source="agent", where={k: v for k, v in said.items() if v}, project=project)
    return {"feedback": item, "note": "Tracked on Your feedback; take it with rihma_feedback_fixed state 'being "
                                      "fixed'. Only a person confirms or closes it."}
