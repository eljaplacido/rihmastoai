"""MCP tools for a project's official copy on another machine (FR-MCH1-AC-7), registered by mcp/area_tools.py.

- ``rihma_official_copy`` (read): where a project's official copy is, its read state, when the machine was last
  seen, its head, branches, recent commits and work in progress counts; the fix steps but never the drafted ask;
- ``rihma_machines`` (read): every machine with how it is reached, its system and agents, when it was last seen and
  the projects whose official copy it holds, plus what the other areas say of it (kernel/machine_parts.py); never
  an address;
- ``rihma_read_official_copy`` (write): read it now from its machine, signed with the server's person and persona
  (``machine_copy_read_asked`` on record): read-only on that machine, it writes only Rihmasto's own records.
"""

from __future__ import annotations

from typing import Any

from kernel import machine_copy, machine_fetch, machine_parts, machines

READ_TIMEOUT = 120


def _copy_view(project: Any) -> dict[str, Any]:
    d = machine_copy.describe(project)
    read = {k: v for k, v in d["read"].items() if k != "draft"}
    return {"project": d["project"], "title": d["title"], "scope": d["scope"], "movers": d["movers"],
            "official": {k: d["official"][k] for k in ("machine", "path", "where", "since", "recorded")},
            "read": read}


def machines_view(factory: Any) -> dict[str, Any]:
    """The machines list as MCP gives it: no address, last seen and the official copies each holds."""
    held = machine_copy.held_by(factory)
    rows = []
    for m in machines.listed(factory):
        rows.append({"name": m["name"], "reach": m.get("reach"), "os": m.get("os") or "unknown",
                     "agents": list(m.get("agents") or []), "aliases": list(m.get("aliases") or []),
                     "last_seen": machine_copy.last_seen(factory, m["name"]),
                     "official_copies": [{"project": h["project"], "title": h["title"], "path": h["path"]}
                                         for h in held.get(m["name"], [])],
                     "parts": machine_parts.parts(factory, m)})
    return {"machines": rows, "scope": "platform", "editors": list(machines.editors(factory))}


def register(ns: dict[str, Any]) -> None:
    """Add the three tools to the server's table and their handlers to its class (``ns``: the server's globals)."""
    pid_arg = ns["PID_ARG"]
    ns["TOOLS"].update({
        "rihma_official_copy": {"title": "Where a project's official copy is", "read": True,
                                "params": {"pid": pid_arg},
                                "description": "Where a project's official copy lives (this computer or another "
                                               "machine and the folder there), when it was last read over ssh or "
                                               "why it was not (not measured, last seen), its head, branches, "
                                               "recent commits and the counts of its work in progress."},
        "rihma_machines": {"title": "Machines and what they hold", "read": True, "params": {},
                           "description": "The machines your agents and working copies are on: how each is reached, "
                                          "its system and agents, when it was last seen and the projects whose "
                                          "official copy it holds. Never an address."},
        "rihma_read_official_copy": {"title": "Read the official copy now", "read": False,
                                     "params": {"pid": pid_arg},
                                     "description": "Read a project's official copy on its machine now, read-only "
                                                    "there (its branches fetched into Rihmasto's own copy, what is "
                                                    "not committed counted), signed as this server's operator."},
    })
    ns["WRITE_ROUTES"]["rihma_read_official_copy"] = "post_copy_read"
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]

    def official_copy(self: Any, pid: str) -> dict[str, Any]:
        return _copy_view(self._project(pid))

    def machines_tool(self: Any) -> dict[str, Any]:
        return machines_view(self.kernel_factory)

    def read_official_copy(self: Any, pid: str) -> dict[str, Any]:
        project = self._project(pid)
        self._module_on("rihma_read_official_copy", pid)
        self._granted(pid)
        copy = machine_copy.on_machine(project)
        if copy is None:
            raise tool_error(f"{pid}'s official copy is on this computer: nothing to read over ssh")
        project.log(machine_fetch.ASKED, {"machine": copy["machine"], "person": self.person,
                                          "persona": self.persona, "via": "mcp"})
        machine_fetch.refresh(project, force=True, timeout=READ_TIMEOUT)
        return _copy_view(project)

    cls.tool_official_copy = official_copy
    cls.tool_machines = machines_tool
    cls.tool_read_official_copy = read_official_copy


__all__ = ["machines_view", "register"]
