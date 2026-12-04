"""Which project a folder is, and how ready a project is, over MCP (FR-WHR1-AC-7, FR-RDY1), registered on Rihma's
MCP server through mcp/area_tools.py.

- ``rihma_which_project`` (read): the project a folder belongs to, through the folder index with the most specific
  folder first (kernel/where_view.py ``which``), so an agent started in any folder finds its project id before calling
  the other tools; or none, with the step. Only for a folder the cockpit may read for the server's persona; it never
  lists the disk;
- ``rihma_where`` (read): where a project lives: its folders, origin, branches, CI, deploy, sessions and what Rihmasto
  cannot see;
- ``rihma_readiness`` (read): each area now against what the project should have, with why and where it is set.
"""

from __future__ import annotations

from typing import Any

from kernel import readiness_score, where_view


def register(ns: dict[str, Any]) -> None:
    """Add the three read tools to the server's table and their handlers to its class (``ns``: the server's globals)."""
    p, pid_arg = ns["_p"], ns["PID_ARG"]
    ns["TOOLS"].update({
        "rihma_which_project": {
            "title": "Which project is this folder", "read": True,
            "params": {"folder": p("The folder, such as the one the agent was started in.", limit=400)},
            "description": "The project a folder belongs to (its id, title, the project's folder it matched and "
                           "how), the most specific folder first; or none, with the step: add it as a part or adopt "
                           "it. Call it first to find the project id the other tools take. It records nothing."},
        "rihma_where": {
            "title": "Where a project lives", "read": True, "params": {"pid": pid_arg},
            "description": "A project's folders (on this computer or the machine they are on), origin, default, "
                           "adopted and current branches, CI with its runners, deploy targets, agent sessions and "
                           "what Rihmasto cannot see, each with its source. It records nothing."},
        "rihma_readiness": {
            "title": "How ready a project is", "read": True, "params": {"pid": pid_arg},
            "description": "Tests, CI, deploy, docs, security and structure: each level now against what the project "
                           "should have, why (its kind and maturity), where that is set and the next step. Not "
                           "measured is said, never 0. It records nothing."},
    })
    cls = ns["RihmaMCP"]

    def which_project(self: Any, folder: str) -> dict[str, Any]:
        return where_view.which(self.factory, folder, self.persona)

    def where(self: Any, pid: str) -> dict[str, Any]:
        return where_view.view(self._project(pid), sessions=False)

    def readiness(self: Any, pid: str) -> dict[str, Any]:
        return readiness_score.table(self.factory, self._project(pid))

    cls.tool_which_project = which_project
    cls.tool_where = where
    cls.tool_readiness = readiness
