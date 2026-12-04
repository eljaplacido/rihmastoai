"""Telegram replies linked to their asks (M-012 D, FR-ITR1).

A message Rihmasto sends into the Telegram group for asks (``send_ask``: a people-in-the-loop ask HQ-<n> or an agent
ask AK-<n>) keeps its Telegram message id here, beside the project, the ask ids and the link it carried: never its
text. A reply in the group (``on_message``, from the bot's webhook) is linked to those asks by the message it answers,
or by an ask id written in it. A Telegram user is not a signed person, so the reply is filed as a proposed answer in
the project's agent channel; a person accepts it with one signed click (``accept``): ``hitl.answer`` or
``asks.answer`` with ``via='telegram'`` and the comment "from @x via Telegram". Nothing answers an ask before that.

The map is ``_factory/telegram_threads.json`` ``{"threads": [{chat_id, message_id, project, asks, link, at}]}``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from kernel.store import updating_json

FILE = "telegram_threads.json"
MAX_THREADS = 500
ASK_ID = re.compile(r"\b(HQ-\d{3,6}|AK-\d{4,6})\b", re.I)


class ReplyRefused(ValueError):
    """A reply that cannot be accepted, with why."""


def _home(factory: Any, create: bool = True) -> Any:
    from kernel.learn import factory_project

    return factory_project(factory, create=create)


def threads(factory: Any) -> list[dict[str, Any]]:
    home = _home(factory, create=False)
    doc = home.read(FILE, {}) if home is not None else {}
    return list((doc or {}).get("threads") or [])


def remember(factory: Any, *, chat_id: Any, message_id: Any, project: str, asks: list[str],
             link: str | None = None) -> dict[str, Any]:
    """Keep which asks a sent Telegram message carried (no text)."""
    row = {"chat_id": str(chat_id), "message_id": int(message_id), "project": project,
           "asks": [a.upper() for a in asks][:20], "link": link, "at": factory.clock.stamp()}
    home = _home(factory)
    with updating_json(home.path(FILE), {"threads": []}) as doc:
        doc["threads"] = (doc.get("threads") or [])[-(MAX_THREADS - 1):] + [row]
    return row


def thread_of(factory: Any, chat_id: Any, message_id: Any) -> dict[str, Any] | None:
    key = (str(chat_id), str(message_id))
    return next((t for t in reversed(threads(factory)) if (t["chat_id"], str(t["message_id"])) == key), None)


def send_ask(factory: Any, project: Any, ask_ids: list[str], text: str, *, link: str | None = None,
             environ: Mapping[str, str] | None = None, post: Any = None) -> dict[str, Any]:
    """Send ``text`` for the asks into the group, prefixed ``[HQ-012]``, and keep the thread when it is delivered."""
    from kernel import telegram_bot

    ids = [a.upper() for a in ask_ids if ASK_ID.fullmatch(str(a))]
    head = "".join(f"[{a}]" for a in ids)
    out = telegram_bot.send_message(factory, f"{head} {text}".strip(), environ=environ, post=post)
    if out.get("ok") and out.get("message_id") is not None:
        remember(factory, chat_id=telegram_bot.config(factory, environ)["chat_id"], message_id=out["message_id"],
                 project=project.pid, asks=ids, link=link)
        out["thread"] = True
    return out


def _open_asks(project: Any, ids: list[str]) -> list[str]:
    from kernel import asks, hitl

    out = []
    for aid in ids:
        try:
            row = hitl.get(project, aid) if aid.startswith("HQ-") else asks.get(project, aid)
        except (KeyError, ValueError):
            continue
        if row.get("state") in ("open", "delivered", None):
            out.append(aid)
    return out


def on_message(factory: Any, project: Any, msg: dict[str, Any], who: str, text: str) -> dict[str, Any] | None:
    """A group message that answers asks: by the message it replies to, else by an ask id in it. It is filed as a
    proposed answer (open) for a person to accept; None when it names no open ask of this project."""
    from kernel import agent_channel as ch

    replied = msg.get("reply_to_message") or {}
    t = thread_of(factory, (msg.get("chat") or {}).get("id"), replied.get("message_id")) if replied else None
    ids = list(t["asks"]) if t and t.get("project") == project.pid else []
    ids = ids or sorted({m.upper() for m in ASK_ID.findall(text)})
    ids = _open_asks(project, ids)
    if not ids:
        return None
    posted = ch.post(project, author=ch.person(f"{who} (Telegram)", "end_user"), kind="proposal", state="open",
                     text=f"[Proposed answer to {', '.join(ids)} from {who} via Telegram] {text[:2000]}",
                     trace={"telegram": {"from": who, "asks": ids, "words": text[:2000],
                                         "by_reply": bool(t), "link": (t or {}).get("link")}})
    project.log("telegram_reply_filed", {"from": who, "asks": ids, "message": posted["id"], "by_reply": bool(t)})
    return {"proposal": posted["id"], "asks": ids}


def replies(project: Any, ask_id: str | None = None, state: str = "open") -> list[dict[str, Any]]:
    """The Telegram replies proposed as answers, open ones by default, for one ask or all."""
    from kernel import agent_channel as ch

    out = []
    for m in ch.messages(project):
        tg = (m.get("trace") or {}).get("telegram")
        if m.get("kind") != "proposal" or not tg or (state and m.get("state") != state):
            continue
        if ask_id and ask_id.upper() not in tg.get("asks", []):
            continue
        out.append({"id": m["id"], "at": m.get("at"), "from": tg.get("from"), "asks": tg.get("asks", []),
                    "words": tg.get("words", ""), "state": m.get("state")})
    return out


def _validate_accept(project: Any, ids: list[str], words: str, comment: str, *, persona: str) -> None:
    """Validate every targeted open ask before mutating any of them (no partial apply)."""
    from kernel import agent_channel as ch
    from kernel import asks, hitl
    from kernel.canon import DecisionRefused

    for aid in ids:
        if aid.startswith("HQ-"):
            item = hitl.get(project, aid)
            if persona != item["to"]["persona"]:
                raise DecisionRefused(hitl.not_yours(aid, item["to"]["persona"], persona))
            hitl._answer_ok(item, words)
        else:
            asks._settled(project, aid)
            asks._clean(f"{words}\n({comment})", ch.MAX_TEXT, "text", required=True)


def accept(project: Any, mid: str, *, person: str, persona: str, answer: str | None = None) -> dict[str, Any]:
    """A person accepts a Telegram reply as the answer of its asks, signed: hitl.answer or asks.answer, via telegram.
    ``answer``: the option chosen for a decision ask (the reply's words otherwise)."""
    from kernel import agent_channel as ch
    from kernel import asks, hitl
    from kernel.people import PERSONAS, is_person

    if not is_person(person) or persona not in PERSONAS:
        raise ReplyRefused(f"{person!r} is not a person with a persona: a person accepts a Telegram reply")
    row = next((r for r in replies(project, state="") if r["id"] == mid), None)
    if row is None:
        raise ReplyRefused(f"{mid} is not a Telegram reply in {project.pid}")
    if row["state"] != "open":
        raise ReplyRefused(f"{mid} is already {row['state']}")
    words = str(answer or row["words"]).strip()
    comment = f"from {row['from']} via Telegram"
    open_ids = _open_asks(project, row["asks"])
    if not open_ids:
        raise ReplyRefused(f"{', '.join(row['asks'])}: nothing open to answer any more")
    _validate_accept(project, open_ids, words, comment, persona=persona)
    done = []
    for aid in open_ids:
        if aid.startswith("HQ-"):
            hitl.answer(project, aid, answer=words, person=person, persona=persona, comment=comment, via="telegram")
        else:
            asks.answer(project, aid, f"{words}\n({comment})", person=person, persona=persona, via="telegram")
        done.append(aid)
    ch.settle(project, mid, verdict="confirm", person_name=person, persona=persona, note=comment)
    project.log("telegram_reply_accepted", {"message": mid, "asks": done, "person": person, "persona": persona})
    return {"accepted": mid, "asks": done, "said": f"{', '.join(done)} answered from {row['from']}'s Telegram reply, "
                                                    f"signed by {person}."}


__all__ = ["ASK_ID", "FILE", "ReplyRefused", "accept", "on_message", "remember", "replies", "send_ask", "thread_of",
           "threads"]
