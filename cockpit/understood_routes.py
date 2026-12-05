"""The cockpit's routes for what Rihmasto understood across projects (FR-UND1, FR-ASK1-AC-41), where a project lives
and which project a folder is (FR-WHR1-AC-7). All reads; none writes.

- ``GET /api/understood?persona=``: every live project in the persona's lens (developer, risk or the business), its
  biggest gap and the route that closes it, the projects with a gap first;
- ``GET /api/projects/<pid>/where``: one panel of folders, origin, branches, machines, CI, deploy, sessions and what
  Rihmasto cannot see, each with its source;
- ``GET /api/where?folder=``: the project a folder belongs to through the folder index, the most specific folder
  first; only for a folder the cockpit may read for that persona, and it never lists the disk.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import understanding_chat, where_view
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
ROUTES = [
    ("GET", r"/api/understood", "get_understood"),
    ("GET", rf"/api/projects/{PID}/where", "get_project_where"),
    ("GET", r"/api/where", "get_where"),
]
Reply = tuple[int, dict[str, Any]]


class UnderstoodRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``access``, ``identity``, ``_project`` and ``_sign``."""

    factory: Any
    access: Any
    identity: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _sign(self, person: str, persona: str, pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_understood(self, query: dict[str, Any], **_: Any) -> Reply:
        return 200, understanding_chat.summary(self.factory, str(query.get("persona") or "developer")[:40])

    def get_project_where(self, pid: str, **_: Any) -> Reply:
        if pid == FACTORY_PID:
            return 200, {"project": pid, "applies": False, "measured": False, "folders": [], "cannot_see": [],
                         "why": "Rihmasto's own records live in its home; open a project to see where it lives"}
        return 200, {"applies": True, **where_view.view(self._project(pid))}

    def _where_persona(self, query: dict[str, Any]) -> str:
        from kernel import solo as ksolo
        from kernel import source_guard

        asked = str(query.get("persona") or "").strip()[:40]
        if not getattr(self, "access", None) or not self.access.enforced:
            return asked or "developer"
        held = ksolo.held(self.access, getattr(self, "identity", None), FACTORY_PID)
        if asked:
            if asked in held:
                return asked
            self._sign("", asked, FACTORY_PID)
        return ksolo.decide_as(source_guard.READERS, held) or (held[0] if held else "none")

    def get_where(self, query: dict[str, Any], **_: Any) -> Reply:
        return 200, where_view.which(self.factory, str(query.get("folder") or "")[:400], self._where_persona(query))
