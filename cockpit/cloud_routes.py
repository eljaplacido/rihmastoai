"""The cockpit's routes for cloud and remote agents' outputs (FR-CLD1, FR-CLD2).

- ``GET /api/projects/<pid>/cloud?window=24h|7d|30d``: the view (kernel/cloud_agents.py), recording nothing;
- ``GET /api/projects/<pid>/cloud/output?id=pr-12``: one output with its trail;
- ``GET /api/projects/<pid>/cloud/identities``: who counts as an agent, by scope, and who may change each;
- ``GET /api/cloud?window=24h``: every project's outputs waiting on a person, from the follow's snapshots;
- ``GET /api/projects/<pid>/cloud/reply-preview?output=pr-12&person=…``: where a reply would go, and as whom;
- ``POST /api/projects/<pid>/cloud/follow``: read and record now, signed;
- ``POST /api/projects/<pid>/cloud/identities`` ``{scope, identity}``; ``…/identities/remove`` ``{scope, name}``;
  ``…/identities/ignore`` ``{name, on}``: who counts as an agent, signed;
- ``POST /api/projects/<pid>/cloud/reply`` ``{output, text, post?}``: a reply to the agent, signed.

The follow and the reply may wait on git and gh (a refresh of 30 s, reads and a comment of 30 s each), so they are
``UNLOCKED``: they never hold the cockpit's single write lock (their own writes lock themselves). Each route opens the
project through ``_project`` (team access applies); a value out of shape is a 400, an unknown output a 404.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import cloud_agents, cloud_follow, cloud_reply, cloud_rules
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
ROUTES = [
    ("GET", rf"/api/projects/{PID}/cloud", "get_cloud"),
    ("GET", rf"/api/projects/{PID}/cloud/output", "get_cloud_output"),
    ("GET", rf"/api/projects/{PID}/cloud/identities", "get_cloud_identities"),
    ("GET", r"/api/cloud", "get_cloud_across"),
    ("GET", rf"/api/projects/{PID}/cloud/reply-preview", "get_cloud_reply_preview"),
    ("POST", rf"/api/projects/{PID}/cloud/follow", "post_cloud_follow"),
    ("POST", rf"/api/projects/{PID}/cloud/identities", "post_cloud_identity"),
    ("POST", rf"/api/projects/{PID}/cloud/identities/remove", "post_cloud_identity_remove"),
    ("POST", rf"/api/projects/{PID}/cloud/identities/ignore", "post_cloud_identity_ignore"),
    ("POST", rf"/api/projects/{PID}/cloud/reply", "post_cloud_reply"),
]
UNLOCKED = {"post_cloud_follow", "post_cloud_reply"}
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value


def _window(query: dict[str, Any]) -> str:
    window = str(query.get("window") or "24h")
    if window not in cloud_agents.WINDOWS:
        raise ValueError(f"the window is one of {', '.join(cloud_agents.WINDOWS)}")
    return window


def _output_id(value: Any) -> str:
    oid = str(value or "")
    if not cloud_agents.OUTPUT_ID.match(oid):
        raise ValueError("an output is pr-<n>, commit-<sha>, branch-<name> or run-<id>")
    return oid


def _none(project: Any, exc: Exception) -> dict[str, Any]:
    """What a read of an output that is not there answers: no output, why, and where the outputs are."""
    why = str(exc.args[0] if isinstance(exc, KeyError) and exc.args else exc)
    return {"output": None, "trail": {"records": [], "posts": [], "asks": []},
            "said": f"{why[:1].upper()}{why[1:]}. The project's outputs are on its Cloud agents view.",
            "href": f"#/p/{project.pid}/cloud"}


def _scope(body: dict[str, Any]) -> str:
    scope = str(body.get("scope") or "project")
    if scope not in cloud_rules.SCOPES:
        raise ValueError("the scope is project or platform")
    return scope


class CloudRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    # -- reads -------------------------------------------------------------------------------------------------

    def get_cloud(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        return 200, cloud_agents.view(self._project(pid), _window(query))

    def get_cloud_output(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        try:
            return 200, cloud_agents.detail(project, _output_id(query.get("id")))
        except (KeyError, ValueError) as exc:          # a read answers: no such output is said, with the way on
            return 200, _none(project, exc)

    def _scoped(self, pid: str) -> Any:
        """The project, or None for the home (``_factory``): the platform's identities need no project of its own,
        and a home where nothing has made the factory's own records yet still answers."""
        return None if pid == FACTORY_PID else self._project(pid)

    def get_cloud_identities(self, pid: str, **_: Any) -> Reply:
        return 200, cloud_rules.identities(self.factory, self._scoped(pid))

    def get_cloud_across(self, query: dict[str, Any], **_: Any) -> Reply:
        return 200, cloud_agents.across(self.factory, window=_window(query))

    def get_cloud_reply_preview(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        try:
            person = _text(query, "person", 120) or None      # the chip's name: is it the home's own person?
            return 200, cloud_reply.preview(project, _output_id(query.get("output")), person)
        except (KeyError, ValueError) as exc:
            return 200, _none(project, exc) | {"posts": False}

    # -- writes, signed ----------------------------------------------------------------------------------------

    def post_cloud_follow(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        person, persona = self._who(body, pid)
        return 200, cloud_follow.follow(project, person=person, persona=persona)

    def post_cloud_identity(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._scoped(pid)
        scope = _scope(body)
        person, persona = self._who(body, FACTORY_PID if scope == "platform" else pid)
        out = cloud_rules.declare(self.factory, project, body.get("identity"), scope=scope, person=person,
                                  persona=persona)
        cloud_agents.clear_cache()
        return 200, out

    def post_cloud_identity_remove(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._scoped(pid)
        scope = _scope(body)
        person, persona = self._who(body, FACTORY_PID if scope == "platform" else pid)
        out = cloud_rules.forget(self.factory, project, _text(body, "name", 60), scope=scope, person=person,
                                 persona=persona)
        cloud_agents.clear_cache()
        return 200, out

    def post_cloud_identity_ignore(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        person, persona = self._who(body, pid)
        out = cloud_rules.ignore(self.factory, project, _text(body, "name", 60), on=body.get("on") is not False,
                                 person=person, persona=persona)
        cloud_agents.clear_cache()
        return 200, out

    def post_cloud_reply(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        person, persona = self._who(body, pid)
        oid = _output_id(body.get("output"))
        try:
            return 200, cloud_reply.reply(project, oid, _text(body, "text", cloud_reply.MAX_TEXT), person=person,
                                          persona=persona, post=body.get("post") is not False)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
