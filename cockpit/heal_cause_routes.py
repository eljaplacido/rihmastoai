"""The cockpit's routes for incidents by cause (kernel/incident_causes.py, FR-HEAL1-AC-14), mixed into HealRoutes.

- ``GET /api/incidents/causes[?project=]``: the open incidents grouped by cause (else by class), worst first, each
  with its projects, age, what still fails on its last run and whether it can be resolved now. Reading only.
- ``POST /api/incidents/causes/<group>/resolve`` ``{note, anyway?, ids?, project?, person, persona}``: every open
  incident of the group (of ``project`` only, when given: what that project's view showed) resolved with one
  signature; an incident whose check still fails is left out with why (409 when nothing
  could be resolved), unless ``anyway`` with a note.
"""

from __future__ import annotations

from typing import Any

from kernel import incident_causes

GROUP = r"(?P<group>(?:cause|class)\.[a-z0-9_]{1,60})"
ROUTES = [
    ("GET", r"/api/incidents/causes", "get_incident_causes"),
    ("POST", rf"/api/incidents/causes/{GROUP}/resolve", "post_incidents_cause_resolve"),
]
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


class HealCauseRoutes:
    """Mixed into HealRoutes: the Api has ``factory``, ``_project`` and ``_heal_signer``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _heal_signer(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - HealRoutes'
        raise NotImplementedError

    def get_incident_causes(self, query: dict[str, Any], **_: object) -> Reply:
        pid = str(query.get("project") or "").strip() or None
        if pid and pid != "_factory":
            self._project(pid)
        rows = incident_causes.groups(self.factory, pid=pid)
        return 200, {"project": pid, "groups": rows, "line": incident_causes.line(rows)}

    def post_incidents_cause_resolve(self, group: str, body: dict[str, Any], **_: object) -> Reply:
        pid = str(body.get("project") or "").strip() or None
        if pid and pid != "_factory":
            self._project(pid)
        person, persona = self._heal_signer(body, pid)
        ids = body.get("ids") if isinstance(body.get("ids"), list) else None
        try:
            out = incident_causes.resolve(self.factory, group, person=person, persona=persona,
                                          note=str(body.get("note") or "")[:500], anyway=body.get("anyway") is True,
                                          ids=[str(i) for i in ids] if ids else None, project=pid)
        except LookupError as exc:
            raise _error(404, str(exc)) from None
        except incident_causes.CauseRefused as exc:
            raise _error(403 if "not a person" in str(exc) else 409, str(exc)) from None
        return 200, out | {"project": pid, "groups": incident_causes.groups(self.factory, pid=pid)}
