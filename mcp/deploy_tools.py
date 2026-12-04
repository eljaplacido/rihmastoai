"""Followed deployments over MCP (FR-DPL3), registered on Rihma's MCP server through mcp/area_tools.py.

Reads: ``rihma_where_running`` (what is deployed where, health, drift, when it was read; across projects without a
pid) and ``rihma_running_changes`` (the commits not deployed yet, the feedback fixed in them, and whether a given
commit is live there: "is my fix deployed?").

Writes, signed as the server's operator and recorded (``mcp_write`` names the deployment, never its address):
``rihma_running_check`` (read it now) and ``rihma_running_follow`` (follow one with an address and GitHub or
version-endpoint readers only: an SSH reader runs a command on another machine and is added by a person in the
cockpit or on the command line, and an agent never marks an address private).
"""

from __future__ import annotations

import json
from typing import Any

NAME_LIMIT = 31


def register(ns: dict[str, Any]) -> None:
    p, pid_arg = ns["_p"], ns["PID_ARG"]
    name = {"name": p("Deployment name (e.g. web-prod).", limit=NAME_LIMIT)}
    ns["TOOLS"].update({
        "rihma_where_running": {"title": "Where each project runs", "read": True,
                                "params": {"pid": p("Project id (default: all).", required=False, limit=81)},
                                "description": "Followed deployments: environment, state, running version, "
                                               "drift, last read."},
        "rihma_running_changes": {"title": "Is my fix live there?", "read": True,
                                  "params": {"pid": pid_arg, **name,
                                             "commit": p("Commit SHA (7-40 hex).", required=False, limit=40)},
                                  "description": "Undeployed commits, fixed feedback in them, and whether "
                                                 "commit is live."},
        "rihma_running_check": {"title": "Read a followed place now", "read": False, "params": {"pid": pid_arg, **name},
                                "description": "Read a followed deployment now (up, version, drift), "
                                               "signed for operator."},
        "rihma_running_follow": {"title": "Follow where it runs", "read": False,
                                 "params": {"pid": pid_arg, **name,
                                            "environment": p("Environment (e.g. production).", limit=40),
                                            "url": p("Address (https://...).", required=False, limit=500),
                                            "readers": p("JSON list of GitHub/version readers.",
                                                         required=False, limit=2000)},
                                 "description": "Follow a deployment, signed for operator "
                                                "(GitHub/version readers only; SSH via cockpit/CLI)."},
    })
    ns["WRITE_ROUTES"].update({"rihma_running_check": "post_deployment_check",
                               "rihma_running_follow": "post_deployment"})
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]
    for tool, fn in _handlers().items():
        setattr(cls, "tool_" + tool, _refused(fn, tool_error))


def _refused(fn: Any, tool_error: type) -> Any:
    from mcp.area_tools import refusing

    return refusing(fn, tool_error)


def _handlers() -> dict[str, Any]:
    from kernel import deploy_drift, deploy_follow, deploy_view

    def writing(self: Any, tool: str, pid: str) -> Any:
        project = self._project(pid)
        self._module_on(tool, pid)
        self._granted(pid)
        return project

    def deployments(self: Any, pid: str | None = None) -> dict:
        if pid:
            out = deploy_view.describe(self._project(pid))
            return {"project": pid, "said": out["line"], "rows": out["rows"]}
        rows = deploy_view.across(self.factory)
        return {"rows": rows, "count": len(rows)}

    def deployment_changes(self: Any, pid: str, name: str, commit: str | None = None) -> dict:
        project = self._project(pid)
        spec = deploy_follow.get(project, name)
        if spec is None:
            raise ValueError(f"{pid} follows no deployment named {name!r}")
        row = next((r for r in deploy_view._rows(project) if r["id"] == f"followed:{name}"), {})
        deployed = (row.get("details") or {}).get("deployed")
        out = deploy_drift.changes(project, spec, deployed)
        if commit:
            out["live"] = deploy_drift.contains(project, commit, (deployed or {}).get("commit") or "")
        return out

    def deployment_check(self: Any, pid: str, name: str) -> dict:
        from kernel import deploy_ssh
        from kernel.checks import store

        project = writing(self, "rihma_running_check", pid)
        if deploy_follow.get(project, name) is None:
            raise ValueError(f"{pid} follows no deployment named {name!r}")
        with deploy_ssh.asked():                # signed for a person: read now, as the cockpit's Check now
            row = store.run(project, f"deployment:{name}", person=self.person, persona=self.persona, via="mcp")
        return {"project": pid, "deployment": name, "verdict": row["verdict"], "summary": row["summary"],
                "signed": self._signed(project, "deployment_check", name)}

    def deployment_follow(self: Any, pid: str, name: str, environment: str, url: str | None = None,
                          readers: str | None = None) -> dict:
        project = writing(self, "rihma_running_follow", pid)
        try:
            listed = json.loads(readers) if readers else []
        except ValueError:
            raise ValueError("readers is a JSON list of objects") from None
        if not isinstance(listed, list) or any(not isinstance(r, dict) or r.get("kind") == "ssh" for r in listed):
            raise ValueError("an SSH reader is added by a person in the cockpit or on the command line; readers is a "
                             "JSON list of GitHub or version address readers")
        if (deploy_follow.get(project, name) or {}).get("private"):
            raise ValueError(f"{name} is on a private network: a person changes it in the cockpit")
        fields = {"name": name, "environment": environment, "url": url, "readers": listed or None}
        out = deploy_follow.follow(project, {k: v for k, v in fields.items() if v is not None}, person=self.person,
                                   persona=self.persona)
        return {"project": pid, "deployment": name, "check": out["check"], "followed": out["followed"],
                "signed": self._signed(project, "deployment_follow", name)}

    return {"where_running": deployments, "running_changes": deployment_changes,       # tool_<name without rihma_>
            "running_check": deployment_check, "running_follow": deployment_follow}
