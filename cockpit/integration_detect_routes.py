"""The cockpit's routes for what a project's code connects to that its plan does not declare (FR-ITD1-AC-9;
kernel/integration_detect.py). Mixed into cockpit/itdata_routes.py ``ItDataRoutes``.

- ``GET /api/projects/<pid>/integrations/detected``: detected but not declared, declared but not seen, matched, the
  project's own faces, the dismissed ones and what could not be measured and why. Reads only;
- ``POST /api/projects/<pid>/integrations/detected/<key>/declare``: declare the item's proposal on the open plan
  (``name`` may rename it), or file it as a change once the plan is compiled. Signed;
- ``POST /api/projects/<pid>/integrations/detected/<key>/dismiss``: not an integration to declare, with a ``reason``.
  Signed, kept and logged.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote

from kernel import integration_detect as detect
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
# a detected item's key, such as setting:ORDERS_DB, as sent or URL-encoded (setting%3AORDERS_DB): unquoted below
KEY = r"(?P<item>[A-Za-z0-9][A-Za-z0-9_:.%-]{0,90})"
ROUTES = [
    ("GET", rf"/api/projects/{PID}/integrations/detected", "get_integrations_detected"),
    ("POST", rf"/api/projects/{PID}/integrations/detected/{KEY}/declare", "post_integration_detected_declare"),
    ("POST", rf"/api/projects/{PID}/integrations/detected/{KEY}/dismiss", "post_integration_detected_dismiss"),
]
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


class IntegrationDetectRoutes:
    """Mixed into the cockpit's Api (through ItDataRoutes): it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _detected_project(self, pid: str) -> Any:
        if pid == FACTORY_PID:
            raise _error(400, "Rihmasto's own records have no code of their own: open a project")
        return self._project(pid)

    def get_integrations_detected(self, pid: str, **_: Any) -> Reply:
        if pid == FACTORY_PID:      # Rihmasto's own records: no code, so nothing is detected and nothing measured
            return 200, {"project": pid, "detected_not_declared": [], "declared_not_seen": [], "matched": [],
                         "faces": [], "dismissed": [], "plan_open": False,
                         "not_measured_why": ["Rihmasto's own records have no code of their own: open a project"]}
        return 200, detect.compare(self._detected_project(pid))

    def post_integration_detected_declare(self, pid: str, item: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._detected_project(pid)
        person, persona = self._who(body, pid)
        try:
            return 200, detect.declare_from(project, unquote(item), person=person, persona=persona,
                                            reason=_text(body, "reason", 300), name=_text(body, "name", 40) or None)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None

    def post_integration_detected_dismiss(self, pid: str, item: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._detected_project(pid)
        person, persona = self._who(body, pid)
        try:
            return 200, detect.dismiss(project, unquote(item), reason=_text(body, "reason", 300), person=person,
                                       persona=persona)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
