"""The cockpit's routes for board variants and the discipline board (FR-STA2).

Reads, no approval:

- ``GET /api/board/variant``: the platform default (every project) with the presets and who may change it;
- ``GET /api/projects/<pid>/board/variant``: the variant that applies to the project and whether it is its own or the
  platform default;
- ``GET /api/projects/<pid>/board/disciplines``: the discipline board: per discipline its cards per column and
  owners, the needs between disciplines, a heartbeat per discipline and its handbook (kernel/discipline_board.py).

Writes, signed by a person as a product owner, developer or IT (kernel/board_variants.py):

- ``PUT /api/board/variant`` ``{variant, preset, disciplines}``: the platform default, on Rihmasto's own record;
- ``PUT /api/projects/<pid>/board/variant`` ``{variant, preset, disciplines, scope, inherit}``: this project only
  (``scope`` platform sets every project's default from here; ``inherit`` drops the project's own choice).
"""

from __future__ import annotations

import re
from typing import Any

from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
ROUTES = [
    ("GET", r"/api/board/variant", "get_board_variant_platform"),
    ("PUT", r"/api/board/variant", "put_board_variant_platform"),
    ("GET", rf"/api/projects/{PID}/board/variant", "get_board_variant"),
    ("PUT", rf"/api/projects/{PID}/board/variant", "put_board_variant"),
    ("GET", rf"/api/projects/{PID}/board/disciplines", "get_board_disciplines"),
]
UNLOCKED = {"get_board_disciplines"}     # it reads the project's folders (git, files): outside the write lock
Reply = tuple[int, dict[str, Any]]
NOT_HERE = {"applies": False, "why": "a board variant is a project's: open a project, or set every project's default"}
FIELDS = ("variant", "preset", "disciplines", "inherit")


class BoardVariantRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_board_variant_platform(self, **_: object) -> Reply:
        from kernel import board_variants

        return 200, board_variants.get(self.factory)

    def put_board_variant_platform(self, body: dict[str, Any], **_: object) -> Reply:
        from kernel import board_variants

        person, persona = self._who(body, FACTORY_PID)
        fields = {k: body[k] for k in FIELDS if k in body and k != "inherit"}
        return 200, board_variants.set_variant(self.factory, None, fields, person=person, persona=persona,
                                               scope="platform")

    def get_board_variant(self, pid: str, **_: object) -> Reply:
        from kernel import board_variants

        if pid == FACTORY_PID:
            return 200, board_variants.get(self.factory) | {"project": pid, **NOT_HERE}
        return 200, board_variants.get(self.factory, self._project(pid))

    def put_board_variant(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import board_variants

        scope = str(body.get("scope") or "project")
        project = None if pid == FACTORY_PID else self._project(pid)
        person, persona = self._who(body, FACTORY_PID if scope == "platform" or project is None else pid)
        if project is None and scope != "platform":
            raise ValueError(NOT_HERE["why"])
        fields = {k: body[k] for k in FIELDS if k in body}
        return 200, board_variants.set_variant(self.factory, project, fields, person=person, persona=persona,
                                               scope=scope)

    def get_board_disciplines(self, pid: str, query: dict[str, Any] | None = None, **_: object) -> Reply:
        from kernel import discipline_board

        if pid == FACTORY_PID:
            return 200, {"project": pid, **NOT_HERE}
        q = query or {}
        persona = str(q.get("persona") or "").strip() or None
        person = str(q.get("person") or "").strip() or None
        return 200, discipline_board.view(self._project(pid), persona=persona, person=person)


__all__ = ["ROUTES", "UNLOCKED", "BoardVariantRoutes"]
