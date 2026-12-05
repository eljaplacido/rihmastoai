"""A project's own Telegram feedback chat (FR-SIG1-AC-15): the group where its users talk, read as its signals.

Two scopes, said wherever this is set:

- **platform-wide** (Settings, Telegram; kernel/telegram_bot.py ``config``): the bot's token and its webhook secret,
  each by the name of the environment variable that holds it. Rihmasto never stores or sets a secret;
- **this project** (here): which chat is the project's feedback chat, kept in its ``telegram_feedback.json``.

IT names the chat, signed (``telegram_feedback_chat_set`` in the project's ledger); one chat feeds one project. A
message the bot's webhook delivers from that chat is kept in the project's signal inbox (kernel/signal_inbox.py),
masked, and the Square collects it like any source. ``status`` says what is set and what is still missing, by name.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import is_person

FILE = "telegram_feedback.json"
SIGNERS = ("it",)
SCOPE = {"bot": "platform-wide (Settings, Telegram: the bot's token and webhook secret, by variable name)",
         "chat": "this project (its feedback chat)"}


def _signed(person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a named person from IT sets a feedback chat")
    if persona not in SIGNERS:
        raise DecisionRefused(f"a {persona} does not set a project's Telegram feedback chat: IT does (the bot's "
                              "token is theirs); ask IT, or switch persona in the person chip if you are IT")


def chat_of(project: Any) -> str | None:
    doc = project.read(FILE, None) or {}
    return str(doc["chat_id"]) if isinstance(doc, dict) and doc.get("chat_id") else None


def project_for_chat(factory: Any, chat_id: Any) -> Any:
    """The project whose feedback chat this is, or None."""
    want = str(chat_id or "")
    if not want:
        return None
    return next((p for p in factory.projects() if not p.pid.startswith("_") and chat_of(p) == want), None)


def set_chat(factory: Any, project: Any, chat_id: str, *, person: str, persona: str) -> dict[str, Any]:
    """Name the project's feedback chat (IT, signed); refused for a chat another project reads."""
    from kernel.telegram_bot import _CHAT_ID

    _signed(person, persona)
    if project.meta.get("archived"):
        raise DecisionRefused(f"{project.pid} is archived: it is read-only until a person restores it")
    cid = str(chat_id or "").strip()
    if not _CHAT_ID.match(cid):
        raise ValueError("chat_id is the numeric Telegram group id (like -1001234567890): add the bot to the group "
                         "and read the id from its first update")
    other = project_for_chat(factory, cid)
    if other is not None and other.pid != project.pid:
        raise DecisionRefused(f"the chat {cid} is already {other.meta.get('title') or other.pid}'s feedback chat: one "
                              "chat feeds one project")
    project.write(FILE, {"chat_id": cid, "by": person.strip(), "persona": persona, "at": factory.clock.stamp()})
    project.log("telegram_feedback_chat_set", {"chat_id": cid, "person": person.strip(), "persona": persona})
    return status(factory, project)


def clear_chat(factory: Any, project: Any, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """The project no longer reads a feedback chat; what it kept stays."""
    _signed(person, persona)
    was = chat_of(project)
    if was is None:
        raise DecisionRefused(f"{project.pid} has no Telegram feedback chat to clear")
    project.write(FILE, {"chat_id": None, "cleared": {"by": person.strip(), "at": factory.clock.stamp(),
                                                       "why": str(reason or "")[:300]}})
    project.log("telegram_feedback_chat_cleared", {"chat_id": was, "person": person.strip(), "persona": persona,
                                                   "why": str(reason or "")[:300]})
    return status(factory, project)


def status(factory: Any, project: Any, environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """What is set (by name, never a value) and what is missing, in order."""
    from kernel import telegram_bot

    cfg = telegram_bot.config(factory, os.environ if environ is None else environ)
    chat = chat_of(project)
    missing = []
    if not cfg["token_env"]:
        missing.append("IT names the bot token's variable (like TELEGRAM_BOT_TOKEN) in Settings, Telegram "
                       "(platform-wide)")
    elif not cfg["token_present"]:
        missing.append(f"IT sets {cfg['token_env']} in the cockpit's environment (platform-wide)")
    if not cfg["webhook_secret_env"]:
        missing.append("IT names the webhook secret's variable (like TELEGRAM_WEBHOOK_SECRET) in Settings, "
                       "Telegram (platform-wide)")
    elif not cfg["webhook_ready"]:
        missing.append(f"IT sets {cfg['webhook_secret_env']} in the cockpit's environment (platform-wide)")
    if not chat:
        missing.append("IT names this project's feedback chat here (its numeric group id)")
    return {"project": project.pid, "chat_id": chat, "scope": SCOPE, "token_env": cfg["token_env"],
            "token_present": cfg["token_present"], "webhook_secret_env": cfg["webhook_secret_env"],
            "webhook_ready": cfg["webhook_ready"], "webhook_path": f"{telegram_bot.WEBHOOK_PREFIX}{project.pid}",
            "missing": missing, "ready": not missing}


__all__ = ["FILE", "SCOPE", "SIGNERS", "chat_of", "clear_chat", "project_for_chat", "set_chat", "status"]
