"""The cockpit's routes for insights from elsewhere (FR-INS3, FR-INS4).

- ``GET /api/insights-in``: across projects, how many wait to be vetted, the oldest wait, the feeds not read now;
- ``GET /api/projects/<pid>/insights-in`` (``?state=&feed=``): a project's card (``_factory``: the feeds for all
  projects and the unrouted items); ``GET …/insights-in/<IN-n>``: one item with its full text;
- ``POST /api/insight-feeds`` ``{project?, kind, label, path|machine|address|url, …}``: add a feed (no project: for
  all projects); ``…/<IF-n>/read`` (unlocked: a read takes its files' own locks, and may wait on a machine),
  ``…/stop``, ``…/token`` (shown once), ``…/token/revoke``: the project rides in the body, so a feed for all
  projects is done from chat as from a click;
- ``POST /api/projects/<pid>/insights-in/accept`` ``{ids, as}``, ``…/paste`` ``{text, format}``;
  ``POST /api/insights-in/dismiss`` ``{project?, ids, reason, note}``, ``POST /api/insights-in/route``
  ``{ids, project}``.

Every write is signed by a person and a persona (cockpit/solo_routes_areas.py says which), and refused where the
change module is off (the routes whose project rides in the body check it themselves). Reads are never refused.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import modules
from kernel.insight_import import PLATFORM, collect, feeds, inbox, push, vet, view
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
FEED = r"(?P<feed>IF-\d{1,5})"
ROUTES = [
    ("GET", r"/api/insights-in", "get_insights_in_all"),
    ("GET", rf"/api/projects/{PID}/insights-in", "get_insights_in"),
    ("POST", r"/api/insight-feeds", "post_insight_feed"),
    ("POST", rf"/api/insight-feeds/{FEED}/read", "post_insight_feed_read"),
    ("POST", rf"/api/insight-feeds/{FEED}/stop", "post_insight_feed_stop"),
    ("POST", rf"/api/insight-feeds/{FEED}/token", "post_insight_token"),
    ("POST", rf"/api/insight-feeds/{FEED}/token/revoke", "post_insight_token_revoke"),
    ("POST", rf"/api/projects/{PID}/insights-in/accept", "post_insights_accept"),
    ("POST", r"/api/insights-in/dismiss", "post_insights_dismiss"),
    ("POST", rf"/api/projects/{PID}/insights-in/paste", "post_insights_paste"),
    ("POST", r"/api/insights-in/route", "post_insights_route"),
]
UNLOCKED = {"post_insight_feed_read"}     # a read may wait on a machine: its writes take their own file locks
Reply = tuple[int, dict[str, Any]]


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value.strip()


class InsightsInRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``server``, ``_project`` and ``_who``."""

    factory: Any
    server: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _holder_of(self, body: dict[str, Any], route: str) -> str:
        """The project a body names (none: all projects), checked as seen, and the module's check on it."""
        pid = _text(body, "project", 81) or PLATFORM
        if pid != PLATFORM:
            self._project(pid)
        modules.require_route(self.factory, route, None if pid == PLATFORM else pid)
        return pid

    def _base(self) -> tuple[str, bool]:
        public = getattr(self.server, "public_origin", None)
        return (public or getattr(self, "request_origin", "") or getattr(self.server, "origin", "")), bool(public)

    # -- reads -----------------------------------------------------------------------------------------------

    def get_insights_in_all(self, **_: Any) -> Reply:
        return 200, view.across(self.factory) | {"platform": view.project_view(self.factory, PLATFORM)}

    def get_insights_in(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        if pid != PLATFORM:
            self._project(pid)
        state = str(query.get("state") or "") or None
        if state is not None and state not in (*inbox.STATES, "duplicate"):
            raise ValueError("state is unvetted, accepted, dismissed or duplicate")
        return 200, view.project_view(self.factory, pid, state=state, feed=str(query.get("feed") or "") or None)

    # -- feeds -----------------------------------------------------------------------------------------------

    def post_insight_feed(self, body: dict[str, Any], **_: Any) -> Reply:
        pid = self._holder_of(body, "post_insight_feed")
        person, persona = self._who(body, pid)
        fields = {k: body[k] for k in ("kind", "label", "path", "machine", "address", "ref", "url", "token_env",
                                       "schedule") if isinstance(body.get(k), str)}
        return 201, feeds.add(self.factory, pid, fields, person=person, persona=persona)

    def post_insight_feed_read(self, feed: str, body: dict[str, Any], **_: Any) -> Reply:
        pid = self._holder_of(body, "post_insight_feed_read")
        person, persona = self._who(body, pid)
        return 200, collect.read(self.factory, pid, feed, person=person, persona=persona, via="asked", force=True)

    def post_insight_feed_stop(self, feed: str, body: dict[str, Any], **_: Any) -> Reply:
        pid = self._holder_of(body, "post_insight_feed_stop")
        person, persona = self._who(body, pid)
        return 200, feeds.stop(self.factory, pid, feed, person=person, persona=persona)

    def post_insight_token(self, feed: str, body: dict[str, Any], **_: Any) -> Reply:
        pid = self._holder_of(body, "post_insight_token")
        person, persona = self._who(body, pid)
        days = body.get("days")
        if days is not None and (isinstance(days, bool) or not isinstance(days, int)):
            raise ValueError("days is a whole number")
        base, public = self._base()
        return 201, push.make_token(self.factory, pid, feed, person=person, persona=persona, days=days, base=base,
                                    public=public)

    def post_insight_token_revoke(self, feed: str, body: dict[str, Any], **_: Any) -> Reply:
        pid = self._holder_of(body, "post_insight_token_revoke")
        person, persona = self._who(body, pid)
        return 200, push.revoke_token(self.factory, pid, feed, _text(body, "token", 20), person=person,
                                      persona=persona)

    # -- vetting ---------------------------------------------------------------------------------------------

    def post_insights_accept(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        self._project(pid)
        person, persona = self._who(body, pid)
        return 200, vet.accept(self.factory, pid, body.get("ids"), person=person, persona=persona,
                               as_=_text(body, "as", 16) or "change")

    def post_insights_dismiss(self, body: dict[str, Any], **_: Any) -> Reply:
        pid = self._holder_of(body, "post_insights_dismiss")
        person, persona = self._who(body, pid)
        return 200, vet.dismiss(self.factory, pid, body.get("ids"), person=person, persona=persona,
                                reason=_text(body, "reason", 32), note=_text(body, "note", 300))

    def post_insights_paste(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        self._project(pid)
        person, persona = self._who(body, pid)
        fmt = _text(body, "format", 8) or None
        return 201, inbox.paste(self.factory, pid, _text(body, "text", 64 * 1024), person=person, persona=persona,
                                fmt=fmt)

    def post_insights_route(self, body: dict[str, Any], **_: Any) -> Reply:
        to = _text(body, "project", 81)
        if not to or to == PLATFORM:
            raise ValueError("name the project to send them to")
        self._project(to)
        modules.require_route(self.factory, "post_insights_route", to)
        person, persona = self._who(body, to)
        return 200, vet.route(self.factory, body.get("ids"), to=to, person=person, persona=persona)


__all__ = ["InsightsInRoutes", "ROUTES", "UNLOCKED"]
