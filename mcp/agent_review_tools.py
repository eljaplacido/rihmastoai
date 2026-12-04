"""Agent reviews' MCP tools (FR-ARV1, FR-ARV2), registered through mcp/area_tools.py.

- ``rihma_reviews`` (read): the project's reviews put to agents, each with its state, scope, ask and message, and what
  it waits for; the ones addressed to ``to`` first. An agent here sees what it was asked to review.
- ``rihma_review_report`` (write): the agent files its findings report, signed as the agent for the server's operator.
  It is parsed and its evidence checked once, kept masked with its sha256, and answers the review's ask. It decides
  nothing: a person accepts or dismisses each finding in the cockpit.

``rihma_handoff`` already takes ``change`` RW-0001 (kernel/agent_bridge.py): the brief with the review's section.
"""

from __future__ import annotations

from typing import Any

from kernel import agent_review as ar


def register(ns: dict[str, Any]) -> None:
    """Add the tools to the server's table and their handlers to its class (``ns``: mcp/server.py's globals)."""
    p, pid_arg = ns["_p"], ns["PID_ARG"]
    ns["TOOLS"].update({
        "rihma_reviews": {"title": "Agent reviews", "read": True,
                          "params": {"pid": pid_arg, "to": p("Agent name (yours first).", required=False, limit=41)},
                          "description": "Agent reviews in a project with state, scope, ask, and waits_for; "
                                         "fetch brief with rihma_handoff."},
        "rihma_review_report": {"title": "File a findings report", "read": False,
                                "params": {"pid": pid_arg, "review": p("Review id (RW-0001).", limit=12),
                                           "report": p("Findings report (JSON or Markdown).", limit=ar.MAX_REPORT),
                                           "agent": p("Agent name.", required=False, limit=41),
                                           "harness": p("Harness and version.", required=False, limit=80)},
                                "description": "File a review findings report, signed for operator; "
                                               "evidence checked read-only; person decides changes."},
    })
    ns["WRITE_ROUTES"]["rihma_review_report"] = "post_agent_review_report"
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]

    def reviews(self: Any, pid: str, to: str | None = None) -> dict[str, Any]:
        project = self._project(pid)
        rows = ar.listed(project)
        want = str(to or "").strip().lower()
        rows.sort(key=lambda r: r["to"] != want)
        keep = ("id", "state", "title", "text", "requirements", "to", "machine", "ask", "message", "waits_for", "at")
        return {"project": pid, "reviews": [{k: r.get(k) for k in keep} | {
            "headline": (r.get("report") or {}).get("headline")} for r in rows]}

    def review_report(self: Any, pid: str, review: str, report: str, agent: str | None = None,
                      harness: str | None = None) -> dict[str, Any]:
        project = self._project(pid)
        self._module_on("rihma_review_report", pid)
        self._granted(pid)
        try:
            out = ar.file_report(project, review, report, via="mcp", person=self.person, persona=self.persona,
                                 agent=(agent or None), harness=harness)
        except (ValueError, KeyError) as exc:
            raise tool_error(str(exc.args[0] if isinstance(exc, KeyError) and exc.args else exc)) from None
        return {"review": out["review"]["id"], "report": out["report"], "findings": out["findings"],
                "signed": self._signed(project, "review_report", out["review"]["id"]),
                "note": "Filed. A person accepts or dismisses each finding in the cockpit's Agent reviews."}

    cls.tool_reviews = reviews
    cls.tool_review_report = review_report


__all__ = ["register"]
