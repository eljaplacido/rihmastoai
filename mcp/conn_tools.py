"""Test connection over MCP (FR-RCH2, FR-RCH3), registered on Rihma's MCP server through mcp/area_tools.py.

- ``rihma_test_connection`` (read): one read-only test of a typed connection, as the cockpit's Test connection and
  ``rihmasto reach`` run it (kernel/conn_test.py): the state (works, needs a fix, not measured), the verdict, the fix
  steps for that system and, for a machine, the drafted ask. The policy uses the server's persona; nothing is kept;
- ``rihma_connections`` (read): a project's typed connections (kernel/conn_places.py) with each one's last kept
  test. Nothing is tested.

The server redacts holdout content from every answer, as for every other tool.
"""

from __future__ import annotations

from typing import Any

from kernel import conn_places, conn_test
from kernel.conn_policy import ConnRefused


def register(ns: dict[str, Any]) -> None:
    """Add the two tools to the server's table and their handlers to its class (``ns``: the server's globals)."""
    p, pid_arg = ns["_p"], ns["PID_ARG"]
    ns["TOOLS"].update({
        "rihma_test_connection": {
            "title": "Test a connection", "read": True,
            "params": {"value": p("Target: user@host, https://, repo, folder, host:port, github, machine, or upstream.",
                                  limit=2000),
                       "kind": p("Kind (default auto).", required=False, limit=12, enum=list(conn_test.KINDS)),
                       "pid": p("Project id (needed for upstream).", required=False, limit=81),
                       "place": p("Cockpit field; applies its policy.", required=False, limit=40,
                                  enum=sorted(conn_places.PLACES))},
            "description": "Read-only test of a typed connection: works, needs a fix, or not measured. "
                           "Records nothing."},
        "rihma_connections": {
            "title": "A project's typed connections", "read": True, "params": {"pid": pid_arg},
            "description": "Project's typed connections with last kept test; runs no test."},
    })
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]

    def test_connection(self: Any, value: str, kind: str | None = None, pid: str | None = None,
                        place: str | None = None) -> dict[str, Any]:
        project = self._project(pid) if pid else None
        try:
            return conn_test.test(self.factory, value, kind=kind or "auto", place=place, project=project,
                                  persona=self.persona, key="mcp:" + self.person)
        except ConnRefused as exc:
            raise tool_error(str(exc)) from None

    def connections(self: Any, pid: str) -> dict[str, Any]:
        rows = conn_places.public(conn_places.project_connections(self._project(pid)))
        return {"project": pid, "rows": rows}

    cls.tool_test_connection = test_connection
    cls.tool_connections = connections
