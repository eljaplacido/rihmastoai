"""The cockpit's routes for re-reading a project's folder map and for store budgets (FR-DAT2-AC-1, AC-4..6).

Reads, no approval:

- ``GET /api/data/budgets``: every store of the home and every project's folder against its budget, each said
  platform-wide or this project only, worst first, with what it tells and what to do (kernel/store_budgets.py).

Writes, signed by a person and persona (the kernel checks who may):

- ``POST /api/projects/<pid>/data/material/reread``: the folder map read again where its code lives now
  (kernel/data_reread.py); a folder not on this computer is a 400 saying it is not measured;
- ``PUT /api/data/budgets``: a budget set by IT or operations, for a store or every project (platform-wide, kept in
  the home) or for one project (kept in its records): {bytes, store?, project?}.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.canon import DecisionRefused
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
ROUTES = [
    ("POST", rf"/api/projects/{PID}/data/material/reread", "post_data_material_reread"),
    ("GET", r"/api/data/budgets", "get_data_budgets"),
    ("PUT", r"/api/data/budgets", "put_data_budgets"),
]
UNLOCKED = {"get_data_budgets"}
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


class DataBudgetRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def post_data_material_reread(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import data_reread, data_sources

        project = self._project(pid)
        person, persona = self._who(body, pid)
        try:
            out = data_reread.reread_material(project, person=person, persona=persona)
        except DecisionRefused:
            raise
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        return 200, out | {"source": data_sources.one(project, "material")}

    def get_data_budgets(self, **_: object) -> Reply:
        from kernel import store_budgets

        return 200, store_budgets.against(self.factory)

    def put_data_budgets(self, body: dict[str, Any], **_: object) -> Reply:
        from kernel import store_budgets

        project = str(body.get("project") or "").strip() or None
        if project is not None:
            self._project(project)
        person, persona = self._who(body, project or FACTORY_PID)
        size = body.get("bytes")
        if isinstance(size, str):
            size = store_budgets.parse_size(size) or (int(size) if size.isdigit() else None)
        store = str(body.get("store") or "").strip() or None
        try:
            out = store_budgets.set_budget(self.factory, size=size, person=person, persona=persona,  # type: ignore
                                           store=store, project=project)
        except DecisionRefused:
            raise
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        return 200, out | {"budgets": store_budgets.against(self.factory)}


__all__ = ["ROUTES", "UNLOCKED", "DataBudgetRoutes"]
