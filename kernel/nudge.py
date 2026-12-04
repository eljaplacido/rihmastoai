"""Nudge any coding agent on a project, and see whether it got there (FR-SWM1).

The owner (2026-11-30): questions put to Claude Code on a project never reached the session that was working, and
the person could not tell whether a question was delivered, to which session, or why not. A nudge is a person's
question or instruction to a coding agent (any session of a tool, or one session), kept in the project's
**mailbox** (``agent_mailbox.json`` in the project's Rihmasto folder) with its delivery:

- ``create``: a signed person nudges an agent. The nudge is posted in the project's agent channel (``@claude-code
  ...``, so a session that reads the channel sees it too), kept in the mailbox as **sent**, and the mailbox's small
  pending index (``agent_mailbox.pending.json``) is rewritten, so the hook in a running session finds it with one
  small read. Only a named person creates a nudge: an agent's post never becomes a nudge to another agent;
- ``claim``: the hook Rihmasto installs in a coding agent's session (kernel/agent_hook.py) takes the nudges sent to
  that session, or to any session of its tool, marks them **delivered** (which session, by which hook event, when)
  and gets the text to put into the session. Under the mailbox's lock: two hooks at once never deliver one nudge
  twice. A withdrawn nudge is never delivered;
- **answered**: the agent's own post in the channel with ``reply_to`` the nudge's message (``rihma_channel_post``
  over MCP, or ``rihmasto channel ... --reply-to``);
- ``withdraw``: a person takes back a nudge not yet delivered.

``listed`` gives each nudge with its three steps, sent, delivered, answered, and when one is stalled, why and the fix
(kernel/swarm_reach.py says whether the agent can hear it at all). The ledger keeps ids and who, never the text
(``nudge_created``, ``nudge_delivered``, ``nudge_withdrawn``); the text is in the channel only.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import agent_channel as ch
from kernel.people import PERSONAS, is_person
from kernel.store import updating_json, write_json

FILE = "agent_mailbox.json"
PENDING = "agent_mailbox.pending.json"
ANY = "coding-agent"
TARGETS = {"claude-code": "Claude Code", "cursor": "Cursor", "codex": "Codex", "opencode": "OpenCode",
           "agy": "Antigravity CLI", ANY: "any coding agent"}
KINDS = {"ask": "asks", "instruct": "tells", "handoff": "hands you"}
MAX_TEXT = 2000
KEPT = 300                    # the newest nudges kept in the mailbox
STALL_MIN = 15                # a nudge not delivered after this many minutes is stalled
DEDUPE_MIN = 10               # the same nudge to the same agent within this many minutes is refused


class NudgeRefused(ValueError):
    """A nudge the mailbox does not take, with the reason."""


def _blank() -> dict[str, Any]:
    return {"schema": "rihmasto.agent_mailbox/1", "nudges": []}


def read(project: Any) -> dict[str, Any]:
    found = project.read(FILE, None)
    return found if isinstance(found, dict) and isinstance(found.get("nudges"), list) else _blank()


def _pending_index(doc: dict[str, Any]) -> dict[str, Any]:
    """What the fast hook reads: how many nudges wait for each tool, and for each named session."""
    targets: dict[str, int] = {}
    for n in doc["nudges"]:
        if n["state"] == "sent":
            key = n["to"] + (f":{n['session']}" if n.get("session") else "")
            targets[key] = targets.get(key, 0) + 1
    return {"targets": targets}


def _write_pending(project: Any, doc: dict[str, Any]) -> None:
    write_json(project.path(PENDING), _pending_index(doc))


def _signs(person: str, persona: str) -> None:
    if not is_person(person) or persona not in PERSONAS:
        raise NudgeRefused(f"{person!r} is not a person with a persona: a nudge is a named person's, signed")


def _checked(to: str, session: str | None, kind: str, text: str) -> tuple[str, str | None, str]:
    to = str(to or "").strip().lower()
    if to not in TARGETS:
        raise NudgeRefused(f"a nudge goes to one of {', '.join(TARGETS)}")
    if kind not in KINDS:
        raise NudgeRefused(f"a nudge's kind is one of {', '.join(KINDS)}")
    sess = str(session or "").strip().lower() or None
    if sess is not None and (len(sess) < 6 or not all(c.isalnum() or c == "-" for c in sess)):
        raise NudgeRefused("a session is named by at least the first 6 characters of its id")
    body = " ".join(str(text or "").split())
    if not body:
        raise NudgeRefused("say what to ask or tell the agent")
    if len(body) > MAX_TEXT:
        raise NudgeRefused(f"a nudge is at most {MAX_TEXT} characters")
    return to, sess[:8] if sess else None, body


def _minutes(a: str | None, b: str | None) -> float | None:
    try:
        x = dt.datetime.fromisoformat(str(a).replace("Z", "+00:00"))
        y = dt.datetime.fromisoformat(str(b).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (y - x).total_seconds() / 60


def create(project: Any, *, to: str, text: str, person: str, persona: str, kind: str = "ask",
           session: str | None = None, refs: dict[str, Any] | None = None) -> dict[str, Any]:
    """A signed person nudges an agent: posted in the channel, kept in the mailbox as sent."""
    _signs(person, persona)
    to, sess, body = _checked(to, session, kind, text)
    now = project.factory.clock.stamp()
    for n in reversed(read(project)["nudges"]):
        if (n["to"], n.get("session"), n["text"], n["state"]) == (to, sess, body, "sent") \
                and (_minutes(n["at"], now) or 0) < DEDUPE_MIN:
            raise NudgeRefused(f"already sent: {n['id']} at {n['at'][11:16]}, not delivered yet; withdraw it or "
                               "wait for it")
    word = "question" if kind == "ask" else "note"
    head = f"@{to}" + (f" (session {sess})" if sess else "")
    chref = {k: v for k, v in (refs or {}).items() if k in ("tasks", "cards", "message") and v}
    msg = ch.post(project, author=ch.person(person.strip(), persona), kind=word, text=f"{head} {body}",
                  refs=chref or None)
    return _keep(project, to=to, sess=sess, kind=kind, body=body, person=person, persona=persona,
                 message=msg["id"], refs=refs, at=now)


def _keep(project: Any, *, to: str, sess: str | None, kind: str, body: str, person: str, persona: str,
          message: str, refs: dict[str, Any] | None, at: str, also: list[str] | None = None) -> dict[str, Any]:
    with updating_json(project.path(FILE), _blank()) as doc:
        nums = [int(n["id"][2:]) for n in doc["nudges"] if str(n.get("id", "")).startswith("N-")]
        nudge = {"id": f"N-{(max(nums) if nums else 0) + 1:04d}", "to": to, "session": sess, "kind": kind,
                 "text": body, "by": person.strip(), "persona": persona, "at": at, "message": message,
                 "also": list(also or []), "refs": {k: v for k, v in (refs or {}).items() if v}, "state": "sent",
                 "delivered": None}
        doc["nudges"] = (doc["nudges"] + [nudge])[-KEPT:]
        _write_pending(project, doc)
    project.log("nudge_created", {"id": nudge["id"], "to": to, "session": sess, "kind": kind,
                                  "message": message, "person": person.strip(), "persona": persona})
    return nudge


def from_channel(project: Any, msg: dict[str, Any], *, to: str, question: str, asked: str) -> dict[str, Any] | None:
    """A person's question that Rihma put to a coding agent in the channel (kernel/channel_consult.py), kept as a
    nudge too, so a hook delivers it into the running session and the tracker follows it. None when the author is
    not a person (only a person's message becomes a nudge)."""
    a = msg.get("author") or {}
    if a.get("kind") != "person" or not is_person(str(a.get("name") or "")) or a.get("persona") not in PERSONAS:
        return None
    target = to if to in TARGETS else ANY
    body = " ".join(str(question or "").split())[:MAX_TEXT] or "(see the message)"
    return _keep(project, to=target, sess=None, kind="ask", body=body, person=str(a["name"]),
                 persona=str(a["persona"]), message=msg["id"], refs=None, at=project.factory.clock.stamp(),
                 also=[asked])


def _for(n: dict[str, Any], harness: str, session: str) -> bool:
    return n["state"] == "sent" and n["to"] in (harness, ANY) and (
        not n.get("session") or str(session or "").lower().startswith(n["session"]))


def claim(project: Any, harness: str, session: str, event: str, *, how: str = "hook",
          machine: str | None = None) -> list[dict[str, Any]]:
    """The nudges waiting for this session (or any session of its tool), marked delivered now, once: by the hook here,
    or by the remote hook on another machine (kernel/nudge_pull.py, ``how`` "remote hook" and its ``machine``)."""
    if not project.path(FILE).is_file():
        return []
    now = project.factory.clock.stamp()
    taken = []
    with updating_json(project.path(FILE), _blank()) as doc:
        for n in doc["nudges"]:
            if _for(n, harness, session):
                n["state"] = "delivered"
                n["delivered"] = {"session": str(session or "")[:36], "harness": harness, "event": event, "at": now,
                                  "how": how, **({"machine": machine} if machine else {})}
                taken.append(dict(n))
        if taken:
            _write_pending(project, doc)
    for n in taken:
        project.log("nudge_delivered", {"id": n["id"], "session": n["delivered"]["session"], "harness": harness,
                                        "event": event, "message": n["message"],
                                        **({"how": how, "machine": machine} if machine else {})})
    return taken


def withdraw(project: Any, nid: str, *, person: str, persona: str) -> dict[str, Any]:
    """A person takes back a nudge that was not delivered yet."""
    _signs(person, persona)
    with updating_json(project.path(FILE), _blank()) as doc:
        hit = next((n for n in doc["nudges"] if n["id"] == nid), None)
        if hit is None:
            raise NudgeRefused(f"no nudge {nid}")
        if hit["state"] != "sent":
            raise NudgeRefused(f"{nid} is {hit['state']} already: only a nudge not yet delivered is withdrawn")
        hit["state"] = "withdrawn"
        hit["withdrawn"] = {"by": person.strip(), "at": project.factory.clock.stamp()}
        _write_pending(project, doc)
        out = dict(hit)
    project.log("nudge_withdrawn", {"id": nid, "person": person.strip(), "persona": persona})
    return out


def delivered_text(project: Any, n: dict[str, Any], operator: str = "<your name>") -> str:
    """What the agent reads in its session: who says what, through Rihmasto, and how to answer."""
    from kernel.ide_connect import _shim

    harness = n.get("delivered", {}).get("harness") if n.get("delivered") else n["to"]
    agent = harness if harness in TARGETS and harness != ANY else "claude-code"
    said = f"[Rihmasto] {n['by']} {KINDS[n['kind']]} you, through Rihmasto ({n['id']}, message {n['message']}): " \
           f"{n['text']}"
    reply = (f"\nAnswer in the project's agent channel with reply_to {n['message']}: `rihma_channel_post` over MCP "
             f"(kind answer, reply_to {n['message']}), or run `\"{_shim(project)}\" channel {project.pid} post --as "
             f"{agent} --person \"{operator}\" --persona developer --kind answer --reply-to {n['message']} --text "
             "\"...\"`.")
    brief = __import__("kernel.handoff_live", fromlist=["brief_text"]).brief_text   # a hand-off's whole brief (SWM2)
    return said + reply + brief(project, n)


# -- the tracker ---------------------------------------------------------------------------------------------------

def _answers(project: Any) -> dict[str, dict[str, Any]]:
    """An agent's reply by the message it answers (its first reply)."""
    out: dict[str, dict[str, Any]] = {}
    for m in ch.read(project).get("messages") or []:
        ref = (m.get("refs") or {}).get("message")
        if m["author"]["kind"] == "agent" and isinstance(ref, str) and ref not in out:
            out[ref] = {"id": m["id"], "at": m["at"], "by": m["author"].get("name")}
    return out


def steps(n: dict[str, Any], answer: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Sent, delivered, answered: each done or not, with how and when."""
    d = n.get("delivered") or {}
    return [{"key": "sent", "done": True, "at": n["at"], "said": f"sent by {n['by']}", "ref": n["message"]},
            {"key": "delivered", "done": bool(d), "at": d.get("at"),
             "said": (f"{d.get('event')} {d.get('how') or 'hook'}" + (f" on {d['machine']}" if d.get("machine") else "")
                      + f", session {str(d.get('session'))[:8]}" if d else
                      "withdrawn" if n["state"] == "withdrawn" else "not delivered yet")},
            {"key": "answered", "done": bool(answer), "at": (answer or {}).get("at"),
             "said": f"answered in {answer['id']} by {answer['by']}" if answer else "no answer yet",
             "ref": (answer or {}).get("id")}]


def listed(project: Any, now: str | None = None) -> list[dict[str, Any]]:
    """Every nudge, the newest first, with its steps, its state word and how long it has waited."""
    now = now or project.factory.clock.stamp()
    answers = _answers(project)
    out = []
    for n in reversed(read(project)["nudges"]):
        answer = next((answers[m] for m in [n["message"], *(n.get("also") or [])] if m in answers), None)
        state = "answered" if answer else n["state"]
        waited = _minutes(n["at"], now) or 0
        out.append(n | {"state": state, "answer": answer, "steps": steps(n, answer), "waited_min": round(waited),
                        "stalled": state == "sent" and waited >= STALL_MIN, "target": TARGETS.get(n["to"], n["to"])})
    return out


def open_count(project: Any) -> int:
    return sum(1 for n in listed(project) if n["state"] in ("sent", "delivered"))


__all__ = ["ANY", "FILE", "KINDS", "NudgeRefused", "PENDING", "TARGETS", "claim", "create", "delivered_text",
           "from_channel", "listed", "open_count", "read", "steps", "withdraw"]
