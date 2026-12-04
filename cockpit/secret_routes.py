"""The secret scan's exclusions in the cockpit (FR-HLT2), chained from cockpit/health_routes.py.

- ``POST /api/projects/{pid}/checks/secrets/excludes`` ``{path, why, person, persona}``: a file or folder left out of
  the secret scan, signed with why, by a persona that judges secrets (kernel/checks/secret_exclude.py);
- ``POST /api/projects/{pid}/checks/secrets/excludes/revoke`` ``{path, why, person, persona}``: read again from the
  next scan on, signed with why.

Each answers with the project's exclusions as they stand, so Explain shows who left what out and why. A confirmed
secret's rotation needs no route of its own: the marks route (``post_check_secret_marks``) answers with it.
"""

from __future__ import annotations

from typing import Any

from cockpit.console_routes import PID

ROUTES = [
    ("POST", rf"/api/projects/{PID}/checks/secrets/excludes", "post_secret_exclude"),
    ("POST", rf"/api/projects/{PID}/checks/secrets/excludes/revoke", "post_secret_exclude_revoke"),
]
UNLOCKED: set[str] = set()
Reply = tuple[int, dict[str, Any]]


class SecretRoutes:
    """Mixed into the cockpit's Api (through HealthRoutes): it has ``_who`` and ``_health_project``."""

    def post_secret_exclude(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel.checks import secret_exclude

        project = self._health_project(pid)  # type: ignore[attr-defined]
        person, persona = self._who(body, pid)  # type: ignore[attr-defined]
        row = secret_exclude.exclude(project, body.get("path"), person=person, persona=persona, why=body.get("why"))
        return 200, {"excluded": row, "listed": secret_exclude.listed(project, "secrets"),
                     "said": f"{row['path']} is left out of the secret scan from its next run"}

    def post_secret_exclude_revoke(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from cockpit import server
        from kernel.checks import secret_exclude

        project = self._health_project(pid)  # type: ignore[attr-defined]
        person, persona = self._who(body, pid)  # type: ignore[attr-defined]
        try:
            row = secret_exclude.revoke(project, body.get("path"), person=person, persona=persona,
                                        why=body.get("why"))
        except KeyError as exc:
            raise server.ApiError(404, str(exc.args[0] if exc.args else exc)) from None
        return 200, {"revoked": row, "listed": secret_exclude.listed(project, "secrets"),
                     "said": f"{row['path']} is read by the secret scan again from its next run"}


__all__ = ["ROUTES", "SecretRoutes", "UNLOCKED"]
