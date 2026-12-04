"""The cockpit's routes for the role views (FR-ROL1): what to do first per persona, the product owner's view and the
suggested links. All three are reads and write nothing:

- ``GET /api/projects/<pid>/matrix?persona=``: the open work in an Eisenhower matrix for that persona
  (kernel/eisenhower.py), each item with its reasons and the route that opens it;
- ``GET /api/projects/<pid>/product``: goals, epics and requirements with their roll-up, the backlog order and what
  waits on the product owner (kernel/product_view.py);
- ``GET /api/projects/<pid>/link-suggestions``: a suggested epic for each requirement and own item under no epic,
  each with its ``link_epic`` proposal (kernel/link_suggest.py); the link itself is the epic's signed route.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import eisenhower, link_suggest, product_view
from kernel.learn import FACTORY_PID
from kernel.people import PERSONAS

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
ROUTES = [
    ("GET", rf"/api/projects/{PID}/matrix", "get_matrix"),
    ("GET", rf"/api/projects/{PID}/product", "get_product"),
    ("GET", rf"/api/projects/{PID}/link-suggestions", "get_link_suggestions"),
]
Reply = tuple[int, dict[str, Any]]
NOT_HERE = {"measured": False, "why": "the role views are a product project's; open a project"}


class RolesRoutes:
    """Mixed into the cockpit's Api: it has ``_project``."""

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_matrix(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        persona = str(query["persona"]) if query.get("persona") in PERSONAS else "developer"
        if pid == FACTORY_PID:
            return 200, {"project": pid, "persona": persona, **NOT_HERE}
        return 200, eisenhower.matrix(self._project(pid), persona)

    def get_product(self, pid: str, **_: Any) -> Reply:
        if pid == FACTORY_PID:
            return 200, {"project": pid, **NOT_HERE}
        return 200, product_view.product(self._project(pid))

    def get_link_suggestions(self, pid: str, **_: Any) -> Reply:
        if pid == FACTORY_PID:
            return 200, {"project": pid, "suggestions": [], **NOT_HERE}
        return 200, link_suggest.suggest(self._project(pid))
