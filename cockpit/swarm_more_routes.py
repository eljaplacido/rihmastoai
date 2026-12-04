"""More of the cockpit's swarm routes (FR-SWV1, FR-SWM2), joined to cockpit/swarm_routes.py's ``ROUTES`` and mixin.

Reads write nothing:

- ``GET /api/projects/{pid}/swarm/graph?window=``: who handed what to whom, the goals (kernel/swarm_graph.py);
- ``GET /api/swarm?window&project&tool&band&state``: every agent lane across the live projects, filtered, with what
  each costs (kernel/swarm_across.py);
- ``GET /api/projects/{pid}/swarm/usage?days=7``: the coding agents' tokens per day (kernel/session_usage.py);
- ``GET /api/projects/{pid}/swarm/rules`` and ``GET /api/swarm/rules``: the standing rules, platform-wide and the
  project's (kernel/swarm_attention.py).

Writes are a named person's, signed and ledgered:

- ``POST /api/projects/{pid}/swarm/rules {kind, match?, scope?, days?, threshold?}`` and ``POST /api/swarm/rules``
  (platform-wide): keep a standing rule; ``POST .../rules/remove {rule}``: take one away;
- ``POST /api/projects/{pid}/swarm/attention {action: withdraw|snooze|fix, items, hours?}``: act on many Needs you
  items at once (fix only gathers the fixes for one Apply confirmation: no write).
"""

from __future__ import annotations

from typing import Any

from kernel import session_usage, swarm_across, swarm_attention, swarm_graph, swarm_plus

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
MORE_ROUTES = [
    ("GET", rf"/api/projects/{PID}/swarm/graph", "get_swarm_graph"),
    ("GET", r"/api/swarm", "get_swarm_across"),
    ("GET", rf"/api/projects/{PID}/swarm/usage", "get_swarm_usage"),
    ("GET", rf"/api/projects/{PID}/swarm/rules", "get_swarm_rules"),
    ("POST", rf"/api/projects/{PID}/swarm/rules", "post_swarm_rule"),
    ("POST", rf"/api/projects/{PID}/swarm/rules/remove", "post_swarm_rule_remove"),
    ("GET", r"/api/swarm/rules", "get_swarm_rules_platform"),
    ("POST", r"/api/swarm/rules", "post_swarm_rule_platform"),
    ("POST", r"/api/swarm/rules/remove", "post_swarm_rule_platform_remove"),
    ("POST", rf"/api/projects/{PID}/swarm/attention", "post_swarm_attention"),
]
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _text(query: dict[str, Any], key: str) -> str | None:
    value = str(query.get(key) or "").strip()
    return value[:80] or None


class SwarmMoreRoutes:
    """The swarm's graph, across projects, usage, standing rules and attention batch."""

    factory: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _rule_signer(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:
        from cockpit import server

        person, persona = self._who(body, pid)
        server._require_person(person, persona)
        return person, persona

    def get_swarm_graph(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        try:
            return 200, swarm_graph.graph(project, swarm_plus.view(project, str(query.get("window") or "7d")))
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def get_swarm_across(self, query: dict[str, Any], **_: object) -> Reply:
        try:
            return 200, swarm_across.across(self.factory, str(query.get("window") or "24h"),
                                            project=_text(query, "project"), tool=_text(query, "tool"),
                                            band=_text(query, "band"), state=_text(query, "state"))
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def get_swarm_usage(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        try:
            days = max(1, min(30, int(query.get("days") or 7)))
        except (TypeError, ValueError):
            raise _error(400, "days is a number from 1 to 30") from None
        return 200, session_usage.daily(self._project(pid), days)

    def get_swarm_rules(self, pid: str, **_: object) -> Reply:
        return 200, swarm_attention.rules(self.factory, self._project(pid))

    def get_swarm_rules_platform(self, **_: object) -> Reply:
        return 200, swarm_attention.rules(self.factory, None)

    def _set_rule(self, project: Any, body: dict[str, Any], scope: str, pid: str | None) -> Reply:
        person, persona = self._rule_signer(body, pid)
        try:
            rule = swarm_attention.set_rule(self.factory, project, kind=str(body.get("kind") or ""), person=person,
                                            persona=persona, match=body.get("match") or "any", scope=scope,
                                            days=body.get("days"), threshold=body.get("threshold"))
        except (swarm_attention.AttentionRefused, ValueError) as exc:
            raise _error(400, str(exc)) from None
        return 201, {"rule": rule, "said": rule["said"]}

    def _remove_rule(self, project: Any, body: dict[str, Any], pid: str | None) -> Reply:
        person, persona = self._rule_signer(body, pid)
        try:
            got = swarm_attention.remove_rule(self.factory, project, str(body.get("rule") or ""), person=person,
                                              persona=persona)
        except swarm_attention.AttentionRefused as exc:
            raise _error(404 if "no swarm rule" in str(exc) else 400, str(exc)) from None
        return 200, {"rule": got, "said": got["said"]}

    def post_swarm_rule(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        scope = "platform" if body.get("scope") == "platform" else "project"
        return self._set_rule(self._project(pid), body, scope, pid)

    def post_swarm_rule_remove(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        return self._remove_rule(self._project(pid), body, pid)

    def post_swarm_rule_platform(self, body: dict[str, Any], **_: object) -> Reply:
        return self._set_rule(None, body, "platform", None)

    def post_swarm_rule_platform_remove(self, body: dict[str, Any], **_: object) -> Reply:
        return self._remove_rule(None, body, None)

    def post_swarm_attention(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        person, persona = self._rule_signer(body, pid)
        items = body.get("items") if isinstance(body.get("items"), list) else []
        try:
            got = swarm_attention.batch(project, str(body.get("action") or ""), [str(i) for i in items],
                                        person=person, persona=persona, hours=body.get("hours") or 24)
        except swarm_attention.AttentionRefused as exc:
            raise _error(400, str(exc)) from None
        return 200, got


__all__ = ["MORE_ROUTES", "SwarmMoreRoutes"]
