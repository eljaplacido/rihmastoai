"""The cockpit's routes for what proves each control (FR-BIZ1-AC-12), the Integrations view's detected line
(FR-ITD1-AC-10) and the ledger's activity for its chart (FR-VIZ3-AC-2). All reads; none writes.

- ``GET /api/projects/<pid>/attestation/control?id=ai-act:art14``: the control's status, the records behind it, what
  is missing with its step; an unknown control answers ``found: false`` with the controls there are;
- ``GET /api/projects/<pid>/integrations/summary``: detected in the code, declared, not declared, declared but not
  seen, or not measured with why;
- ``GET /api/projects/<pid>/activity``: the ledger's records per day by kind and its decisions per person.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import evidence_controls, runviz_data
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
ROUTES = [
    ("GET", rf"/api/projects/{PID}/attestation/control", "get_attestation_control"),
    ("GET", rf"/api/projects/{PID}/integrations/summary", "get_integrations_summary"),
    ("GET", rf"/api/projects/{PID}/activity", "get_project_activity"),
]
Reply = tuple[int, dict[str, Any]]


class EvidenceRoutes:
    """Mixed into the cockpit's Api: it has ``factory`` and ``_project``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _own_or(self, pid: str) -> Any:
        if pid == FACTORY_PID:
            from kernel.learn import factory_project

            return factory_project(self.factory, create=False)
        return self._project(pid)

    def get_attestation_control(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        project = self._own_or(pid)
        if project is None:
            return 200, {"project": pid, "found": False, "why": "Rihmasto has no records of its own yet"}
        wanted = str(query.get("id") or "")
        try:
            return 200, {"found": True, **evidence_controls.drill(project, wanted)}
        except LookupError as exc:
            return 200, {"project": pid, "found": False, "control": wanted, "why": str(exc).strip("'\""),
                         "controls": [c["control"] for c in evidence_controls.controls(project)]}

    def get_integrations_summary(self, pid: str, **_: Any) -> Reply:
        if pid == FACTORY_PID:
            return 200, {"project": pid, "applies": False, "why": "Rihmasto's own records have no code of their own"}
        from kernel import integration_detect

        return 200, {"project": pid, "applies": True,
                     **evidence_controls.detected_summary(integration_detect.compare(self._project(pid)))}

    def get_project_activity(self, pid: str, **_: Any) -> Reply:
        project = self._own_or(pid)
        if project is None:
            return 200, {"project": pid, "records": 0, "days": [], "decisions": [], "kinds": [], "intact": True,
                         "undated": 0, "why": "Rihmasto has no records of its own yet"}
        return 200, runviz_data.activity(project)
