"""The cockpit's routes for folders no project claims (FR-PRT1-AC-4; kernel/unclaimed_folders.py).

- ``GET /api/folders/unclaimed``: the folders where work happened lately that no project has as its folder or a part,
  each with its guess and its question. Reads only (``?days=`` sets the window, 1 to 90);
- ``POST /api/folders/unclaimed/dismiss``: a person says a folder is not a project, signed on the platform (it is one
  list for every project) and logged in the factory's ledger.

Adding a folder as a part is the project's own route (POST /api/projects/<pid>/parts); adopting it is New project.
"""

from __future__ import annotations

from typing import Any

from kernel import unclaimed_folders
from kernel.learn import FACTORY_PID

ROUTES = [
    ("GET", r"/api/folders/unclaimed", "get_unclaimed_folders"),
    ("POST", r"/api/folders/unclaimed/dismiss", "post_unclaimed_dismiss"),
]
# Reading session folders and repositories beside the projects' takes a moment: it never holds the write lock.
UNLOCKED = {"get_unclaimed_folders"}
Reply = tuple[int, dict[str, Any]]


class UnclaimedRoutes:
    """Mixed into the cockpit's Api: it has ``factory`` and ``_who``."""

    factory: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_unclaimed_folders(self, query: dict[str, str] | None = None, **_: object) -> Reply:
        raw = (query or {}).get("days") or ""
        days = int(raw) if raw.isdigit() and 1 <= int(raw) <= 90 else unclaimed_folders.DAYS
        return 200, unclaimed_folders.candidates(self.factory, days=days)

    def post_unclaimed_dismiss(self, body: dict[str, Any], **_: object) -> Reply:
        person, persona = self._who(body, FACTORY_PID)
        path = body.get("path")
        if not isinstance(path, str) or not path.strip() or len(path) > 1000:
            raise ValueError("path names the folder that is not a project")
        reason = body.get("reason") if isinstance(body.get("reason"), str) else ""
        return 200, unclaimed_folders.dismiss(self.factory, path, person=person, persona=persona, reason=reason)
