"""The cockpit's routes for a project's model versions (FR-MLO1, FR-MLO3).

Reads, no approval:
- ``GET /api/projects/<pid>/model-versions``: the register (kernel/model_versions.py ``view``): each version with its
  datasets and their cards, run record, evaluation report, model card and eval gate; what runs in production, what a
  rollback restores, who may do what; and the drift reading (kernel/model_drift.py ``read``).

Writes, signed by a person and persona (the kernel checks who may):
- ``POST .../model-versions/register`` ``{record}``: a training run's record (app/run_record.py writes one), as a
  candidate;
- ``POST .../model-versions/<n>/promote`` ``{to, reason}``: to staging, then production, when its eval gate holds;
- ``POST .../model-versions/rollback`` ``{reason}``: the previous production version back, in one step;
- ``POST .../model-versions/<n>/measure`` ``{value, source}``: a re-measured evaluation;
- ``POST .../model-versions/drift-check``: read the drift and, when it drifts, file the retrain proposal.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
VERSION = r"(?P<version>\d{1,6})"
BASE = rf"/api/projects/{PID}/model-versions"
ROUTES = [
    ("GET", BASE, "get_model_versions"),
    ("POST", rf"{BASE}/register", "post_model_version_register"),
    ("POST", rf"{BASE}/rollback", "post_model_version_rollback"),
    ("POST", rf"{BASE}/drift-check", "post_model_drift_check"),
    ("POST", rf"{BASE}/{VERSION}/promote", "post_model_version_promote"),
    ("POST", rf"{BASE}/{VERSION}/measure", "post_model_version_measure"),
]
Reply = tuple[int, dict[str, Any]]


class ModelVersionsRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_model_versions(self, pid: str, **_: object) -> Reply:
        from kernel import model_drift, model_versions

        project = self._project(pid)
        return 200, {**model_versions.view(project), "drift": model_drift.read(self.factory, project)}

    def post_model_version_register(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import model_versions

        project = self._project(pid)
        person, persona = self._who(body, pid)
        record = body.get("record")
        if not isinstance(record, dict):
            raise ValueError("record is the run record a training run wrote (app/run_record.py), as an object")
        return 201, model_versions.register(project, record, person=person, persona=persona)

    def post_model_version_promote(self, pid: str, version: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import model_versions

        project = self._project(pid)
        person, persona = self._who(body, pid)
        return 200, model_versions.promote(project, int(version), str(body.get("to") or ""), person=person,
                                           persona=persona, reason=str(body.get("reason") or ""))

    def post_model_version_rollback(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import model_versions

        project = self._project(pid)
        person, persona = self._who(body, pid)
        return 200, model_versions.rollback(project, person=person, persona=persona,
                                            reason=str(body.get("reason") or ""))

    def post_model_version_measure(self, pid: str, version: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import model_versions

        project = self._project(pid)
        person, persona = self._who(body, pid)
        return 200, model_versions.measure(project, int(version), body.get("value"), person=person,
                                           persona=persona, source=str(body.get("source") or ""))

    def post_model_drift_check(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import model_drift

        project = self._project(pid)
        person, persona = self._who(body, pid)
        return 200, model_drift.check(self.factory, project, person=person, persona=persona)
