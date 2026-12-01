"""The cockpit's routes for Insights per persona (kernel/insights_lens.py, FR-INS2), mixed into InsightsRoutes.

- ``GET /api/insights/lens?persona=&project=``: a persona's lens (its questions answered, each with its impact and
  action) and "Now vs should" across every area, for every project the person may see or for one;
- ``GET /api/projects/<pid>/playtest``: the project's play-test map (kernel/insights_playtest.py);
- ``POST /api/projects/<pid>/playtest`` ``{subsystem, verdict, notes, laws, person, persona}``: a play-test verdict,
  signed by a tester, product owner, developer or business owner, kept in the project's ledger
  (``playtest_recorded``); the project's own folder is never written;
- ``GET /api/projects/<pid>/infra``: what the project runs, where, and whether each part is checked
  (kernel/insights_infra.py).

The reads write nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import insights_infra, insights_lens, insights_playtest
from kernel import insights_scorecard  # noqa: F401  (registers Insights' scorecard columns and fixes, FR-INS2)
from kernel.people import PERSONAS

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
ROUTES = [
    ("GET", r"/api/insights/lens", "get_insights_lens"),
    ("GET", rf"/api/projects/{PID}/playtest", "get_playtest"),
    ("POST", rf"/api/projects/{PID}/playtest", "post_playtest"),
    ("GET", rf"/api/projects/{PID}/infra", "get_infra"),
]
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


class InsightsLensRoutes:
    """Mixed into InsightsRoutes: the Api has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict, pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_insights_lens(self, query: dict[str, Any], **_: Any) -> Reply:
        persona = str(query.get("persona") or "business_owner")
        if persona not in PERSONAS:
            raise _error(400, f"persona is one of {', '.join(PERSONAS)}")
        pid = str(query.get("project") or "").strip() or None
        project = self._project(pid) if pid else None
        if project is not None and pid.startswith("_"):
            raise _error(404, "Rihmasto's own records have no lens of their own: read it across projects")
        return 200, insights_lens.kept(self.factory, persona, project)

    def get_playtest(self, pid: str, **_: Any) -> Reply:
        return 200, insights_playtest.view(self._project(pid))

    def post_playtest(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        from cockpit import server

        project = self._project(pid)
        person, persona = self._who(body, pid)
        server._require_person(person, persona)
        laws = body.get("laws") if isinstance(body.get("laws"), list) else None
        try:
            out = insights_playtest.record(project, subsystem=str(body.get("subsystem") or "*"),
                                           verdict=str(body.get("verdict") or ""), notes=str(body.get("notes") or ""),
                                           laws=laws, person=person, persona=persona)
        except insights_playtest.PlaytestRefused as exc:
            raise _error(403 if "recorded as" in str(exc) else 400, str(exc)) from None
        return 200, out | {"playtest": insights_playtest.view(project)}

    def get_infra(self, pid: str, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        fresh = str((query or {}).get("fresh") or "") in ("1", "true")   # read again now, not the minute-old read
        return 200, insights_infra.read(self._project(pid), fresh=fresh)
