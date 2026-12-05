"""Cloud and remote agents' outputs over MCP (FR-CLD1, FR-CLD2), registered on Rihma's MCP server with one line
(mcp/area_tools.py).

Reads: ``rihma_cloud_outputs`` (a project's view: what cloud agents opened, pushed and committed, each output's state
and whose turn it is; titles masked, no bodies) and ``rihma_cloud_waiting`` (every project's outputs waiting on a
person, from what the follow kept). Write: ``rihma_cloud_follow`` (read and record now), signed by the server's
person and persona. No MCP tool comments on a pull request: a reply is a person's act in the cockpit, the command line
or Ask Rihma.
"""

from __future__ import annotations

from typing import Any

from kernel import cloud_agents, cloud_follow
from kernel.redteam.masking import mask


def _safe(o: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in o.items() if k not in ("last_comment",)}
    if out.get("title"):
        out["title"] = mask(str(out["title"]))
    return out


def register(ns: dict[str, Any]) -> None:
    """Add the tools to the server's table and their handlers to its class (``ns``: the server's globals)."""
    p, pid_arg = ns["_p"], ns["PID_ARG"]
    window = {"window": p("Optional: 24h (default), 7d or 30d.", required=False, limit=4,
                          enum=list(cloud_agents.WINDOWS))}
    ns["TOOLS"].update({
        "rihma_cloud_outputs": {"title": "Cloud agents' outputs", "read": True, "params": {"pid": pid_arg, **window},
                                "description": "What cloud and remote agents (Copilot, Codex, Claude Code on the web, "
                                               "bots) did on a project: each pull request, pushed branch and commit, "
                                               "its state, CI, review and whose turn it is, with the rule that named "
                                               "the agent. What could not be read is said, never counted as 0."},
        "rihma_cloud_waiting": {"title": "Agent outputs waiting on a person", "read": True, "params": {},
                                "description": "Every project's cloud agent outputs waiting on a person (a review, "
                                               "a merge), newest first, from what the last follow kept."},
        "rihma_cloud_follow": {"title": "Follow the cloud agents now", "read": False, "params": {"pid": pid_arg},
                               "description": "Read what the project's cloud agents did now: what is new or changed is "
                                              "recorded, posted in the agent channel, and answers the asks that "
                                              "waited on it. Signed with this server's person and persona."},
    })
    ns["WRITE_ROUTES"]["rihma_cloud_follow"] = "post_cloud_follow"
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]

    def outputs(self: Any, pid: str, window: str | None = None) -> dict[str, Any]:
        v = cloud_agents.view(self._project(pid), window or "24h")
        return v | {"outputs": [_safe(o) for o in v["outputs"]]}

    def waiting(self: Any) -> dict[str, Any]:
        return cloud_agents.across(self.kernel_factory)

    def follow(self: Any, pid: str) -> dict[str, Any]:
        project = self._project(pid)
        self._module_on("rihma_cloud_follow", pid)
        self._granted(pid)
        return cloud_follow.follow(project, person=self.person, persona=self.persona, via="mcp")

    from mcp.area_tools import refusing

    for name, fn in (("rihma_cloud_outputs", outputs), ("rihma_cloud_waiting", waiting),
                     ("rihma_cloud_follow", follow)):
        setattr(cls, "tool_" + name.removeprefix("rihma_"), refusing(fn, tool_error))     # the server calls tool_<name>


__all__ = ["register"]
