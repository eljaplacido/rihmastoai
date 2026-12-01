"""The cockpit's routes for fixes and batch apply (F2, FR-FIX1; kernel/fixes.py, kernel/fixes_hub.py).

- GET /api/fixes (``?project=<pid>``, ``?limit=<n>``) reads the suggestion hub: every area's fixes, one per project
  and cause, most important first, each with its impact and evidence. It writes nothing.
- POST /api/fixes/apply ``{fixes: [id], projects?: [pid], skip?: [{fix, project}], person, persona}`` applies them,
  signed once. Each project's operation runs as a click on its own route would: the same module and archive checks
  and the same route, signed with the persona that route needs among those the person holds on that project
  (cockpit/solo_routes.py), so a person's rights are checked project by project. A refusal on one project is said
  and the others go on. Its progress is live under the factory's "fixes" job (kernel/progress.py).
"""

from __future__ import annotations

from typing import Any

from kernel import fixes as kfixes
from kernel import fixes_hub
from kernel import progress as kprogress
from kernel.learn import FACTORY_PID, factory_project

ROUTES = [
    ("GET", r"/api/fixes", "get_fixes"),
    ("POST", r"/api/fixes/apply", "post_fixes_apply"),
]
Reply = tuple[int, dict[str, Any]]
MAX_FIXES = 50


def _words(value: Any, name: str, limit: int = 200) -> list[str] | None:
    """A list of short words as sent, or None when not sent; anything else is refused."""
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > limit or not all(isinstance(v, str) for v in value):
        from cockpit import server

        raise server.ApiError(400, f"{name} is a list of ids")
    return [v.strip() for v in value if v.strip()]


class FixesRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``access``, ``identity``, ``_project`` and ``_who``."""

    factory: Any

    def get_fixes(self, query: dict[str, Any], **_: object) -> Reply:
        pid = str(query.get("project") or "").strip()
        project = self._project(pid) if pid and pid != FACTORY_PID else None  # type: ignore[attr-defined]
        raw = str(query.get("limit") or "")
        return 200, fixes_hub.view(self.factory, project, int(raw) if raw.isdigit() and len(raw) < 4 else None)

    def post_fixes_apply(self, body: dict[str, Any], **_: object) -> Reply:
        """Apply the fixes named, on their projects (or these), signed once; each project checked on its own."""
        from cockpit import server

        person, persona = self._who(body, None)  # type: ignore[attr-defined]
        server._require_person(person, persona)
        ids = _words(body.get("fixes"), "fixes", MAX_FIXES) or []
        projects = _words(body.get("projects"), "projects")
        skip = body.get("skip") if isinstance(body.get("skip"), list) else []
        rep = kprogress.register(kprogress.key_for(factory_project(self.factory), "fixes"),
                                 kprogress.Reporter("fixes", "Applying the suggested fixes"))
        return 200, kfixes.apply(self.factory, ids, person=person, persona=persona, run=self._fix_run,
                                 projects=projects, skip=skip, progress=rep)

    def _fix_run(self, op: str, pid: str, args: dict[str, Any], person: str, persona: str) -> dict[str, Any]:
        """One operation on one project, through its own route and that route's checks; FixRefused when refused."""
        from cockpit import server
        from kernel import assistant_ops

        if not assistant_ops.needs_project(op):
            args = {**args, "project": pid}
        req = assistant_ops.call(op, args, pid)
        found = server._route(req["method"], req["path"])
        if found is None or req["method"] == "GET" or found[1] == "post_fixes_apply":
            raise kfixes.FixRefused(f"{op} is not a write a fix can make")
        match, name = found
        groups = match.groupdict()
        body = {**req["body"], "person": person, "persona": persona, "as_needed": True}
        try:
            server.kmodules.require_route(self.factory, name, groups.get("pid"))
            server.refuse_archived(self.factory, name, groups.get("pid"))
            body = server.ksolo_routes.as_needed(self, name, groups, body)
            status, out = getattr(self, name)(body=body, query={}, **groups)
        except server.ApiError as exc:
            raise kfixes.FixRefused(exc.message) from None
        except OSError as exc:
            if exc.errno is not None:      # the system's failure (a full disk): the batch stops, said as such
                raise
            raise kfixes.FixRefused(str(exc)) from None
        if status >= 400:
            raise kfixes.FixRefused(str((out or {}).get("error") or f"refused ({status})"))
        return out if isinstance(out, dict) else {}


__all__ = ["FixesRoutes", "ROUTES"]
