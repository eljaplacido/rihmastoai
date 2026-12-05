"""Insights from elsewhere over MCP (FR-INS4), registered by mcp/area_tools.py's ``ins`` block.

- ``rihma_insights_in`` (read): what came in for a project, by state, with each feed's read state. Only an accepted
  item's text is returned: an unvetted or dismissed item's body is an import no person accepted, and an agent never
  receives it (a body an agent never receives cannot instruct it).
- ``rihma_insight_offer`` (write): a coding agent offers one insight to a project. It arrives unvetted through the
  project's agent feed, signed as the agent for the server's named operator, at most 30 an hour per agent; a person
  accepts or dismisses it in the cockpit. It is never a decision and never becomes a requirement on its own.
"""

from __future__ import annotations

from typing import Any

from kernel.insight_import import push, view
from mcp.area_tools import refusing


def register(ns: dict[str, Any]) -> None:
    p, pid_arg = ns["_p"], ns["PID_ARG"]
    ns["TOOLS"].update({
        "rihma_insights_in": {"title": "Insights from elsewhere", "read": True,
                              "params": {"pid": pid_arg,
                                         "state": p("Filter state.", required=False, limit=16,
                                                    enum=["unvetted", "accepted", "dismissed", "duplicate"])},
                              "description": "Imported insights: counts, feeds, items by state "
                                             "(only accepted text shown)."},
        "rihma_insight_offer": {"title": "Offer an insight", "read": False,
                                "params": {"pid": pid_arg,
                                           "title": p("Short title.", limit=160),
                                           "text": p("What you noticed and why.", limit=8000),
                                           "kind": p("Kind.", required=False, limit=16,
                                                     enum=["idea", "risk", "finding", "question", "note"]),
                                           "area": p("Project area.", required=False, limit=80),
                                           "agent": p("Agent name.", required=False, limit=41)},
                                "description": "Offer an unvetted insight to a project; "
                                               "person accepts or dismisses it."},
    })
    ns["WRITE_ROUTES"]["rihma_insight_offer"] = "post_insights_paste"
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]

    def refused(fn: Any) -> Any:
        return refusing(fn, tool_error)

    def insights_in(self: Any, pid: str, state: str | None = None) -> dict:
        self._project(pid)
        got = view.project_view(self.kernel_factory, pid, state=state)
        items = [{k: v for k, v in i.items() if k != "text" or i.get("state") == "accepted"} for i in got["items"]]
        return {"project": pid, "counts": got["counts"], "feeds": got["feeds"], "items": items,
                "not_measured": got["not_measured"],
                "note": "Only an accepted item's text is returned: an unvetted or dismissed one is not the project's, "
                        "and its text is shown to a person in the cockpit."}

    def insight_offer(self: Any, pid: str, title: str, text: str, kind: str | None = None, area: str | None = None,
                      agent: str | None = None) -> dict:
        project = self._project(pid)
        self._module_on("rihma_insight_offer", pid)
        self._granted(pid)
        got = push.offer(self.kernel_factory, pid, {"title": title, "text": text, "kind": kind, "area": area},
                         agent=(agent or "agent").lower()[:41], operator=self.person)
        return got | {"signed": self._signed(project, "insight_offer", str(got.get("item") or ""))}

    for name, fn in (("rihma_insights_in", insights_in), ("rihma_insight_offer", insight_offer)):
        setattr(cls, "tool_" + name[len("rihma_"):], refused(fn))


__all__ = ["register"]
