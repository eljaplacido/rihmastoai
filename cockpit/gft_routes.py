"""The governance, feedback and teams build's cockpit routes (cockpit/area_routes.py block w5-gft).

- ``GET /api/research/sources``: the platform-wide catalogue of research sources (FR-RSH1);
- ``PUT /api/research/sources`` ``{sources, off}``: IT or the AI architect sets the sources added and the defaults
  turned off, signed;
- ``POST /api/projects/<pid>/research/schedule`` ``{topic}``: research on that topic every Monday, an automation
  owned by the signer (FR-RSH1);
- ``GET /api/projects/<pid>/telegram/replies``: the Telegram replies proposed as answers to the project's asks;
- ``POST /api/projects/<pid>/telegram/replies/<mid>/accept`` ``{answer?}``: a person accepts one as the answer of its
  asks, signed (FR-ITR1);
- ``GET /api/views/clarity``: how clear each view is, by the seven criteria (FR-CLR1). Reads files only.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
MID = r"(?P<mid>M-\d{1,6})"
ROUTES = [
    ("GET", r"/api/research/sources", "get_research_sources"),
    ("PUT", r"/api/research/sources", "put_research_sources"),
    ("POST", rf"/api/projects/{PID}/research/schedule", "post_research_schedule"),
    ("GET", rf"/api/projects/{PID}/telegram/replies", "get_telegram_replies"),
    ("POST", rf"/api/projects/{PID}/telegram/replies/{MID}/accept", "post_telegram_reply_accept"),
    ("GET", r"/api/views/clarity", "get_views_clarity"),
]
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


class GftRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_signer`` and ``_project``."""

    factory: Any

    # -- research sources and schedule (FR-RSH1) -------------------------------------------------------------

    def get_research_sources(self, **_: object) -> Reply:
        from kernel import research_sources

        return 200, research_sources.catalogue(self.factory)

    def put_research_sources(self, body: dict[str, Any], **_: object) -> Reply:
        from kernel import research_sources

        person, persona = self._signer(body, FACTORY_PID)  # type: ignore[attr-defined]
        try:
            return 200, research_sources.set_sources(self.factory, body.get("sources") or [], off=body.get("off"),
                                                     person=person, persona=persona)
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def post_research_schedule(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import research_auto
        from kernel.automations import AutomationRefused

        if pid != FACTORY_PID:
            self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 200, research_auto.schedule(self.factory, pid, topic=str(body.get("topic") or "integrations_radar"),
                                               person=person, persona=persona)
        except (AutomationRefused, ValueError) as exc:
            raise _error(400, str(exc)) from None

    # -- Telegram replies to asks (FR-ITR1) -------------------------------------------------------------------

    def get_telegram_replies(self, pid: str, **_: object) -> Reply:
        from kernel import telegram_threads

        return 200, {"project": pid, "replies": telegram_threads.replies(self._project(pid))}  # type: ignore[attr-defined]

    def post_telegram_reply_accept(self, pid: str, mid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import telegram_threads
        from kernel.asks import AskRefused
        from kernel.canon import DecisionRefused

        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 200, telegram_threads.accept(project, mid, person=person, persona=persona,
                                                answer=str(body.get("answer") or "") or None)
        except (telegram_threads.ReplyRefused, AskRefused, DecisionRefused, KeyError, ValueError) as exc:
            raise _error(400, str(exc)) from None

    # -- how clear each view is (FR-CLR1) -------------------------------------------------------------------

    def get_views_clarity(self, **_: object) -> Reply:
        from kernel import view_rubric

        rows = [r | {"fix": view_rubric.fix(r)} for r in view_rubric.score()]
        return 200, {"criteria": view_rubric.CRITERIA, "views": rows, "scope": "platform",
                     "unclear": sum(1 for r in rows if r["missing"])}
