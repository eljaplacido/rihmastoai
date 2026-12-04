"""A project's signal inbox (FR-SIG1-AC-15, FR-SIG1-AC-16): what is pushed to Rihmasto for one project, kept until the
Square collects it as a source.

Two kinds of push land here, each in its own channel:

- ``telegram:<chat id>``: a message in the project's own Telegram feedback chat (kernel/telegram_feedback.py), as the
  bot's webhook delivers it (kernel/telegram_bot.py ``ingest_webhook``); its text is masked when it arrives;
- ``hook:<source id>``: a verified ring of a webhook source that becomes ``project_signal`` and is bound to the
  project (kernel/hooks.py); a ring carries its ids only, never the body's text.

- ``keep``: one record, deduplicated by its id in its channel and capped per channel, ``signal_inbox_received`` in
  the project's ledger;
- ``finds``: each channel the project has as a find the Square offers (family ``chat`` for the Telegram chat,
  ``issues`` for a doorbell), connectable with one signed confirmation (kernel/signal_sources.py ``connect``);
- ``read``: the Square's adapter (kernel/signal_adapters.py ``ADAPTERS['inbox']``): the channel's records in the one
  shape. A push-fed source is read live: the Square counts a message as soon as it is kept.

Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel.store import updating_json

FILE = "signal_inbox.json"
CAP = 2000
KEY = "inbox:"


def channels(project: Any) -> dict[str, list[dict[str, Any]]]:
    found = project.read(FILE, None)
    return found if isinstance(found, dict) else {}


def keep(project: Any, channel: str, *, rid: Any, text: str, who: str | None, at: str | None,
         kind: str = "feedback") -> dict[str, Any] | None:
    """Keep one pushed record (masked); None when it is kept already, or the project is archived (read-only)."""
    from kernel.signal_record import mask_personal

    if project.meta.get("archived"):
        return None
    rec = {"id": str(rid)[:120], "text": mask_personal(str(text or "").strip() or "(no words)", 2000),
           "who": mask_personal(str(who or ""), 60) or None, "at": at, "kind": kind}
    with updating_json(project.path(FILE), {}) as doc:
        rows = doc.setdefault(channel, [])
        if any(r["id"] == rec["id"] for r in rows):
            return None
        rows.append(rec)
        doc[channel] = rows[-CAP:]
    project.log("signal_inbox_received", {"channel": channel, "id": rec["id"], "kind": kind})
    return rec


def read(factory: Any, project: Any, src: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """The adapter: the records of the source's channel (``where``), as people said them."""
    from kernel import signal_adapters as sa

    out = []
    for r in channels(project).get(str(src.get("where") or ""), []):
        rec = sa.record({"text": r["text"], "at": r.get("at")}, rid=r["id"], who=r.get("who") or "someone",
                        kind=r.get("kind") or "feedback", status="open")
        rec.update(voice="machine" if str(src.get("where", "")).startswith("hook:") else "person",
                   path=f"{FILE} ({src.get('where')})")
        out.append(rec)
    return out, 0


def live(project: Any, src: dict[str, Any]) -> list[dict[str, Any]]:
    """The source's records as they are now (a push-fed source needs no morning read to count)."""
    return read(project.factory, project, src)[0]


def _hooks(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel import hooks

    return [s for s in hooks.sources(factory) if s.get("state") == "active" and s.get("becomes") == "project_signal"
            and project.pid in (s.get("projects") or [])]


def finds(factory: Any, project: Any) -> list[dict[str, Any]]:
    """The project's feedback chat and doorbells, each a connectable find of the Square."""
    from kernel import signal_detect as sd
    from kernel import telegram_feedback

    kept, out = channels(project), []
    chat = telegram_feedback.chat_of(project)
    if chat:
        where = f"telegram:{chat}"
        n = len(kept.get(where, []))
        out.append(sd.proposal(f"{KEY}telegram", "chat", "inbox", "the project's Telegram feedback chat", where,
                               count=n, said=f"{n} messages kept from the feedback chat {chat}",
                               samples=[r["text"][:140] for r in kept.get(where, [])[-3:]],
                               why="what people write in this chat arrives as it is said (the bot's token is "
                                   "platform-wide; the chat is this project's)"))
    for h in _hooks(factory, project):
        where = f"hook:{h['id']}"
        n = len(kept.get(where, []))
        out.append(sd.proposal(f"{KEY}hook:{h['id']}", "issues", "inbox", f"the doorbell {h['id']} ({h['scheme']})",
                               where, count=n, said=f"{n} rings kept (ids only)",
                               samples=[r["text"][:140] for r in kept.get(where, [])[-3:]],
                               why="each verified ring arrives as it comes; a ring keeps its ids, never its text"))
    return out


__all__ = ["CAP", "FILE", "KEY", "channels", "finds", "keep", "live", "read"]
