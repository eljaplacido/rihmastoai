"""Signals collected by themselves, per project (FR-SIG1-AC-11): a Telegram feedback chat and a doorbell, set up by IT
once, then everything users say there arrives without anyone typing it in.

Hand entry stays for what came in some other way; what users say where they talk is collected:

- ``connect_telegram``: IT names the project's feedback chat (kernel/telegram_feedback.py; the bot's token stays
  platform-wide) and it is connected as a source of the project's Square at once (kernel/signal_sources.py
  ``connect``, the inbox find ``inbox:telegram``), signed;
- ``add_doorbell``: IT adds a doorbell for the project (kernel/hooks.py ``add_source``, ``becomes`` =
  ``project_signal``, bound to it): a verified ring is kept in the project's inbox and collected. The reply gives the
  doorbell's address and the exact variable IT sets; Rihma never sets a secret;
- ``stop``: the chat cleared or the doorbell removed, and its source stopped; what it collected stays.

``held_for`` lists the project's push-fed sources; ``covers`` says which detected find (the Telegram group its
documents link to, its website form) a connected one answers, so the Square's cell turns collected.
"""

from __future__ import annotations

from typing import Any

from kernel import hooks
from kernel import signal_inbox as inbox
from kernel import signal_sources as ss
from kernel import telegram_feedback as tf

# a detected find (kernel/signal_detect.py) and the inbox finds that answer it once connected
COVERS = {"telegram": ("inbox:telegram",), "form": ("inbox:hook:",)}


def _it(person: str, persona: str) -> None:
    ss._signer(person, persona)
    if persona != "it":
        raise ss.SignalRefused(f"a {persona} does not connect a feedback chat or a doorbell: IT does, once (it holds "
                               "the secrets' names). Ask IT, or switch persona in the person chip if you are IT")


def telegram_chat(project: Any) -> str | None:
    return tf.chat_of(project)


def held_for(project: Any) -> list[dict[str, Any]]:
    """The project's push-fed sources (its feedback chat, its doorbells), connected or stopped."""
    return [s for s in ss.sources(project) if s.get("adapter") == "inbox"]


def covers(project: Any, key: str) -> dict[str, Any] | None:
    """The connected push-fed source that answers a detected find (its key), else None."""
    want = COVERS.get(key) or ()
    return next((s for s in held_for(project) if s.get("state") == "connected"
                 and any(s["key"].startswith(w) for w in want)), None)


def connect_telegram(factory: Any, project: Any, chat_id: str, *, person: str, persona: str) -> dict[str, Any]:
    """Name the project's Telegram feedback chat and collect it (IT, signed)."""
    _it(person, persona)
    status = tf.set_chat(factory, project, chat_id, person=person, persona=persona)
    ss._forget(project)
    found = next((s for s in held_for(project) if s["key"] == f"{inbox.KEY}telegram"), None)
    if found is not None and found.get("state") == "connected":
        with_where = found.get("where") != f"telegram:{status['chat_id']}"
        if with_where:   # the chat changed: the source reads the new one
            from kernel.store import updating_json

            with updating_json(project.path(ss.FILE), {"n": 0, "sources": []}) as book:
                next(s for s in book["sources"] if s["id"] == found["id"])["where"] = f"telegram:{status['chat_id']}"
        return {"status": status, "source": ss.get(project, found["id"]), "connected": False}
    got = ss.connect(factory, project, f"{inbox.KEY}telegram", person=person, persona=persona)
    return {"status": status, "source": got["source"], "connected": True, "automation": got["automation"]}


def address(source_id: str) -> dict[str, Any]:
    """Where the doorbell rings and the variable IT sets (by name; the value is IT's)."""
    return {"path": f"/hooks/{source_id}", "server": "python -m embed.webhooks --home <home> --port 8791",
            "said": f"Point the sender at https://<your doorbell host>/hooks/{source_id}"}


def add_doorbell(factory: Any, project: Any, source_id: str, scheme: str, secret_env: str, *, person: str,
                 persona: str) -> dict[str, Any]:
    """A doorbell bound to the project whose rings it collects (IT, signed)."""
    _it(person, persona)
    if project.meta.get("archived"):
        raise ss.SignalRefused(f"{project.pid} is archived: it is read-only until a person restores it")
    if any(s["id"] == source_id and s.get("state") == "active" for s in hooks.sources(factory)):
        raise ss.SignalRefused(f"a doorbell {source_id!r} exists already: pick another id, or bind it on Settings, "
                               "Integrations (Webhook sources)")
    src = hooks.add_source(factory, source_id, scheme=scheme, secret_env=secret_env, person=person, persona=persona,
                           becomes="project_signal", bind=[project.pid])
    ss._forget(project)
    got = ss.connect(factory, project, f"{inbox.KEY}hook:{source_id}", person=person, persona=persona)
    return {"hook": src, "source": got["source"], "automation": got["automation"], "address": address(source_id),
            "secret": {"env": secret_env, "said": f"IT sets {secret_env} in the doorbell server's environment to the "
                                                  "secret the sender signs with; Rihma never stores or sets it"}}


def stop(factory: Any, project: Any, sid: str, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """Stop a push-fed source: its chat cleared or its doorbell removed, and its source stopped."""
    _it(person, persona)
    src = ss.get(project, sid)
    if src.get("adapter") != "inbox":
        raise ss.SignalRefused(f"{sid} is not a feedback chat or a doorbell: stop it on the Square as any source")
    where = str(src.get("where") or "")
    if where.startswith("telegram:") and tf.chat_of(project):
        tf.clear_chat(factory, project, person=person, persona=persona, reason=reason)
    elif where.startswith("hook:"):
        hid = where.split(":", 1)[1]
        if any(s["id"] == hid and s.get("state") == "active" for s in hooks.sources(factory)):
            hooks.remove_source(factory, hid, person=person, persona=persona)
    return ss.stop(factory, project, sid, person=person, persona=persona, reason=reason)


def stop_telegram(factory: Any, project: Any, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """The project no longer reads its feedback chat: cleared, and its source stopped (IT, signed)."""
    _it(person, persona)
    src = next((s for s in held_for(project) if s["key"] == f"{inbox.KEY}telegram" and s.get("state") == "connected"),
               None)
    if src is None:
        status = tf.clear_chat(factory, project, person=person, persona=persona, reason=reason)
        return {"status": status, "source": None}
    return {"source": stop(factory, project, src["id"], person=person, persona=persona, reason=reason),
            "status": tf.status(factory, project)}


def remove_hook(factory: Any, hook_id: str, *, person: str, persona: str) -> dict[str, Any]:
    """A webhook source removed (IT, signed), and each project's Square source that collected it stopped."""
    src = hooks.remove_source(factory, hook_id, person=person, persona=persona)
    stopped = []
    for pid in src.get("projects") or []:
        try:
            project = factory.project(pid)
        except KeyError:
            continue
        for s in held_for(project):
            if s.get("where") == f"hook:{hook_id}" and s.get("state") == "connected" and not project.meta.get(
                    "archived"):
                ss.stop(factory, project, s["id"], person=person, persona=persona,
                        reason=f"its webhook source {hook_id} was removed")
                stopped.append(f"{pid}/{s['id']}")
    return {"removed": hook_id, "stopped": stopped,
            "said": f"{hook_id} is removed: its rings answer 404; {len(stopped)} Square source(s) stopped, their "
                    "signals kept"}


__all__ = ["COVERS", "add_doorbell", "address", "connect_telegram", "covers", "held_for", "remove_hook", "stop",
           "stop_telegram", "telegram_chat"]
