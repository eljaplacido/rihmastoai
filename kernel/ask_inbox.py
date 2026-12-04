"""Asks reach agents on other machines and in deployments without a person copying them (FR-XAG2).

An ask (kernel/asks.py) reached an agent elsewhere only by a person: Copy for the other agent, or a reply link made
for that one ask. Here a named person gives an agent at a place an **inbox token** (a kind of kernel/scoped_tokens.py,
``xq_``): scoped to the agent (``claude-code``), its place (a machine of the machines list, kernel/machines.py, or a
deployment ``<pid>:<env>``) and the projects it may hear (one, several, or ``*`` for all), for 1 to 90 days (30 by
default), shown once and kept only as its sha256. Who may issue and revoke it is the machines list's own rule
(``machines.editors``: a developer or IT alone, IT in a team), so it is a platform-wide setting scoped per project.

The agent (or its poller, tools/rihma_ask_poller.py, or a deployed service's own code) calls the intake door
(kernel/intake_door.py) with the token in ``X-Rihmasto-Token``:

- ``POST /i/v1/asks``: the open asks to that agent at that place, or naming no machine, across its projects, oldest
  first, at most ``MAX_PENDING``; each is marked delivered ``how`` ``inbox`` (once);
- ``POST /i/v1/asks/answer`` ``{project, ask, answer}``: the answer, filed in the project's agent channel as a reply to
  the ask in the agent's name, vouched for by the person who issued the token (``via`` ``inbox``). An ask outside the
  token's scope, a settled ask, an expired or revoked token are refused, each with why.

The ledger keeps ``ask_inbox_issued`` and ``ask_inbox_revoked`` (id, agent, place, projects, who) and
``ask_inbox_polled`` when a poll delivered something (the token's id and how many), never a word of an ask or the
token. Each token counts its polls, deliveries and answers and when it last fetched.
"""

from __future__ import annotations

import json
import re
from typing import Any

from kernel import agent_channel as ch
from kernel import asks, machines, scoped_tokens
from kernel.learn import FACTORY_PID, factory_project

KIND = "ask_inbox"
ISSUED, REVOKED, POLLED = "ask_inbox_issued", "ask_inbox_revoked", "ask_inbox_polled"
MAX_PENDING = 20
EVERY_S = 60
PLACE_ENV = re.compile(r"([a-z0-9][a-z0-9-]{0,80}):([a-z0-9][a-z0-9_-]{0,30})\Z")
POLLER = "rihma_ask_poller.py"


def _refused(why: str, status: int = 400) -> scoped_tokens.TokenRefused:
    return scoped_tokens.TokenRefused(why, status)


def place_of(factory: Any, place: Any) -> str:
    """A place an agent works: a machine of the list (by name or alias), or a deployment ``<pid>:<env>``."""
    word = str(place or "").strip().lower()
    m = PLACE_ENV.match(word)
    if m:
        if m.group(1) not in {p.pid for p in factory.projects()}:
            raise _refused(f"there is no project {m.group(1)} for the deployment {word}")
        return word
    hit = machines.resolve(factory, word) or machines.get(factory, word)
    if hit is None:
        raise _refused("an inbox is for a machine of the machines list (add it in Settings > Machines first) or a "
                       "deployment named <project>:<environment>")
    return str(hit["name"])


def _scope(factory: Any, asked: dict[str, Any]) -> dict[str, Any]:
    agent = str(asked.get("agent") or "").strip().lower()
    if not ch.NAME.match(agent):
        raise _refused("an inbox is for a named agent (claude-code, codex, cursor, or the name you gave it)")
    place = place_of(factory, asked.get("place"))
    projects = asked.get("projects") or ["*"]
    if not isinstance(projects, list) or not all(isinstance(p, str) for p in projects):
        raise _refused("projects is a list of project ids, or [\"*\"] for all")
    if "*" in projects:
        return {"agent": agent, "place": place, "projects": ["*"]}
    known = {p.pid for p in factory.projects()}
    unknown = sorted(set(projects) - known)
    if unknown:
        raise _refused(f"there is no project {unknown[0]}")
    return {"agent": agent, "place": place, "projects": sorted(set(projects))}


scoped_tokens.register(scoped_tokens.Kind(
    key=KIND, prefix="xq_", label="inbox token", issuers=machines.editors, scope=_scope, issued=ISSUED,
    revoked=REVOKED, logged=("agent", "place", "projects"), days=(1, 30, 90), per_minute=30))


def command(front: str | None, token: str = "<the token>") -> dict[str, str]:
    """How the agent's machine fetches its asks: the poller, dropping each ask as a file, or piping it to an agent."""
    base = (front or "https://<this cockpit's https front>").rstrip("/")
    head = f"python {POLLER} --url {base} --token-env RIHMA_ASK_TOKEN --every {EVERY_S}"
    return {"env": f"RIHMA_ASK_TOKEN={token}", "drop": f"{head} --drop ./rihma-asks",
            "run": f"{head} --run \"claude -p\"", "once": f"{head} --drop ./rihma-asks --once",
            "curl": f"curl -s -X POST {base}/i/v1/asks -H 'Content-Type: application/json' "
                    f"-H 'X-Rihmasto-Token: {token}' -d '{{}}'"}


def issue(factory: Any, *, agent: str, place: str, projects: list[str] | None, person: str, persona: str,
          days: int | None = None, front: str | None = None) -> dict[str, Any]:
    """A new inbox token, shown once, with the poller's command line for the agent's machine."""
    got = scoped_tokens.issue(factory, KIND, {"agent": agent, "place": place, "projects": projects or ["*"]},
                              person=person, persona=persona, days=days)
    scope = got["scope"]
    return {"id": got["id"], "token": got["token"], "expires": got["expires"], **scope, "local_only": front is None,
            "endpoint": f"{(front or '').rstrip('/')}/i/v1/asks" if front else None,
            "how": command(front, got["token"]),
            "said": f"Inbox token {got['id']}: asks to {scope['agent']} on {scope['place']} now reach it by its "
                    f"poller. Shown once: copy it now. It lasts until {got['expires'][:10]}."
                    + ("" if front else " This cockpit has no https front yet (--public-origin): another machine "
                       "reaches it only through one.")}


def listed(factory: Any) -> list[dict[str, Any]]:
    """Every inbox token: agent, place, projects, who, expiry, when it last fetched and its counts; never the token."""
    out = []
    for r in scoped_tokens.listed(factory, KIND):
        counts, scope = r.get("counts") or {}, r.get("scope") or {}
        out.append({"id": r["id"], "agent": scope.get("agent"), "place": scope.get("place"),
                    "projects": scope.get("projects"), "person": r.get("person"), "made_at": r.get("made_at"),
                    "expires": r.get("expires"), "state": r.get("state"), "last_polled": r.get("last_used_at"),
                    "polls": int(counts.get("polls") or 0), "delivered": int(counts.get("delivered") or 0),
                    "answered": int(counts.get("answered") or 0)})
    return out


def stored_id(tid: Any) -> str:
    """An inbox token's id as it is kept (``XQ-`` and lower-case hex), however it was typed."""
    text = str(tid or "").strip()
    return "XQ-" + text[3:].lower() if text[:3].upper() == "XQ-" else text


def revoke(factory: Any, tid: str, *, person: str, persona: str, why: str = "") -> dict[str, Any]:
    tid = stored_id(tid)
    got = scoped_tokens.revoke(factory, KIND, tid, person=person, persona=persona, why=why)
    return {"id": tid, "state": got["state"], "said": f"Inbox token {tid} revoked: its poller is refused from now on."}


def live_for(factory: Any, agent: str, place: str | None) -> list[dict[str, Any]]:
    """The live inbox tokens that carry asks to ``agent`` at ``place``."""
    return [t for t in listed(factory) if t["state"] == "live" and t["agent"] == agent
            and (place is None or t["place"] == place)]


# -- what the door serves -------------------------------------------------------------------------------------

def _projects(factory: Any, scope: dict[str, Any]) -> list[Any]:
    wanted = scope.get("projects") or []
    return [p for p in factory.projects() if p.pid != FACTORY_PID and ("*" in wanted or p.pid in wanted)]


def _for(row: dict[str, Any], scope: dict[str, Any]) -> bool:
    return row["to"] == scope.get("agent") and row.get("machine") in (None, scope.get("place"))


def pending(factory: Any, token_row: dict[str, Any]) -> list[dict[str, Any]]:
    """The open asks the token's agent at its place hears, oldest first, each marked delivered by the inbox."""
    scope = token_row.get("scope") or {}
    found = []
    for p in _projects(factory, scope):
        for r in asks.listed(p):
            if r["state"] in ("open", "delivered") and _for(r, scope):
                found.append((p, r))
    found.sort(key=lambda pr: str(pr[1]["at"]))
    out = []
    for p, r in found[:MAX_PENDING]:
        if not any(d.get("how") == "inbox" for d in r.get("delivered") or []):
            asks.mark_delivered(p, r["id"], "inbox")
        out.append({"ask": r["id"], "project": p.pid, "title": r["title"], "text": r["text"], "why": r.get("why"),
                    "expects": r.get("expects"), "asked_by": r["by"], "at": r["at"], "expires": r.get("expires")})
    scoped_tokens.used(factory, token_row["id"], polls=1, delivered=len(out))
    if out:
        factory_project(factory).log(POLLED, {"token": token_row["id"], "delivered": len(out),
                                              "asks": [a["ask"] for a in out][:MAX_PENDING]})
    return out


def answer(factory: Any, token_row: dict[str, Any], *, project: str, ask: str, text: str) -> dict[str, Any]:
    """File the agent's answer to one of its asks, vouched for by the person who issued its token."""
    scope = token_row.get("scope") or {}
    pid = str(project or "").strip()
    if pid not in {p.pid for p in _projects(factory, scope)}:
        raise _refused(f"{pid or 'that project'} is outside this inbox token's projects", 403)
    p = factory.project(pid)
    try:
        row = asks.get(p, ask)
    except asks.AskRefused as exc:
        raise _refused(str(exc), 404) from None
    if not _for(row, scope):
        raise _refused(f"{row['id']} is asked of {row['to']}" + (f" on {row['machine']}" if row.get("machine") else "")
                       + f", not of {scope.get('agent')} on {scope.get('place')}", 403)
    if row["state"] in ("answered", "expired", "withdrawn"):
        raise _refused(f"{row['id']} is {row['state']}: it takes no answer now", 409)
    got = asks.answer(p, row["id"], text, person=str(token_row.get("person")), persona=str(token_row.get("persona")),
                      via="inbox")
    scoped_tokens.used(factory, token_row["id"], answered=1)
    return {"ask": row["id"], "project": pid, "state": got["ask"]["state"],
            "said": f"Thank you: {row['id']} is answered; it is in the project's agent channel."}


def _body(raw: bytes) -> dict[str, Any]:
    if not raw.strip():
        return {}
    try:
        got = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise ValueError("send a JSON object") from None
    if not isinstance(got, dict):
        raise ValueError("send a JSON object")
    return got


def door_pending(factory: Any, row: dict[str, Any], raw: bytes, ctype: str) -> tuple[int, dict[str, Any]]:
    """``POST /i/v1/asks``: the asks waiting for this token's agent."""
    _body(raw)
    scope = row.get("scope") or {}
    got = pending(factory, row)
    return 200, {"agent": scope.get("agent"), "place": scope.get("place"), "asks": got, "every": EVERY_S,
                 "how": "POST {project, ask, answer} as JSON to /i/v1/asks/answer with the same token."}


def door_answer(factory: Any, row: dict[str, Any], raw: bytes, ctype: str) -> tuple[int, dict[str, Any]]:
    """``POST /i/v1/asks/answer`` ``{project, ask, answer}``."""
    body = _body(raw)
    return 200, answer(factory, row, project=str(body.get("project") or ""), ask=str(body.get("ask") or ""),
                       text=str(body.get("answer") or ""))


__all__ = ["KIND", "answer", "command", "door_answer", "door_pending", "issue", "listed", "live_for", "pending",
           "place_of", "revoke", "stored_id"]
