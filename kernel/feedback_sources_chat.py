"""Ask Rihma sets up where users are heard by themselves (FR-SIG1-AC-11, AC-15, AC-16): a project's Telegram feedback
chat, a doorbell for its website form, and the webhook sources IT keeps, from the records and by rule.

- "read our Telegram group as feedback for X", "set up a telegram feedback chat for X (-1001234567890)": what is set
  and what is missing by name (the bot's token and webhook secret are platform-wide, the chat is the project's); for
  IT with a chat id, ``set_feedback_chat`` proposed; for anyone else, IT's steps and nothing proposed;
- "connect the website form of X", "add a doorbell for X": ``add_signal_doorbell`` for IT (its id and the secret's
  variable named), IT's steps for anyone else;
- "add a webhook source <id> with secret <NAME>", "bind webhook source <id> to X", "remove webhook source <id>",
  "which webhook sources are there": the list (reads), ``add_hook_source``, ``bind_hook_source``,
  ``remove_hook_source`` for IT.

Rihma never sets a secret: an answer names the variable IT sets, never a value.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.data_chat import _here, _out

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "set_feedback_chat": ("Read a Telegram group as this project's feedback", "PUT",
                          "/api/projects/{pid}/feedback-chat", ("chat_id",), ("chat_id",), "signal_telegram"),
    "add_signal_doorbell": ("Add a doorbell that collects this project's website form", "POST",
                            "/api/projects/{pid}/signal-sources/doorbell", ("id", "secret_env"),
                            ("id", "scheme", "secret_env"), "signal_doorbell"),
    "add_hook_source": ("Add a webhook source (IT)", "POST", "/api/hooks/sources", ("id", "secret_env"),
                        ("id", "scheme", "secret_env", "becomes", "project", "bind"), "hook_source_add"),
    "bind_hook_source": ("Bind a webhook source to projects (IT)", "POST", "/api/hooks/sources/{hook}/bind",
                         ("hook", "projects"), ("projects",), "hook_source_bind"),
    "remove_hook_source": ("Remove a webhook source (IT)", "POST", "/api/hooks/sources/{hook}/remove", ("hook",),
                           (), "hook_source_remove"),
}
TELEGRAM = re.compile(r"\btelegram\b.{0,60}\b(feedback|signals?|listen|collect|read|chat|group)\b|"
                      r"\b(feedback|read|collect|listen to)\b.{0,60}\btelegram\b", re.I)
FORM = re.compile(r"\b(connect|collect|read|hook up|set up)\b.{0,40}\b(website|web|contact|feedback) ?form\b|"
                  r"\b(add|set up|make) (a |the )?doorbell\b", re.I)
HOOK = re.compile(r"\b(webhook|hook) sources?\b|\bwebhooks? (source|in)\b", re.I)
CHAT_ID = re.compile(r"(?<![\w-])(-?\d{5,20})(?!\w)")
ENV = re.compile(r"\b([A-Z][A-Z0-9_]{3,63})\b")
HOOK_ID = re.compile(r"\b(?:source|doorbell|hook)\s+[\"']?([a-z0-9][a-z0-9-]{1,39})\b")
IT_ONLY = ("IT sets this up once, signed: it names secrets' variables, never their values. Ask IT, or switch "
           "persona in the person chip if you are IT.")


def _propose(factory: Any, op: str, args: dict[str, Any], persona: str, project: Any, summary: str) -> list[Any]:
    from kernel import assistant_ops

    p = assistant_ops.proposal(factory, op, args, persona=persona, project=project, summary=summary)
    return [p] if p else []


def telegram_answer(factory: Any, project: Any, q: str, persona: str) -> dict[str, Any]:
    from kernel import telegram_feedback as tf

    here = _here(factory, project, q)
    if here is None:
        return _out("Which project's users talk in that Telegram group? Name it (\"read our Telegram group as feedback "
                    "for <project>\").", "#/square", "signal_telegram", [], None)
    st, title = tf.status(factory, here), here.meta.get("title") or here.pid
    route = f"#/square?project={here.pid}"
    have = (f"{title} reads the chat {st['chat_id']} as its feedback already. " if st["chat_id"] else "")
    steps = "; ".join(st["missing"]) or "nothing is missing"
    scope = ("Platform-wide: the bot's token and webhook secret (Settings, Telegram, by variable name). This "
             f"project: {title}'s feedback chat.")
    if persona != "it":
        return _out(f"{have}{scope} Still to do: {steps}. {IT_ONLY}", route, "signal_telegram", [], here.pid)
    found = CHAT_ID.search(q)
    if not found:
        return _out(f"{have}{scope} Still to do: {steps}. Tell me the group's numeric chat id (like -1001234567890) "
                    "and I propose it, signed by you.", route, "signal_telegram", [], here.pid)
    propose = _propose(factory, "set_feedback_chat", {"chat_id": found.group(1), "project": here.pid}, persona, here,
                       f"Read the Telegram chat {found.group(1)} as {title}'s feedback")
    return _out(f"{scope} Confirm below and every message in {found.group(1)} is kept, masked, as {title}'s "
                f"signal and collected on its Square. Also to do: {steps}.", route, "signal_telegram", propose,
                here.pid)


def form_answer(factory: Any, project: Any, q: str, persona: str) -> dict[str, Any]:
    here = _here(factory, project, q)
    if here is None:
        return _out("Which project's website form? Name it (\"connect the website form of <project>\").", "#/square",
                    "signal_doorbell", [], None)
    title, route = here.meta.get("title") or here.pid, f"#/square?project={here.pid}"
    named = HOOK_ID.search(q)
    door = named.group(1) if named else f"{here.pid[:28]}-form"
    env = next((m for m in ENV.findall(q) if m not in ("IT",)), "FORM_WEBHOOK_SECRET")
    steps = (f"a doorbell {door} whose secret is in {env} (this project); then the form host's outgoing webhook "
             f"points at /hooks/{door} on the doorbell server (IT)")
    if persona != "it":
        return _out(f"{title}'s website form reaches Rihmasto through a doorbell: {steps}. {IT_ONLY}", route,
                    "signal_doorbell", [], here.pid)
    propose = _propose(factory, "add_signal_doorbell", {"id": door, "scheme": "standard", "secret_env": env,
                                                        "project": here.pid}, persona, here,
                       f"Add the doorbell {door} for {title}")
    return _out(f"Confirm below: {steps}. Each verified ring is collected on {title}'s Square (ids only); you set "
                f"{env} yourself, Rihma never does.", route, "signal_doorbell", propose, here.pid)


def _listed(factory: Any) -> str:
    from kernel import hooks

    rows = [s for s in hooks.sources(factory) if s.get("state") == "active"]
    if not rows:
        return "No webhook source yet."
    said = [f"{s['id']} ({s['scheme']}, becomes {s['becomes']}, secret in {s['secret_env']}"
            + (f", bound to {', '.join(s.get('projects') or [])}" if s.get("projects") else "") + ")" for s in rows[:8]]
    return "Webhook sources: " + "; ".join(said) + "."


def hooks_answer(factory: Any, project: Any, q: str, persona: str) -> dict[str, Any]:
    """The webhook sources: listed for anyone, added, bound or removed for IT."""
    said, route = _listed(factory), "#/connections"
    hid = HOOK_ID.search(q)
    low = q.lower()
    if persona != "it" or not re.search(r"\b(add|remove|delete|bind|attach)\b", low):
        tail = "" if persona == "it" else " Adding, binding or removing one is IT's, signed."
        return _out(said + tail, route, "hook_source_add", [], None)
    if re.search(r"\b(remove|delete)\b", low) and hid:
        return _out(f"{said} Confirm below to remove {hid.group(1)}: its rings answer 404 from then on.", route,
                    "hook_source_remove", _propose(factory, "remove_hook_source", {"hook": hid.group(1)}, persona,
                                                   None, f"Remove the webhook source {hid.group(1)}"), None)
    here = _here(factory, project, q)
    if re.search(r"\b(bind|attach)\b", low) and hid and here is not None:
        return _bind(factory, hid.group(1), here, persona, said)
    return _add(factory, hid.group(1) if hid else None, here, q, persona, said)


def _bind(factory: Any, hook: str, here: Any, persona: str, said: str) -> dict[str, Any]:
    """Bind a source to one more project, keeping the projects it is bound to already."""
    from kernel import hooks

    have = next((s.get("projects") or [] for s in hooks.sources(factory) if s["id"] == hook), [])
    args = {"hook": hook, "projects": list(dict.fromkeys([*have, here.pid]))}
    return _out(f"{said} Confirm below to bind {hook} to {here.meta.get('title') or here.pid}.", "#/connections",
                "hook_source_bind", _propose(factory, "bind_hook_source", args, persona, here,
                                             f"Bind {hook} to {here.pid}"), None)


def _add(factory: Any, hook: str | None, here: Any, q: str, persona: str, said: str) -> dict[str, Any]:
    """Add a source named with its secret's variable: collected on the project named, else a factory signal."""
    env = next((m for m in ENV.findall(q) if m != "IT"), None)
    if not (hook and env):
        return _out(f"{said} To add one, name its id and the variable that holds its secret (\"add a webhook source "
                    "tracker with secret TRACKER_SECRET\").", "#/connections", "hook_source_add", [], None)
    args = {"id": hook, "scheme": "github" if "github" in q.lower() else "standard", "secret_env": env,
            "becomes": "project_signal" if here is not None else "signal"}
    args |= {"bind": [here.pid]} if here is not None else {}
    return _out(f"{said} Confirm below to add {hook}; you set {env} yourself, Rihma never does.", "#/connections",
                "hook_source_add", _propose(factory, "add_hook_source", args, persona, None,
                                            f"Add the webhook source {hook}"), None)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = str(question or "")
    if TELEGRAM.search(q):
        return telegram_answer(factory, project, q, persona)
    if FORM.search(q):
        return form_answer(factory, project, q, persona)
    if HOOK.search(q):
        return hooks_answer(factory, project, q, persona)
    return None


__all__ = ["OPS", "answer", "form_answer", "hooks_answer", "telegram_answer"]
