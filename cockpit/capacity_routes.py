"""The cockpit's routes for capacity and shared quotas (FR-F1, FR-QTA1), and which project needs attention
(FR-STA1-AC-15).

- ``GET /api/capacity``: the yield scheduler's proposal per lane, the reliability per model, the mode in force
  (platform-wide and each project's own) and the shared quota's leases (kernel/yield_sched.py,
  kernel/shared_quota.py). Reading writes nothing;
- ``POST /api/capacity/mode`` ``{mode, project?, person, persona}``: IT sets shadow or applied, platform-wide or for
  one project; signed and recorded in the factory's ledger (``capacity_mode_set``, ``capacity_proposed``);
- ``POST /api/capacity/quota`` ``{resource, slots, shared?, person, persona}``: IT sets a shared resource's slots (and
  the shared folder); signed and recorded (``shared_quota_set``);
- ``GET /api/attention?persona=&project=``: the projects ranked by real problems, each with its reasons and
  first next step (kernel/attention.py). Reading only.

The two writes are IT's (``NEEDS`` IT_ONLY, cockpit/solo_routes.py); a solo home's one person may. A refusal is a 400
in plain words.
"""

from __future__ import annotations

from typing import Any

from kernel.learn import FACTORY_PID

ROUTES = [
    ("GET", r"/api/capacity", "get_capacity"),
    ("POST", r"/api/capacity/mode", "post_capacity_mode"),
    ("POST", r"/api/capacity/quota", "post_capacity_quota"),
    ("GET", r"/api/attention", "get_projects_attention"),
]
UNLOCKED = {"get_capacity", "get_projects_attention"}
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit.server import ApiError

    return ApiError(status, message)


class CapacityRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_who`` and ``_project``."""

    factory: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_capacity(self, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        from kernel import shared_quota, yield_sched

        window = str((query or {}).get("window") or yield_sched.WINDOW)
        if window not in ("24h", "7d", "30d", "all"):
            raise _error(400, "window is one of 24h, 7d, 30d, all")
        return 200, yield_sched.read(self.factory, window) | {"quota": shared_quota.view(self.factory)}

    def post_capacity_mode(self, body: dict[str, Any], **_: Any) -> Reply:
        from cockpit import server
        from kernel import yield_sched

        person, persona = self._who(body, FACTORY_PID)
        server._require_person(person, persona)
        project = str(body.get("project") or "").strip() or None
        try:
            return 200, yield_sched.set_mode(self.factory, str(body.get("mode") or ""), person=person,
                                             persona=persona, project=project)
        except yield_sched.CapacityRefused as exc:
            raise _error(400, str(exc)) from None

    def post_capacity_quota(self, body: dict[str, Any], **_: Any) -> Reply:
        from cockpit import server
        from kernel import shared_quota

        person, persona = self._who(body, FACTORY_PID)
        server._require_person(person, persona)
        slots = body.get("slots")
        if not isinstance(slots, int) or isinstance(slots, bool):
            raise _error(400, "slots is a whole number")
        shared = body.get("shared")
        if shared is not None and (not isinstance(shared, str) or len(shared) > 400):
            raise _error(400, "shared is a folder path of at most 400 characters")
        try:
            return 200, shared_quota.set_quota(self.factory, str(body.get("resource") or ""), slots, person=person,
                                               persona=persona, shared=shared or None)
        except (shared_quota.QuotaRefused, OSError) as exc:
            raise _error(400, str(exc)) from None

    def get_projects_attention(self, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        from kernel import attention
        from kernel.people import PERSONAS

        query = query or {}
        persona = str(query.get("persona") or "").strip() or None
        if persona is not None and persona not in PERSONAS:
            raise _error(400, f"persona is one of {', '.join(PERSONAS)}")
        pid = str(query.get("project") or "").strip()
        project = self._project(pid) if pid and pid != FACTORY_PID else None
        return 200, attention.needs_attention(self.factory, persona, project)


__all__ = ["ROUTES", "UNLOCKED", "CapacityRoutes"]
