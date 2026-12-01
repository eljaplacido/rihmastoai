"""The cockpit's route for the scorecard (kernel/scorecard.py, FR-SCO1): how projects stand now against what they
should have, by area.

- ``GET /api/scorecard?area=&project=&persona=``: every project the person may see (or ``project`` alone) by the
  columns of ``area``, or by one column per area when no area is named; the persona's columns lead. Reading
  writes nothing.
"""

from __future__ import annotations

from typing import Any

from cockpit.shape_routes import _error
from kernel import scorecard
from kernel.people import PERSONAS

ROUTES = [
    ("GET", r"/api/scorecard", "get_scorecard"),
]
Reply = tuple[int, dict[str, Any]]


class ScorecardRoutes:
    """Mixed into the cockpit's Api: it has ``factory`` (the projects this person may see) and ``_project``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_scorecard(self, query: dict[str, Any], **_: Any) -> Reply:
        area = str(query.get("area") or "").strip() or None
        pid = str(query.get("project") or "").strip() or None
        persona = str(query["persona"]) if query.get("persona") in PERSONAS else None
        if pid is not None:
            self._project(pid)   # 404, or 410 with who removed it, before any area is read
        try:
            return 200, scorecard.recent(self.factory, area=area, project=pid, persona=persona,
                                         fresh=str(query.get("fresh") or "") in ("1", "true"))
        except KeyError as exc:
            raise _error(400, str(exc.args[0]) if exc.args else "no such area") from None
