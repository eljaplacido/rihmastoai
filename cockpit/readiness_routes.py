"""The cockpit's routes for readiness now vs should (FR-RDY1) and each tab's own comparison (FR-TAB1).

- ``GET /api/projects/<pid>/readiness``: the six areas, each now, should, why, where it is set and the next step;
- ``GET /api/readiness``: every project's areas, worst first, and what is set for all projects;
- ``GET /api/readiness/preview?area=&level=&project=``: what a change would do before it is made; it records nothing;
- ``PUT /api/readiness/expectations``: a person sets what every project (no ``project``) or one project should have,
  signed with their reason; ``inherit`` gives the area back to the wider scope;
- ``PUT /api/projects/<pid>/readiness/expectations``: the same for the project named in the path;
- ``POST /api/readiness/expectations/undo``: the last change in that scope, put back, signed;
- ``GET /api/projects/<pid>/compare?view=``: a tab's records against its target, in the scorecard's grid shape.

Reads never write. Rihmasto's own records (``_factory``) answer ``applies: false``.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import readiness_override as ro
from kernel import readiness_score, tab_compare
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
ROUTES = [
    ("GET", rf"/api/projects/{PID}/readiness", "get_project_readiness"),
    ("GET", r"/api/readiness", "get_readiness"),
    ("GET", r"/api/readiness/preview", "get_readiness_preview"),
    ("PUT", r"/api/readiness/expectations", "put_readiness_expectations"),
    ("PUT", rf"/api/projects/{PID}/readiness/expectations", "put_project_readiness_expectations"),
    ("POST", r"/api/readiness/expectations/undo", "post_readiness_undo"),
    ("GET", rf"/api/projects/{PID}/compare", "get_project_compare"),
]
Reply = tuple[int, dict[str, Any]]
NOT_HERE = "Rihmasto's own records are not a project: readiness is read per project"


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value.strip()


class ReadinessRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _readiness_scope(self, pid: str | None) -> Any:
        return None if not pid or pid == FACTORY_PID else self._project(pid)

    def get_project_readiness(self, pid: str, **_: Any) -> Reply:
        if pid == FACTORY_PID:
            return 200, {"project": pid, "applies": False, "why": NOT_HERE}
        return 200, {"applies": True, **readiness_score.table(self.factory, self._project(pid))}

    def get_readiness(self, **_: Any) -> Reply:
        return 200, readiness_score.across(self.factory)

    def get_readiness_preview(self, query: dict[str, Any], **_: Any) -> Reply:
        project = self._readiness_scope(query.get("project") or None)
        if not query.get("area") or not query.get("level"):     # nothing named yet: what may be named, not a 400
            from kernel.readiness import AREAS, LEVELS

            return 200, {"changes": False, "moves": [], "areas": list(AREAS), "levels": [*LEVELS, ro.INHERIT],
                         "said": "name an area and a level (?area=docs&level=basic) to see what would move"}
        return 200, ro.preview(self.factory, project, query.get("area"), query.get("level"))

    def _set(self, pid: str | None, body: dict[str, Any]) -> Reply:
        project = self._readiness_scope(pid)
        person, persona = self._who(body, project.pid if project is not None else FACTORY_PID)
        return 200, ro.set_level(self.factory, project, body.get("area"), body.get("level"), person=person,
                                 persona=persona, reason=_text(body, "reason", 300))

    def put_readiness_expectations(self, body: dict[str, Any], **_: Any) -> Reply:
        return self._set(_text(body, "project", 90) or None, body)

    def put_project_readiness_expectations(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        if pid == FACTORY_PID:
            raise ValueError("what every project should have is set at /api/readiness/expectations")
        return self._set(pid, body)

    def post_readiness_undo(self, body: dict[str, Any], **_: Any) -> Reply:
        project = self._readiness_scope(_text(body, "project", 90) or None)
        person, persona = self._who(body, project.pid if project is not None else FACTORY_PID)
        return 200, ro.undo(self.factory, project, person=person, persona=persona)

    def get_project_compare(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        return 200, tab_compare.compare(self._project(pid) if pid != FACTORY_PID else _Own(pid),
                                        str(query.get("view") or ""))


class _Own:
    """Rihmasto's own records, for a comparison that says it does not apply."""

    def __init__(self, pid: str) -> None:
        self.pid = pid
