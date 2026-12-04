"""The cockpit's routes for webhook sources and a project's push-fed signals (FR-SIG1-AC-11, AC-15, AC-16).

Webhook sources were IT's command line only (``rihmasto hooks add|bind|remove``); now the cockpit does the same, IT
signs each (kernel/hooks.py ``_it_signs``; any other persona is refused 403), and a secret is named by its variable,
never sent or stored:

- ``GET /api/hooks/sources``: every source, with its scheme, what a ring becomes, the variable its secret is in (by
  name) and the projects it is bound to. Reading writes nothing.
- ``POST /api/hooks/sources`` ``{id, scheme, secret_env, becomes, project?, bind?}``: add one;
- ``POST /api/hooks/sources/{hook}/bind`` ``{projects}``: bind it to projects (its rings go to their ledgers, and a
  ``project_signal`` source's rings to their inboxes);
- ``POST /api/hooks/sources/{hook}/remove``: remove it (its rings answer 404); a project's Square source that
  collected it stops, its signals kept.

Per project (mixed into cockpit/signal_routes.py with these):

- ``GET /api/projects/{pid}/feedback-chat``: the project's Telegram feedback chat and what is set or missing, by name
  (the bot's token and webhook secret are platform-wide; the chat is the project's);
- ``PUT /api/projects/{pid}/feedback-chat`` ``{chat_id}``: IT names it and it is collected at once; an empty chat id
  stops it (kernel/signal_held.py);
- ``POST /api/projects/{pid}/signal-sources/doorbell`` ``{id, scheme, secret_env}``: a doorbell for the project's
  website form or any sender, collected at once; the reply gives its address and the variable IT sets.
"""

from __future__ import annotations

from typing import Any

from kernel import hooks
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
HOOK = r"(?P<hook>[a-z0-9][a-z0-9-]{0,39})"
ROUTES = [
    ("GET", r"/api/hooks/sources", "get_hook_sources"),
    ("POST", r"/api/hooks/sources", "post_hook_source"),
    ("POST", rf"/api/hooks/sources/{HOOK}/bind", "post_hook_source_bind"),
    ("POST", rf"/api/hooks/sources/{HOOK}/remove", "post_hook_source_remove"),
    ("GET", rf"/api/projects/{PID}/feedback-chat", "get_feedback_chat"),
    ("PUT", rf"/api/projects/{PID}/feedback-chat", "put_feedback_chat"),
    ("POST", rf"/api/projects/{PID}/signal-sources/doorbell", "post_signal_doorbell"),
]
SHOWN = ("id", "scheme", "secret_env", "becomes", "project", "projects", "state", "by", "persona", "at")
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _word(body: dict[str, Any], key: str, limit: int = 200) -> str:
    v = body.get(key)
    return v.strip()[:limit] if isinstance(v, str) else ""


def _pids(body: dict[str, Any], key: str) -> list[str]:
    v = body.get(key)
    return [str(x).strip()[:90] for x in v if str(x).strip()][:50] if isinstance(v, list) else []


class HookSourceRoutes:
    """Mixed into the Square's routes: it has ``factory``, ``_who``, ``_project`` and ``_product``."""

    factory: Any

    def _it_signer(self, body: dict[str, Any], pid: str) -> tuple[str, str]:
        from cockpit import server

        person, persona = self._who(body, pid)  # type: ignore[attr-defined]
        server._require_person(person, persona)
        return person, persona

    def get_hook_sources(self, **_: object) -> Reply:
        rows = [{k: s.get(k) for k in SHOWN} for s in hooks.sources(self.factory)]
        return 200, {"sources": rows, "schemes": list(hooks.SCHEMES), "becomes": list(hooks.BECOMES),
                     "scope": "platform-wide (each source may be bound to projects)",
                     "said": "a secret is named by its variable only; IT sets its value where the doorbell runs"}

    def post_hook_source(self, body: dict[str, Any], **_: object) -> Reply:
        person, persona = self._it_signer(body, FACTORY_PID)
        try:
            src = hooks.add_source(self.factory, _word(body, "id", 40), scheme=_word(body, "scheme", 20) or "standard",
                                   secret_env=_word(body, "secret_env", 64), person=person, persona=persona,
                                   becomes=_word(body, "becomes", 20) or "signal",
                                   project=_word(body, "project", 90) or None, bind=_pids(body, "bind"))
        except KeyError as exc:
            raise _error(404, f"no project {exc.args[0]}") from None
        return 201, {"source": {k: src.get(k) for k in SHOWN}, "address": f"/hooks/{src['id']}"}

    def post_hook_source_bind(self, hook: str, body: dict[str, Any], **_: object) -> Reply:
        person, persona = self._it_signer(body, FACTORY_PID)
        try:
            src = hooks.bind_source(self.factory, hook, _pids(body, "projects"), person=person, persona=persona)
        except KeyError as exc:
            raise _error(404, str(exc.args[0])) from None
        return 200, {"source": {k: src.get(k) for k in SHOWN}}

    def post_hook_source_remove(self, hook: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import signal_held

        person, persona = self._it_signer(body, FACTORY_PID)
        try:
            out = signal_held.remove_hook(self.factory, hook, person=person, persona=persona)
        except KeyError as exc:
            raise _error(404, str(exc.args[0])) from None
        return 200, out

    def get_feedback_chat(self, pid: str, **_: object) -> Reply:
        from kernel import telegram_feedback

        if pid == FACTORY_PID:   # Rihmasto's own records have no feedback chat: said, not refused (a read)
            return 200, {"project": pid, "chat_id": None, "ready": False, "missing": [],
                         "said": "Rihmasto's own records have no feedback chat: pick a project"}
        return 200, telegram_feedback.status(self.factory, self._product(pid))  # type: ignore[attr-defined]

    def put_feedback_chat(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import signal_held
        from kernel import signal_sources as ss

        p = self._product(pid)  # type: ignore[attr-defined]
        person, persona = self._it_signer(body, pid)
        chat = _word(body, "chat_id", 24)
        try:
            if chat:
                return 200, signal_held.connect_telegram(self.factory, p, chat, person=person, persona=persona)
            return 200, signal_held.stop_telegram(self.factory, p, person=person, persona=persona,
                                                  reason=_word(body, "reason", 300))
        except ss.SignalRefused as exc:
            raise _error(403 if "IT does" in str(exc) else 409, str(exc)) from None

    def post_signal_doorbell(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import signal_held
        from kernel import signal_sources as ss

        p = self._product(pid)  # type: ignore[attr-defined]
        person, persona = self._it_signer(body, pid)
        try:
            return 201, signal_held.add_doorbell(self.factory, p, _word(body, "id", 40),
                                                 _word(body, "scheme", 20) or "standard",
                                                 _word(body, "secret_env", 64), person=person, persona=persona)
        except ss.SignalRefused as exc:
            raise _error(403 if "IT does" in str(exc) else 409, str(exc)) from None


__all__ = ["HookSourceRoutes", "ROUTES"]
