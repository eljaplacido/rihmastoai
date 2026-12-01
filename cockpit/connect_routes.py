"""The cockpit's routes for what is connected and what is needed (kernel/connect_*.py, FR-CNX1).

Reads (they write nothing):

- ``GET /api/connect``: every connection of the platform (with the coding agents, machines and code host), every
  project against what it needs connected, what is needed first, the mode, the credentials by name and the stores;
- ``GET /api/projects/<pid>/connect``: the same for one project, with its data flow and what each agent may reach.

Writes, each signed by a person and persona (with access enforced, on the project the body names, else on the
factory) and recorded in the ledger:

- ``POST /api/connect/test`` ``{item, project?}``: one connection tested now, its result kept. Outside the write lock:
  it may wait on a machine that does not answer, with a short timeout;
- ``POST /api/connect/disconnect`` ``{item, project?, reason?}``: Rihmasto's own entries removed (a coding agent's
  hooks and MCP server in one folder, Cursor's server, a machine of the list), or IT's Turn off for the rest;
  409 says where else it is changed;
- ``POST /api/connect/machine`` ``{project, name?, address?}``: the machine the project's code comes from added to
  Rihmasto's own list;
- ``PUT /api/connect/mode`` ``{mode, project?}``: audit only or apply, for one project or the platform.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import connect_actions as actions
from kernel import connect_view as views
from kernel import itdata_actions
from kernel.learn import FACTORY_PID
from kernel.people import PERSONAS

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
ROUTES = [
    ("GET", r"/api/connect", "get_connect"),
    ("GET", rf"/api/projects/{PID}/connect", "get_project_connect"),
    ("POST", r"/api/connect/test", "post_connect_test"),
    ("POST", r"/api/connect/disconnect", "post_connect_disconnect"),
    ("POST", r"/api/connect/machine", "post_connect_machine"),
    ("PUT", r"/api/connect/mode", "put_connect_mode"),
]
UNLOCKED = {"post_connect_test"}
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value.strip()


def _persona(query: dict[str, Any]) -> str | None:
    return str(query["persona"]) if query.get("persona") in PERSONAS else None


class ConnectRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _connect_target(self, body: dict[str, Any]) -> tuple[Any, str]:
        """The project the body names (or None: the platform), and the id access signs on."""
        pid = _text(body, "project", 100)
        if not pid or pid == FACTORY_PID:
            return None, FACTORY_PID
        return self._project(pid), pid

    def _item(self, body: dict[str, Any]) -> str:
        item = _text(body, "item", 200)
        if not item:
            raise _error(400, "item names the connection (its id, such as machine:build-box or code:github)")
        return item

    def get_connect(self, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        return 200, views.platform(self.factory, _persona(query or {}))

    def get_project_connect(self, pid: str, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        if pid == FACTORY_PID:
            return 200, views.platform(self.factory, _persona(query or {}))
        return 200, views.project(self._project(pid), _persona(query or {}))

    def post_connect_test(self, body: dict[str, Any], **_: Any) -> Reply:
        project, pid = self._connect_target(body)
        item = self._item(body)
        person, persona = self._who(body, pid)
        try:
            return 200, actions.test(self.factory, item, person=person, persona=persona, project=project,
                                     role=_text(body, "role", 40) or None, reuse=body.get("as_needed") is True)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None

    def post_connect_disconnect(self, body: dict[str, Any], **_: Any) -> Reply:
        project, pid = self._connect_target(body)
        item = self._item(body)
        person, persona = self._who(body, pid)
        try:
            return 200, actions.disconnect(self.factory, item, person=person, persona=persona, project=project,
                                           reason=_text(body, "reason", 300))
        except (actions.NotHere, itdata_actions.NotHere) as exc:
            raise _error(409, str(exc)) from None
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None

    def post_connect_machine(self, body: dict[str, Any], **_: Any) -> Reply:
        project, pid = self._connect_target(body)
        if project is None:
            raise _error(400, "project names the project whose code's machine is registered")
        person, persona = self._who(body, pid)
        return 200, actions.register_machine(project, person=person, persona=persona,
                                             name=_text(body, "name", 41) or None,
                                             address=_text(body, "address", 200) or None,
                                             reach=_text(body, "reach", 10) or "ssh",
                                             labels=_text(body, "labels", 200) or None)

    def put_connect_mode(self, body: dict[str, Any], **_: Any) -> Reply:
        project, pid = self._connect_target(body)
        person, persona = self._who(body, pid)
        return 200, actions.set_mode(self.factory, _text(body, "mode", 10), person=person, persona=persona,
                                     project=project)


__all__ = ["ConnectRoutes", "ROUTES", "UNLOCKED"]
