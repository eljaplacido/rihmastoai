"""The cockpit's routes for what kind of problem a project is, Cynefin as advice only (FR-CYN1).

- ``GET /api/projects/<pid>/cynefin``: the rule's proposal with its reasons and posture, the last confirmation and
  the shadow agreement measure ("not measured" until enough confirmations); it records nothing;
- ``POST /api/projects/<pid>/cynefin/confirm``: a person keeps or changes the proposal (``domain``, ``note``), signed
  and ledgered as ``cynefin_confirmed``; nothing is routed, gated or blocked by it.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import cynefin
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
ROUTES = [
    ("GET", rf"/api/projects/{PID}/cynefin", "get_project_cynefin"),
    ("POST", rf"/api/projects/{PID}/cynefin/confirm", "post_cynefin_confirm"),
]
Reply = tuple[int, dict[str, Any]]
NOT_HERE = "Rihmasto's own records are not a problem to classify: open a project"


class CynefinRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_project_cynefin(self, pid: str, **_: Any) -> Reply:
        if pid == FACTORY_PID:
            return 200, {"project": pid, "applies": False, "why": NOT_HERE}
        return 200, {"applies": True, **cynefin.view(self._project(pid))}

    def post_cynefin_confirm(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        if pid == FACTORY_PID:
            raise ValueError(NOT_HERE)
        project = self._project(pid)
        person, persona = self._who(body, pid)
        note = body.get("note")
        if note is not None and (not isinstance(note, str) or len(note) > 300):
            raise ValueError("note is text of at most 300 characters")
        return 200, cynefin.confirm(project, str(body.get("domain") or ""), person=person, persona=persona,
                                    note=note or "")
