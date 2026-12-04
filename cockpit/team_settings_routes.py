"""The cockpit's routes for a team's own settings (kernel/team_settings.py, D-0029, FR-TM8).

- ``GET /api/teams/<team>/settings``: the team's enforcement grid, models per role and default roads, each with where it
  comes from (the team, all teams, the shipped default), the choices, and the team's projects that override it;
- ``POST /api/teams/<team>/settings/preview``: what a change would do, in lines; it records nothing;
- ``POST /api/teams/<team>/settings``: the change (``enforcement``: levels, reviewers, preset; ``models``: role to
  ``model@endpoint`` or ``inherit``; ``roads``: environment to road or ``inherit``), signed, with a ``reason`` when a
  level is loosened; IT in a team, the person working alone at once;
- ``POST /api/teams/<team>/settings/undo``: the earlier settings back exactly.
"""

from __future__ import annotations

from typing import Any

from kernel import team_settings as ts
from kernel import team_settings_view as view
from kernel.learn import FACTORY_PID

TID = r"(?P<tid>[a-z0-9][a-z0-9-]{0,60})"
ROUTES = [
    ("GET", rf"/api/teams/{TID}/settings", "get_team_settings"),
    ("POST", rf"/api/teams/{TID}/settings/preview", "post_team_settings_preview"),
    ("POST", rf"/api/teams/{TID}/settings", "post_team_settings"),
    ("POST", rf"/api/teams/{TID}/settings/undo", "post_team_settings_undo"),
]
Reply = tuple[int, dict[str, Any]]


def _parts(body: dict[str, Any]) -> dict[str, Any]:
    for key in ts.PARTS:
        if body.get(key) is not None and not isinstance(body[key], dict):
            raise ValueError(f"{key} is an object")
    return {key: body.get(key) for key in ts.PARTS}


def _reason(body: dict[str, Any]) -> str:
    value = body.get("reason")
    if value is not None and (not isinstance(value, str) or len(value) > 300):
        raise ValueError("reason is text of at most 300 characters")
    return (value or "").strip()


class TeamSettingsRoutes:
    """Mixed into the cockpit's Api: it has ``factory`` and ``_who``."""

    factory: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_team_settings(self, tid: str, **_: Any) -> Reply:
        return 200, view.describe(self.factory, tid)

    def post_team_settings_preview(self, tid: str, body: dict[str, Any], **_: Any) -> Reply:
        _, persona = self._who(body, FACTORY_PID)
        return 200, ts.preview(self.factory, tid, persona=persona, **_parts(body))

    def post_team_settings(self, tid: str, body: dict[str, Any], **_: Any) -> Reply:
        person, persona = self._who(body, FACTORY_PID)
        out = ts.set(self.factory, tid, person=person, persona=persona, reason=_reason(body), **_parts(body))
        return 200, {**out, "view": view.describe(self.factory, tid)}

    def post_team_settings_undo(self, tid: str, body: dict[str, Any], **_: Any) -> Reply:
        person, persona = self._who(body, FACTORY_PID)
        return 200, {**ts.undo(self.factory, tid, person=person, persona=persona),
                     "view": view.describe(self.factory, tid)}
