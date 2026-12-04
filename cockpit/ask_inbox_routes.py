"""The cockpit's routes for asks delivered automatically (FR-XAG2, kernel/ask_inbox.py).

Reads (nothing recorded, no approval; never a token):

- ``GET /api/asks/inbox``: every inbox token (agent, place, projects, who, expiry, when it last fetched, its counts)
  and the setting's scope: platform-wide, each token scoped to its projects;
- ``GET /api/asks/poller``: the poller's file (tools/rihma_ask_poller.py) to run on the agent's machine.

Writes, signed by a person and a persona (the machines list's editors: a developer or IT alone, IT in a team):

- ``POST /api/asks/inbox {agent, place, projects?, days?}``: an inbox token, shown once, with the poller's command;
- ``POST /api/asks/inbox/<id>/revoke``: its poller is refused from then on.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from cockpit.shape_routes import _error
from kernel.learn import FACTORY_PID

TID = r"(?P<tid>[Xx][Qq]-[0-9a-fA-F]{6})"
ROUTES = [
    ("GET", r"/api/asks/inbox", "get_ask_inbox"),
    ("POST", r"/api/asks/inbox", "post_ask_inbox"),
    ("POST", rf"/api/asks/inbox/{TID}/revoke", "post_ask_inbox_revoke"),
    ("GET", r"/api/asks/poller", "get_ask_poller"),
]
UNLOCKED: set[str] = set()
Reply = tuple[int, dict[str, Any]]
POLLER = Path(__file__).resolve().parent.parent / "tools" / "rihma_ask_poller.py"


def _str(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise _error(400, f"{key} is text of at most {limit} characters")
    return value.strip()


def _token_call(fn: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    from kernel import scoped_tokens

    try:
        return dict(fn(*args, **kwargs))
    except scoped_tokens.TokenRefused as exc:
        raise _error(exc.status, str(exc)) from None


class AskInboxRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``server`` and ``_who``."""

    factory: Any
    server: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _front(self) -> str | None:
        return getattr(self.server, "public_origin", None)

    def _inbox_signer(self, body: dict[str, Any]) -> tuple[str, str]:
        from cockpit import server

        person, persona = self._who(body, FACTORY_PID)
        server._require_person(person, persona)
        return person, persona

    def get_ask_inbox(self, **_: Any) -> Reply:
        from kernel import ask_inbox, machines

        return 200, {"tokens": ask_inbox.listed(self.factory), "machines": machines.listed(self.factory),
                     "editors": list(machines.editors(self.factory)), "front": self._front(),
                     "how": ask_inbox.command(self._front()),
                     "scope": "platform-wide: one list of inbox tokens, each scoped to the projects named"}

    def get_ask_poller(self, **_: Any) -> Reply:
        from kernel import ask_inbox

        try:
            text = POLLER.read_text(encoding="utf-8")
        except OSError:
            raise _error(404, "the poller's file is not in this installation") from None
        return 200, {"name": POLLER.name, "text": text, "run": ask_inbox.command(self._front())["drop"]}

    def post_ask_inbox(self, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import ask_inbox

        person, persona = self._inbox_signer(body)
        days = body.get("days")
        projects = body.get("projects")
        return 200, _token_call(ask_inbox.issue, self.factory, agent=_str(body, "agent", 41),
                                place=_str(body, "place", 120),
                                projects=projects if isinstance(projects, list) else None,
                                days=int(days) if isinstance(days, (int, str)) and str(days).isdigit() else None,
                                person=person, persona=persona, front=self._front())

    def post_ask_inbox_revoke(self, tid: str, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import ask_inbox

        person, persona = self._inbox_signer(body)
        return 200, _token_call(ask_inbox.revoke, self.factory, tid, person=person, persona=persona,
                                why=_str(body, "why", 200))


__all__ = ["AskInboxRoutes", "ROUTES", "UNLOCKED"]
