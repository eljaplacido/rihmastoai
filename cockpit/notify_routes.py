"""The cockpit's routes for the first notification channel (FR-NOT1, kernel/notify_setup.py).

Read, no approval: ``GET /api/notify/setup?project=&persona=`` the channels (each one's scope: every project or this
project only, and whether its variable is set here, by name), what waits for a channel, and who may add one.

Writes, signed by IT (cockpit/solo_routes_areas.py NEEDS) and recorded in Rihmasto's own ledger:
- ``POST /api/notify/channels``: add a channel (relay.subscribe): a Teams or Slack address only by the name of the
  environment variable that holds it, a webhook https or by a variable; ``project`` makes it this project's only;
- ``POST /api/notify/channels/<SUB>/test``: one test notice, delivered or failed (it reaches the receiver: outside
  the project lock);
- ``POST /api/notify/switch``: the automations that log a square signal for want of a channel switched to notify it.
"""

from __future__ import annotations

from typing import Any

from kernel.learn import FACTORY_PID

SUB = r"(?P<sub>SUB-\d{3,6})"
ROUTES = [
    ("GET", r"/api/notify/setup", "get_notify_setup"),
    ("POST", r"/api/notify/channels", "post_notify_channel"),
    ("POST", rf"/api/notify/channels/{SUB}/test", "post_notify_channel_test"),
    ("POST", r"/api/notify/switch", "post_notify_switch"),
]
UNLOCKED = {"post_notify_channel_test"}
Reply = tuple[int, dict[str, Any]]
_ENV = 64


def _name(body: dict[str, Any], key: str) -> str | None:
    value = body.get(key)
    if value in (None, ""):
        return None
    if not isinstance(value, str) or len(value) > _ENV:
        raise ValueError(f"{key} is the name of an environment variable (A_NAME_LIKE_THIS)")
    return value.strip()


def _list(body: dict[str, Any], key: str) -> list[str] | None:
    value = body.get(key)
    if value in (None, "", []):
        return None
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(v, str) and 0 < len(v) <= 80 for v in value):
        raise ValueError(f"{key} is a list of short names")
    return list(value)[:20]


class NotifyRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_notify_setup(self, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        from kernel import notify_setup

        q = query or {}
        project = self._project(str(q["project"])) if q.get("project") else None
        return 200, notify_setup.state(self.factory, project, persona=q.get("persona") or None)

    def post_notify_channel(self, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import notify_setup

        person, persona = self._who(body, FACTORY_PID)
        url = body.get("url")
        if url not in (None, "") and (not isinstance(url, str) or len(url) > 400):
            raise ValueError("url is a webhook's https address of at most 400 characters")
        projects = _list(body, "projects") or ([str(body["project"])] if body.get("project") else None)
        for pid in projects or []:
            self._project(pid)
        mail = body.get("mail") if isinstance(body.get("mail"), dict) else None
        return 201, notify_setup.add(self.factory, sink=str(body.get("sink") or ""), person=person, persona=persona,
                                     url_env=_name(body, "url_env"), url=url or None,
                                     secret_env=_name(body, "secret_env"), mail=mail,
                                     personas=_list(body, "personas"), projects=projects)

    def post_notify_channel_test(self, sub: str, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import notify_setup

        person, persona = self._who(body, FACTORY_PID)
        return 200, notify_setup.test(self.factory, sub, person=person, persona=persona)

    def post_notify_switch(self, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import notify_setup

        person, persona = self._who(body, FACTORY_PID)
        return 200, notify_setup.switch(self.factory, _list(body, "automations"), person=person, persona=persona)


__all__ = ["ROUTES", "UNLOCKED", "NotifyRoutes"]
