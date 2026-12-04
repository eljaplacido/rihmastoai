"""Read CI from the right repository, in the cockpit (FR-HLT2), chained from cockpit/health_routes.py.

- ``GET /api/projects/{pid}/checks/ci/matches``: the repository followed from the project's folder, else the GitHub
  repositories the signed-in account sees that have its name (kernel/checks/ci_repo_match.py); a read, with why
  when none can be read (gh missing or not signed in);
- ``POST /api/projects/{pid}/checks/{key}/repo`` ``{repo, how?, run?, person, persona}``: the CI check reads ``repo``
  (owner/name): enabled again with it, signed, ``check_repo_set`` on the ledger, then run once (``run: false`` skips
  the run).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import unquote

from cockpit.console_routes import PID

KEY = r"(?P<key>[a-z_]{2,20}(?::|%3[Aa])?[a-z0-9-]{0,31})"
ROUTES = [
    ("GET", rf"/api/projects/{PID}/checks/ci/matches", "get_ci_repo_matches"),
    ("POST", rf"/api/projects/{PID}/checks/{KEY}/repo", "post_check_repo"),
]
UNLOCKED = {"post_check_repo"}      # the run after it reads GitHub: never under the write lock
Reply = tuple[int, dict[str, Any]]


class CiRepoRoutes:
    """Mixed into the cockpit's Api (through HealthRoutes): it has ``_who`` and ``_health_project``."""

    def get_ci_repo_matches(self, pid: str, **_: object) -> Reply:
        from kernel.checks import ci_repo_match

        project = self._health_project(pid)  # type: ignore[attr-defined]
        return 200, {"project": pid, **ci_repo_match.matches(project)}

    def post_check_repo(self, pid: str, key: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import health_causes
        from kernel.checks import ci_repo_match

        project = self._health_project(pid)  # type: ignore[attr-defined]
        person, persona = self._who(body, pid)  # type: ignore[attr-defined]
        how = body.get("how") if isinstance(body.get("how"), str) else "named by a person"
        out = ci_repo_match.set_repo(project, unquote(key), str(body.get("repo") or ""), person=person,
                                     persona=persona, how=how, run=body.get("run") is not False)
        row = out.get("result") or {}
        said = f"{out['check']} now reads GitHub {out['repo']}" + (f": {row.get('verdict')}" if row else "")
        return 200, out | {"said": said, "rows": [r["check"] for r in health_causes.project_rows(project)]}


__all__ = ["CiRepoRoutes", "ROUTES", "UNLOCKED"]
