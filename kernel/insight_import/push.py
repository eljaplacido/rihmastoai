"""Insights that arrive (FR-INS4): pushed by a tool to the intake door with a scoped token, or offered by a coding
agent over MCP.

**The push token** is a kind of kernel/scoped_tokens.py (``insight_push``, prefix ``xi_``): scoped to one project
and one push feed, write-only, made and revoked by the machines list's editors (a developer or IT working alone, IT
in a team), shown once, kept only as its sha256, 1 to 365 days (90 by default), at most 2 live per feed, 30 uses a
minute. The door (kernel/intake_door.py) takes it in ``X-Rihmasto-Token`` only (this kind never reads
``Authorization``), at:

- ``POST /i/v1/insights``: JSON (a list, ``{"insights": [...]}`` or one object) or Markdown with front matter (one
  insight), at most 64 KB and 100 items: 202 with what became of each (new, updated, duplicates, refused by index);
- ``POST /i/v1/insights/status``: ``{"ids": [the source's own ids]}`` (or none: all), what became of each of this
  feed's items (unvetted, accepted as C-…, dismissed) with the card's state read live.

A push can never read anything but the status of its own feed's items, accept, decide or see another project. A
push of a stopped feed, or while the change module is off where it lands, is refused (403); a push to a holder that
keeps ``record.KEPT_MAX`` items not dismissed already is refused (429) until a person vets what is there.
``insights_pushed`` is logged only when a push adds or updates something, so a tool pushing often cannot flood the ledger; every push
counts on the token.

**An agent's offer** (``offer``) files one unvetted item through the project's ``agent`` feed, signed as the agent
for the MCP server's operator, at most ``OFFERS_PER_HOUR`` per agent.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

from kernel.insight_import import PLATFORM, FeedRefused, holder, record, signer

KIND = "insight_push"
OFFERS_PER_HOUR = 30
DOOR = "/i/v1/insights"


def _refused(why: str, status: int = 403) -> Exception:
    from kernel.scoped_tokens import TokenRefused

    return TokenRefused(why, status)


def scope(factory: Any, asked: dict[str, Any]) -> dict[str, Any]:
    """The scope kept on a token: a push feed that exists and is not stopped."""
    from kernel.insight_import import feeds

    pid, fid = str(asked.get("project") or PLATFORM), str(asked.get("feed") or "")
    try:
        feed = feeds.get(holder(factory, pid, create=pid != PLATFORM), fid)
    except (KeyError, AttributeError) as exc:
        raise _refused(f"there is no feed {fid} there", 404) from exc
    if feed.get("kind") != "push":
        raise _refused(f"{fid} is a {feed.get('kind')} feed: a token is made for a push feed", 400)
    if feed.get("state") != "active":
        raise _refused(f"{fid} is stopped: add it again first", 409)
    return {"project": pid, "feed": fid}


def tokens(factory: Any, pid: str, fid: str) -> list[dict[str, Any]]:
    """The feed's tokens, newest first, with their state (never a hash or a token)."""
    from kernel import scoped_tokens

    return [t for t in scoped_tokens.listed(factory, KIND)
            if (t.get("scope") or {}) == {"project": pid or PLATFORM, "feed": fid}]


def _how(base: str, token: str) -> list[str]:
    url = (base or "http://127.0.0.1:8765").rstrip("/")
    return [f'curl -X POST {url}{DOOR} -H "X-Rihmasto-Token: {token}" -H "Content-Type: application/json" '
            "--data-binary @insights.json",
            f'curl -X POST {url}{DOOR}/status -H "X-Rihmasto-Token: {token}" -H "Content-Type: application/json" '
            "--data '{}'"]


def make_token(factory: Any, pid: str | None, fid: str, *, person: str, persona: str, days: int | None = None,
               base: str = "", public: bool = False) -> dict[str, Any]:
    """A new push token for feed ``fid``, shown once with the lines a tool sends."""
    from kernel import scoped_tokens

    signer(person, persona)
    try:
        made = scoped_tokens.issue(factory, KIND, {"project": pid or PLATFORM, "feed": fid}, person=person.strip(),
                                   persona=persona, days=days)
    except scoped_tokens.TokenRefused as exc:
        if exc.status in (403, 409):
            raise FeedRefused(str(exc)) from exc
        raise
    return {"id": made["id"], "token": made["token"], "expires": made["expires"], "feed": fid,
            "project": pid or PLATFORM, "url": (base or "").rstrip("/") + DOOR, "how": _how(base, made["token"]),
            "local_only": not public, "shown_once": True}


def revoke_token(factory: Any, pid: str | None, fid: str, tid: str, *, person: str, persona: str) -> dict[str, Any]:
    from kernel import scoped_tokens

    signer(person, persona)
    if not any(t["id"] == tid for t in tokens(factory, pid or PLATFORM, fid)):
        raise KeyError(f"no push token {tid} on {fid}")
    try:
        return scoped_tokens.revoke(factory, KIND, tid, person=person.strip(), persona=persona,
                                    why=f"revoked on {fid}")
    except scoped_tokens.TokenRefused as exc:
        raise FeedRefused(str(exc)) from exc


# -- the door's calls ---------------------------------------------------------------------------------------------

def _landing(factory: Any, row: dict[str, Any]) -> tuple[str, Any, dict[str, Any]]:
    """(project id, its records, the feed) a token pushes into; TokenRefused 403 when it may not now."""
    from kernel import modules
    from kernel.insight_import import feeds

    pid, fid = row["scope"]["project"], row["scope"]["feed"]
    try:
        modules.require_route(factory, "post_insights_push", None if pid == PLATFORM else pid)
        project = holder(factory, pid)
        feed = feeds.get(project, fid)
    except (KeyError, modules.ModuleOff) as exc:
        raise _refused(f"insights are not taken there now: {exc}"[:300]) from exc
    if feed.get("state") != "active":
        raise _refused(f"{fid} was stopped: this token pushes nothing now")
    return pid, project, feed


def _objects(raw: bytes, ctype: str) -> list[Any]:
    text = raw.decode("utf-8", "replace")
    if ctype == "text/markdown":
        return [text]
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("the body is not JSON") from exc
    if isinstance(doc, dict) and isinstance(doc.get("insights"), list):
        doc = doc["insights"]
    rows = doc if isinstance(doc, list) else [doc]
    if len(rows) > record.PUSH_ITEMS:
        raise ValueError(f"at most {record.PUSH_ITEMS} insights in one push")
    return rows


def _cleaned(rows: list[Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    from kernel.insight_import import parse

    good, refused = [], []
    for n, o in enumerate(rows):
        try:
            got = parse.markdown("pushed.md", o) if isinstance(o, str) else parse.from_object(o, path=None, line=None)
            good.append(got)
        except (record.InsightInvalid, AttributeError, TypeError) as exc:
            refused.append({"index": n, "why": str(exc) if isinstance(exc, record.InsightInvalid)
                            else "an insight is an object"})
    return good, refused


def pushed(factory: Any, row: dict[str, Any], raw: bytes, ctype: str) -> tuple[int, dict[str, Any]]:
    """``POST /i/v1/insights``: see the module's docstring."""
    from kernel import scoped_tokens
    from kernel.insight_import import inbox

    pid, project, feed = _landing(factory, row)
    if inbox.room(project) <= 0:
        raise _refused(inbox.full_line(pid), 429)
    good, refused = _cleaned(_objects(raw, ctype))
    counts = inbox.ingest(factory, pid, feed, good, via="push", extra={"token": row["id"]})
    scoped_tokens.used(factory, row["id"], pushed=len(good), new=counts["new"], refused=len(refused))
    if counts["new"] or counts["updated"]:
        project.log("insights_pushed", {"feed": feed["id"], "token": row["id"], "new": counts["new"],
                                        "updated": counts["updated"], "duplicates": counts["duplicates"],
                                        "refused": len(refused), "operator": row.get("person")})
    return 202, {"accepted": len(good), "new": counts["new"], "updated": counts["updated"],
                 "duplicates": counts["duplicates"], "dismissed_again": counts["dismissed_again"],
                 "unchanged": counts["unchanged"], "not_kept_full": counts["full"], "items": counts["items"],
                 "refused": refused}


def _card_state(project: Any, card: str | None) -> str | None:
    from kernel.canon import Canon

    if not card:
        return None
    try:
        return str(Canon(project).get_card(card).get("state"))
    except (KeyError, OSError, ValueError):
        return None


def status_of(factory: Any, row: dict[str, Any], raw: bytes, ctype: str) -> tuple[int, dict[str, Any]]:
    """``POST /i/v1/insights/status``: what became of this feed's items (only this feed's)."""
    from kernel.insight_import import inbox

    pid, project, feed = _landing(factory, row)
    try:
        asked = json.loads(raw.decode("utf-8", "replace") or "{}") if raw.strip() else {}
    except json.JSONDecodeError as exc:
        raise ValueError("the body is JSON: {\"ids\": [...]}") from exc
    ids = asked.get("ids") if isinstance(asked, dict) else None
    want = {str(i) for i in ids} if isinstance(ids, list) else None
    out = []
    for item in inbox.items(project, feed=feed["id"])[:500]:
        sid = (item.get("source") or {}).get("id")
        if want is not None and sid not in want:
            continue
        card = (item.get("accepted") or {}).get("card")
        out.append({"source_id": sid, "item": item["id"], "state": item["state"], "card": card,
                    "card_state": _card_state(project, card)})
    return 200, {"feed": feed["id"], "items": out}


# -- an agent's offer over MCP ------------------------------------------------------------------------------------

def _offers(factory: Any, project: Any, agent: str) -> int:
    from kernel.insight_import import inbox

    since = (factory.clock.now() - dt.timedelta(hours=1)).isoformat().replace("+00:00", "Z")
    return sum(1 for i in inbox.items(project) if (i.get("source") or {}).get("agent") == agent
               and str(i.get("at") or "") >= since)


def offer(factory: Any, pid: str, fields: dict[str, Any], *, agent: str, operator: str) -> dict[str, Any]:
    """One insight a coding agent offers: unvetted, through the project's agent feed, signed as the agent for the
    MCP server's operator. It is not a decision and never becomes a requirement without a person."""
    from kernel import modules
    from kernel.insight_import import feeds, inbox, parse

    signer(operator, "developer")
    if not pid or pid == PLATFORM:
        raise ValueError("an insight is offered to a project")
    modules.require_route(factory, "post_insights_paste", pid)
    project = holder(factory, pid)
    if _offers(factory, project, agent) >= OFFERS_PER_HOUR:
        raise FeedRefused(f"{agent} offered {OFFERS_PER_HOUR} insights in the last hour: wait, or ask the person "
                          "to vet what is there first")
    if inbox.room(project) <= 0:
        raise FeedRefused(inbox.full_line(pid))
    raw = {k: fields.get(k) for k in ("title", "text", "kind", "area", "url") if fields.get(k)}
    got = parse.from_object({**raw, "source": agent}, path=None, line=None)
    feed = feeds.implicit(factory, pid, "agent", "Offered by coding agents")
    counts = inbox.ingest(factory, pid, feed, [got], via="agent", extra={"agent": agent, "operator": operator})
    item = (counts["items"] or [None])[0]
    project.log("insight_offered", {"feed": feed["id"], "item": item, "agent": agent, "operator": operator,
                                    "person": operator})
    return {"project": pid, "feed": feed["id"], "item": item, "counts": counts, "state": "unvetted",
            "said": "Offered: a person accepts or dismisses it in the cockpit (Insights)."}


__all__ = ["DOOR", "KIND", "OFFERS_PER_HOUR", "make_token", "offer", "pushed", "revoke_token", "scope", "status_of",
           "tokens"]
