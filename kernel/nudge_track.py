"""Did the agent see it, send it again, read and answer the reply (FR-SWM2-AC-6): the nudge tracker's last mile.

A nudge (kernel/nudge.py) goes sent, delivered, answered. Between delivered and answered a person could not tell
whether the session acted on it at all, and a delivered nudge nobody answered had no way to be sent again. Here:

- ``seen``: the step between delivered and answered. It is done when, after the delivery, the session that took it
  shows a later event of its own (its hook's presence beat, kernel/agent_hook.py, later than the delivering one), or
  an agent post refers to the nudge's message; it says which ("its next tool call at 10:42");
- ``can_resend`` and ``resend``: a nudge delivered and unanswered for ``RESEND_MIN`` minutes, a withdrawn one, or one
  sent and stalled undelivered is sent again as a new nudge (``refs.resend_of`` the first), to the same session or to
  another one named; a sent one is withdrawn first, so the two never both wait. Logged ``nudge_resent``;
- ``reply``: a person's follow-up to the agent's answer, threaded under it in the channel (``refs.message`` the
  answer) and sent to the same session as a new nudge;
- ``reply_ref``: the agent's answer as an id and a link to it in the channel.

Every write is a named person's, signed; the ledger keeps ids and who, never the text.
"""

from __future__ import annotations

from typing import Any

from kernel import nudge
from kernel.swarm_tracker import moment as _at  # a stamp read as an aware time, or None

RESEND_MIN = 30
EVENT_WORDS = {"PostToolUse": "tool call", "UserPromptSubmit": "prompt", "Stop": "stop", "SessionStart": "start",
               "Notification": "notice", "SessionEnd": "end"}


def _later(a: Any, b: Any) -> bool:
    """Whether time ``b`` is after time ``a``, both read."""
    x, y = _at(a), _at(b)
    return bool(x and y and y > x)


def _beat(presence: dict[str, dict[str, Any]], session: str) -> dict[str, Any] | None:
    """The session's last presence beat, by its full id or the first characters given."""
    if not session:
        return None
    hit = presence.get(session)
    return hit or next((p for sid, p in presence.items() if sid.startswith(session) or session.startswith(sid)), None)


def _post_about(n: dict[str, Any], d: dict[str, Any], msgs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """An agent's post after the delivery that replies to the nudge's message or names the nudge."""
    for m in msgs:
        if (m.get("author") or {}).get("kind") != "agent" or not _later(d.get("at"), m.get("at")):
            continue
        if (m.get("refs") or {}).get("message") == n.get("message") or n["id"] in str(m.get("text") or ""):
            return m
    return None


def seen(n: dict[str, Any], presence: dict[str, dict[str, Any]], msgs: list[dict[str, Any]]) -> dict[str, Any]:
    """The Seen step: the delivered session acted after the delivery, or an agent post refers to the nudge."""
    d = n.get("delivered") or {}
    step = {"key": "seen", "word": "Seen", "done": False, "at": None, "said": "not delivered yet"}
    if not d:
        return step
    post = _post_about(n, d, msgs)
    if post:
        return step | {"done": True, "at": post["at"], "said": f"the agent posted {post['id']} about it",
                       "ref": post["id"]}
    beat = _beat(presence, str(d.get("session") or ""))
    if beat and _later(d.get("at"), beat.get("at")):
        word = EVENT_WORDS.get(str(beat.get("event")), str(beat.get("event") or "event"))
        return step | {"done": True, "at": beat["at"], "said": f"its next {word} at {str(beat['at'])[11:16]}"}
    return step | {"said": f"session {str(d.get('session'))[:8]} has not acted since it was delivered"}


def with_seen(steps: list[dict[str, Any]], n: dict[str, Any], presence: dict[str, dict[str, Any]],
              msgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The nudge's steps with Seen between delivered and answered; an answer is seen too."""
    if any(s["key"] == "seen" for s in steps):
        return steps
    got = seen(n, presence, msgs)
    answered = next((s for s in steps if s["key"] == "answered" and s.get("done")), None)
    if answered and not got["done"]:
        got = got | {"done": True, "at": answered.get("at"), "said": "it answered"}
    at = next((i for i, s in enumerate(steps) if s["key"] == "answered"), len(steps))
    return [*steps[:at], got, *steps[at:]]


def minutes_since(stamp: Any, now: Any) -> float | None:
    x, y = _at(stamp), _at(now)
    return (y - x).total_seconds() / 60 if x and y else None


def can_resend(n: dict[str, Any], now: str) -> str | None:
    """Why the nudge may be sent again now (its state in words), or None when it may not."""
    if n.get("answer"):
        return None
    if n["state"] == "withdrawn":
        return "it was withdrawn"
    if n["state"] == "delivered":
        waited = minutes_since((n.get("delivered") or {}).get("at"), now)
        return f"delivered {round(waited)} min ago and not answered" if waited is not None and waited >= RESEND_MIN \
            else None
    if n["state"] == "sent" and (minutes_since(n.get("at"), now) or 0) >= nudge.STALL_MIN:
        return "it was never delivered"
    return None


def _find(project: Any, nid: str) -> dict[str, Any]:
    hit = next((n for n in nudge.listed(project) if n["id"] == str(nid or "").strip().upper()), None)
    if hit is None:
        raise nudge.NudgeRefused(f"no nudge {nid}")
    return hit


def resend(project: Any, nid: str, *, person: str, persona: str, session: str | None = None) -> dict[str, Any]:
    """Send a nudge again as a new one, to the same session or the one named; a sent one is withdrawn first."""
    nudge._signs(person, persona)
    n = _find(project, nid)
    why = can_resend(n, project.factory.clock.stamp())
    if why is None:
        state = "answered" if n.get("answer") else n["state"]
        raise nudge.NudgeRefused(f"{n['id']} is {state}: a nudge is sent again once it was withdrawn, or delivered "
                                 f"and not answered for {RESEND_MIN} min, or never delivered")
    sess = session or n.get("session") or None
    nudge._checked(n["to"], sess, n["kind"], n["text"])
    if n["state"] == "sent":
        nudge.withdraw(project, n["id"], person=person, persona=persona)
    refs = {k: v for k, v in (n.get("refs") or {}).items() if k != "resend_of"} | {"resend_of": n["id"]}
    made = nudge.create(project, to=n["to"], text=n["text"], person=person, persona=persona, kind=n["kind"],
                        session=sess, refs=refs)
    project.log("nudge_resent", {"id": made["id"], "of": n["id"], "session": made.get("session"), "person": person,
                                 "persona": persona})
    return made | {"resent_because": why}


def reply_ref(item: dict[str, Any], pid: str) -> dict[str, Any] | None:
    """The agent's answer to a tracker item: its id, when, by whom and where it is in the channel."""
    answer = item.get("answer") or {}
    if not answer.get("id"):
        return None
    return {"id": answer["id"], "at": answer.get("at"), "by": answer.get("by"),
            "href": f"#/p/{pid}/agents/{answer['id']}"}


def reply(project: Any, nid: str, text: str, *, person: str, persona: str) -> dict[str, Any]:
    """A person's follow-up to the agent's answer: threaded under the answer, sent to the session that answered."""
    nudge._signs(person, persona)
    n = _find(project, nid)
    answer = n.get("answer") or {}
    if not answer.get("id"):
        raise nudge.NudgeRefused(f"{n['id']} has no answer yet to reply to: send it again or wait for it")
    sess = str((n.get("delivered") or {}).get("session") or n.get("session") or "")[:8] or None
    made = nudge.create(project, to=n["to"], text=text, person=person, persona=persona, kind="ask", session=sess,
                        refs={"message": answer["id"], "reply_of": n["id"]})
    return made | {"reply_to": answer["id"]}


__all__ = ["RESEND_MIN", "can_resend", "minutes_since", "reply", "reply_ref", "resend", "seen", "with_seen"]
