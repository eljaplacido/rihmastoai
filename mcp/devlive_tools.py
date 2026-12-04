"""Rihma's MCP tools for development as it happens on every machine (FR-DEV3, FR-DEV4).

- ``rihma_dev_now`` (read): who works on what, where, now: every machine, or one project's view.
- ``rihma_dev_machines`` (read): each machine's reading level, why, and the way up.
- ``rihma_dev_report`` (write): an agent connected to this server reports its own step on **this** computer, as the
  server's person; the event goes into this computer's development buffer (kernel/devlive_store.py), never a ledger,
  and the answer says what was stored. A harness this computer reads from its transcripts is not stored twice.

Registered by mcp/area_tools.py (``MODULES.append("mcp.devlive_tools")``), built as mcp/bridge_tools.py.
"""

from __future__ import annotations

from typing import Any

from kernel import devlive_contract

WINDOWS = ["now", "24h", "7d"]


def _tools(p: Any, pid_arg: dict[str, Any]) -> dict[str, Any]:
    optional_pid = dict(pid_arg, required=False)
    return {
        "rihma_dev_now": {"title": "Development now", "read": True,
                          "params": {"pid": optional_pid,
                                     "window": p("now, 24h or 7d (default 24h).", required=False,
                                                 limit=4, enum=WINDOWS)},
                          "description": "Coding agent sessions across machines (or one project): branch, step, "
                                         "tests, WIP; unreadable parts say not measured."},
        "rihma_dev_machines": {"title": "Development on each machine", "read": True, "params": {},
                               "description": "Each machine's reading level, why, and how to read it."},
        "rihma_dev_report": {"title": "Report a development step", "read": False,
                             "params": {"pid": pid_arg,
                                        "event": p("Event kind.", limit=24, enum=list(devlive_contract.EVENTS)),
                                        "summary": p("One-line summary (redacted).", required=False, limit=400),
                                        "files": p("Changed files, comma-separated.", required=False, limit=2000),
                                        "test_command": p("Test command.", required=False, limit=400),
                                        "test_outcome": p("Test outcome.", required=False, limit=8,
                                                          enum=["passed", "failed", "unknown"]),
                                        "session": p("Session id.", required=False, limit=80),
                                        "harness": p("Tool name.", required=False, limit=40)},
                             "description": "Report a step on this computer to Development now "
                                            "(buffer only, not a ledger record)."},
    }


def _handlers(ns: dict[str, Any]) -> dict[str, Any]:
    tool_error = ns["ToolError"]

    def dev_now(self, pid: str | None = None, window: str | None = None) -> dict:
        from kernel import devlive_across, devlive_view

        if pid:
            return devlive_view.project_view(self._project(pid), window=window or "24h")
        return devlive_across.across(self.kernel_factory, window=window or "24h", persona=self.persona)

    def dev_machines(self) -> dict:
        from kernel import devlive

        return {"machines": devlive.machines_view(self.kernel_factory)}

    def dev_report(self, pid: str, event: str, summary: str | None = None, files: str | None = None,
                   test_command: str | None = None, test_outcome: str | None = None, session: str | None = None,
                   harness: str | None = None) -> dict:
        from kernel import (
            devlive_report,  # the same as POST /api/projects/<pid>/devlive/report (CO-14)
        )

        project = self._project(pid)
        self._module_on("rihma_dev_report", pid)
        self._granted(project.pid)          # a write: the operator's persona granted there when access is enforced
        fields = {"event": event, "summary": summary, "files": files, "test_command": test_command,
                  "test_outcome": test_outcome, "session": session, "harness": harness}
        try:
            return devlive_report.report(self.kernel_factory, project, fields, person=self.person, source="mcp")
        except devlive_contract.Refused as exc:
            raise tool_error(f"refused: {exc}") from None

    return {"dev_now": dev_now, "dev_machines": dev_machines, "dev_report": dev_report}


def register(ns: dict[str, Any]) -> None:
    """Add the tools to the server's table and their handlers to its class."""
    ns["TOOLS"].update(_tools(ns["_p"], ns["PID_ARG"]))
    ns["WRITE_ROUTES"]["rihma_dev_report"] = "post_devlive_report"    # the cockpit's own write into the buffer
    from mcp.area_tools import refusing

    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]
    for name, fn in _handlers(ns).items():
        setattr(cls, "tool_" + name, refusing(fn, tool_error))


__all__ = ["register"]
