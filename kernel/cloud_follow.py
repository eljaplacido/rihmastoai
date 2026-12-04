"""Following the cloud and remote agents of a project (FR-CLD1, FR-CLD2): what is new or changed is recorded, posted
in the agent channel, and answers the asks that waited on it.

``follow`` is Read now (a person) or the automation action ``cloud_follow`` (kernel/cloud_hook.py):

1. the project's mirror is refreshed from an origin elsewhere, read-only and throttled (kernel/adopt_origin.py, 30 s
   at most), when it has one; nothing else is fetched;
2. the view is read for the last 7 days, fresh (kernel/cloud_agents.py);
3. each output is compared with the snapshot kept in the project's ``cloud_agents.json`` (``seen``): a new one is
   recorded ``cloud_output_seen``, a changed state, CI or review ``cloud_output_changed`` (at most ``MAX_RECORDS``
   per follow; the rest are counted and picked up next time). The snapshot keeps each output's masked title, url and
   the login that opened it, so the Review, the Swarm and the channel read it without calling gh; the ledger never
   holds a title, a body, a comment, an email, a person's GitHub login or an address (its pull request's address is
   rebuilt from the project's repository and the number, never kept in the append-only ledger);
4. one channel post per output that is new or whose turn changed (``@`` in a title can never mention anyone);
5. an ask a person put to the agent on its pull request (kernel/cloud_reply.py) is answered when the agent pushed or
   commented after it was delivered, in the asker's name;
6. ``cloud_followed`` only when something was seen or changed, or what could be read changed: an idle schedule
   records nothing.

An archived project's view still reads; following it is refused. Who acted (kernel/devtrace.py): a Read now's records
name the agent; an automation's name the automation, with the person as its operator and the agent's harness.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import agent_channel as ch
from kernel import cloud_agents, cloud_rules
from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person
from kernel.redteam.masking import mask
from kernel.store import ProjectArchived, updating_json

WINDOW = "7d"
MAX_RECORDS = 50
PRUNE_DAYS = 30
REFRESH_S = 30
CLOUD_KINDS = ("cloud_output_seen", "cloud_output_changed", "cloud_reply_posted", "cloud_followed")
SNAPSHOT_KEYS = ("state", "turn", "ci", "review", "last_commit_at", "updated_at", "kind", "agent", "label", "harness",
                 "where", "confidence", "number", "branch", "url", "operator", "operator_login", "matched_by", "sha12",
                 "last_comment", "asked_at")
LEDGER_KEYS = ("state", "ci", "review", "turn", "asked_at")       # a change in these is recorded, never refreshed
VERB = {"pr": "opened", "branch": "pushed", "commit": "committed", "run": "ran"}
TURN_WORDS = {"person": "your turn", "agent": "the agent's turn", "nobody": "nothing waits"}


def _signed(person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: following the cloud agents is signed by a named person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"{persona!r} is not a persona")


def _refresh(project: Any) -> None:
    from kernel import adopt_origin

    if adopt_origin.remote(project) is not None:
        try:
            adopt_origin.refresh(project, timeout=REFRESH_S)
        except (OSError, RuntimeError, ValueError):     # the origin not answering is said by the view's freshness
            return


def _short(o: dict[str, Any]) -> str:
    if o.get("kind") == "pr":
        return f"PR #{o.get('number')}"
    if o.get("kind") == "run":
        return f"the run {o.get('id')}"
    return f"{o.get('kind')} {o.get('branch') or o.get('sha12') or ''}".strip()


def _rule(o: dict[str, Any]) -> str:
    """The rule that matched, without a declared value (a link or a login can name a person or a place)."""
    words = str(o.get("matched_by") or "")
    if not words.startswith("declared"):
        return words
    head, _, rest = words.partition(": ")
    key = next((w for w in cloud_rules.KEY_WORD.values() if rest.startswith(w + " ")), "")
    return f"{head}: {key}" if key else head


def payload(o: dict[str, Any], *, via: str, person: str, persona: str) -> dict[str, Any]:
    """What the ledger keeps of an output: ids (its number, its commit), the agent and the rule, its state; never a
    title, a body, a comment, an email, a person's GitHub login or an address (the snapshot keeps its url)."""
    out = {"output": o["id"], "kind": o.get("kind"), "agent": o.get("agent"), "label": o.get("label"),
           "harness": o.get("harness"), "agent_kind": o.get("agent_kind"), "where": o.get("where"),
           "confidence": o.get("confidence"), "matched_by": _rule(o), "branch": o.get("branch"),
           "commit": (o.get("commits") or [o.get("sha12")])[-1] if o.get("commits") or o.get("sha12") else None,
           "state": o.get("state"), "ci": o.get("ci"), "review": o.get("review"), "via": via,
           "person": person,
           "persona": persona}
    if o.get("number"):
        out["number"] = o["number"]
    if o.get("operator"):
        out["operator"] = o["operator"]
    return out


def _kept(o: dict[str, Any], seq: int | None, first: str, was: dict[str, Any] | None) -> dict[str, Any]:
    title = mask(str(o.get("title") or ""))[:200]
    keep = {k: o.get(k) for k in SNAPSHOT_KEYS} | {"title": title, "first_seen": first,
                                                   "updated_at": o.get("updated_at") or o.get("at")}
    return keep | {"seq": seq if seq is not None else (was or {}).get("seq")}


def _changes(view: dict[str, Any], seen: dict[str, dict[str, Any]]) -> tuple[list[dict], list[dict]]:
    new, changed = [], []
    for o in view["outputs"]:
        was = seen.get(o["id"])
        if was is None:
            new.append(o)
        elif any(was.get(k) != o.get(k) for k in ("state", "ci", "review")) or was.get("turn") != o.get("turn"):
            changed.append(o)
    return new, changed


def _post_text(o: dict[str, Any], is_new: bool) -> str:
    title = str(mask(str(o.get("title") or ""))).replace("@", "(at)")[:160]
    where = f" ({o['where']})" if o.get("where") == "cloud" else ""
    what = f"{VERB.get(str(o.get('kind')), 'made')} {_short(o)}" if is_new else f"{_short(o)} changed"
    branch = f" on {o['branch']}" if o.get("branch") and o.get("kind") in ("pr", "branch") else ""
    state = cloud_agents.STATE_WORDS.get(str(o.get("state")), str(o.get("state")))
    return (f"{o.get('label')}{where} {what}{branch}: {title}. It {state}; "
            f"{TURN_WORDS.get(str(o.get('turn')), 'nothing waits')}.").replace("@", "(at)")


def _post(project: Any, o: dict[str, Any], is_new: bool, author: dict[str, Any]) -> str:
    head = (o.get("commits") or [o.get("sha12")])[-1] if o.get("commits") or o.get("sha12") else None
    msg = ch.post(project, author=author, kind="progress", text=_post_text(o, is_new),
                  refs={"commits": [head]} if head else None,
                  trace={"cloud_output": o["id"], "agent": o.get("agent"), "matched_by": _rule(o),
                         "url": o.get("url")})
    return msg["id"]


def _after(stamp: Any, than: str) -> bool:
    return bool(stamp) and str(stamp) > than


def _came_back(o: dict[str, Any], since: str) -> str | None:
    """What the agent did after an ask was delivered: pushed, or commented; None when nothing yet."""
    comment = o.get("last_comment") or {}
    if _after(o.get("last_commit_at"), since):
        head = (o.get("commits") or [o.get("sha12") or ""])[-1]
        return f"{o.get('label')} pushed {head} to {o.get('branch')} after your reply"
    if comment.get("is_bot") and _after(comment.get("at"), since):
        return f"{o.get('label')} commented on {_short(o)} after your reply"
    return None


def _answer_asks(project: Any, view: dict[str, Any]) -> list[str]:
    """Answer each ask on an output once the agent pushed or commented after it was delivered."""
    from kernel import asks

    by_id = {o["id"]: o for o in view["outputs"]}
    answered = []
    for a in asks.listed(project):
        o = by_id.get((a.get("source") or {}).get("cloud_output") or "")
        if o is None or a["state"] not in ("open", "delivered"):
            continue
        since = max([str(d.get("at") or "") for d in a.get("delivered") or []] + [str(a.get("at") or "")])
        text = _came_back(o, since)
        if text:
            asks.answer(project, a["id"], text, person=a["by"], persona=a["persona"], via="cloud")
            answered.append(a["id"])
    return answered


def _prune(seen: dict[str, dict[str, Any]], now: dt.datetime) -> dict[str, dict[str, Any]]:
    cut = (now - dt.timedelta(days=PRUNE_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {k: v for k, v in seen.items() if v.get("state") not in ("merged", "closed") or
            str(v.get("updated_at") or "") >= cut}


def _record(project: Any, view: dict[str, Any], seen: dict[str, Any], who: tuple[str, str, str]
            ) -> tuple[dict[str, int], list[str], list[dict[str, Any]], int]:
    """Record what is new and what changed (at most MAX_RECORDS): (seqs by output, new ids, changed rows, more)."""
    via, person, persona = who
    new, changed = _changes(view, seen)
    seqs: dict[str, int] = {}
    moves = []
    for o in (new + changed)[:MAX_RECORDS]:
        was = seen.get(o["id"])
        pl = payload(o, via=via, person=person, persona=persona)
        if was is None:
            rec = project.log("cloud_output_seen", pl)
        else:
            rec = project.log("cloud_output_changed", pl | {"from": was.get("state"), "to": o.get("state")})
            moves.append({"id": o["id"], "from": was.get("state"), "to": o.get("state"), "turned": was.get("turn")
                          != o.get("turn")})
        seqs[o["id"]] = rec["seq"]
    more = max(0, len(new) + len(changed) - MAX_RECORDS)
    return seqs, [o["id"] for o in new if o["id"] in seqs], moves, more


def _author(via: str, person: str) -> dict[str, Any]:
    if via.startswith("automation "):
        return {"kind": "automation", "name": via.split(" ", 1)[1], "operator": person}
    return ch.SYSTEM


def _refreshed(o: dict[str, Any], was: dict[str, Any]) -> dict[str, Any]:
    """An output kept but not recorded this time: its title, commits, comment and times are refreshed; its state,
    CI, review and turn stay as last recorded, so a change left for next time (past MAX_RECORDS) is still found."""
    held = {k: was.get(k) for k in LEDGER_KEYS}
    return _kept(o, None, was.get("first_seen") or "", was) | held


def _keep_snapshot(project: Any, view: dict[str, Any], seqs: dict[str, int], via: str, person: str) -> dict:
    """Write the snapshot of what was followed; the last follow before this one. Every output already kept is
    refreshed (a title, a newer commit or comment), not only the ones recorded now."""
    by_id = {o["id"]: o for o in view["outputs"]}
    stamp = project.factory.clock.stamp()
    with updating_json(project.path(cloud_rules.FILE), {"identities": []}) as doc:
        seen = dict(doc.get("seen") or {})
        for oid, seq in seqs.items():
            was = seen.get(oid)
            seen[oid] = _kept(by_id[oid], seq, (was or {}).get("first_seen") or stamp, was)
        for oid in set(by_id) & set(seen) - set(seqs):
            seen[oid] = _refreshed(by_id[oid], seen[oid])
        doc["seen"] = _prune(seen, project.factory.clock.now())
        last = dict(doc.get("last_follow") or {})
        doc["last_follow"] = {"at": stamp, "measured": view["measured"], "via": via, "person": person,
                              "why": [c["said"] for c in view["cannot_see"]][:4]}
    return last


def _said(new_ids: list[str], moves: list[dict[str, Any]], more: int, answered: list[str], view: dict) -> str:
    return (f"{len(new_ids)} new, {len(moves)} changed" + (f", {more} more next time" if more else "")
            + (f"; {len(answered)} ask(s) answered" if answered else "") + ". " + view["said"])


def follow(project: Any, *, person: str, persona: str, via: str = "person") -> dict[str, Any]:
    """Read the cloud agents' outputs now, and record, post and answer what is new or changed (see the module)."""
    _signed(person, persona)
    if project.meta.get("archived"):
        raise ProjectArchived(f"{project.pid} is archived: its cloud agents are read, not followed, until a person "
                              "restores it")
    _refresh(project)
    view = cloud_agents.view(project, WINDOW, fresh=True)
    seqs, new_ids, moves, more = _record(project, view, cloud_agents.snapshot(project)["seen"], (via, person, persona))
    by_id = {o["id"]: o for o in view["outputs"]}
    author = _author(via, person)
    posted = [_post(project, by_id[i], True, author) for i in new_ids]
    posted += [_post(project, by_id[m["id"]], False, author) for m in moves if m["turned"]]
    last = _keep_snapshot(project, view, seqs, via, person)
    answered = _answer_asks(project, view)
    if seqs or last.get("measured") != view["measured"]:
        project.log("cloud_followed", {"seen": len(new_ids), "changed": len(moves), "more": more,
                                       "measured": view["measured"], "via": via, "person": person, "persona": persona})
    cloud_agents.clear_cache()
    return {"seen": new_ids, "changed": moves, "posted": posted, "answered": answered, "more": more,
            "measured": view["measured"], "said": _said(new_ids, moves, more, answered, view)}


# -- who acted and what each record says (kernel/devtrace.py) ---------------------------------------------------------

def actor(kind: str, pl: dict[str, Any], person: str | None = None, automation: str | None = None) -> dict[str, Any]:
    """Who acted in a cloud record: the agent for an output a person's Read now recorded; the automation (with the
    person as operator, and the agent's harness) for one the schedule recorded; the person for a reply or a follow."""
    if automation:
        from kernel.devtrace import _automation_actor

        out = _automation_actor(automation, pl, person)
        if kind in ("cloud_output_seen", "cloud_output_changed"):
            out |= {"harness": pl.get("harness"), "for_agent": pl.get("agent")}
        return out
    if kind in ("cloud_output_seen", "cloud_output_changed"):
        return {"kind": "agent", "name": pl.get("agent"), "harness": pl.get("harness"), "operator": pl.get("operator"),
                "where": pl.get("where")}
    if person:
        return {"kind": "person", "name": person, "persona": pl.get("persona")}
    return {"kind": "system", "name": "Rihmasto"}


def _what(pl: dict[str, Any]) -> str:
    return f"PR #{pl['number']}" if pl.get("number") else f"{pl.get('kind')} {pl.get('branch') or pl.get('commit')}"


LINES = {
    "cloud_output_seen": lambda pl: f"{pl.get('label') or pl.get('agent')}"
                                    f"{' (cloud)' if pl.get('where') == 'cloud' else ''} "
                                    f"{VERB.get(str(pl.get('kind')), 'made')} {_what(pl)}"
                                    f"{' on ' + str(pl['branch']) if pl.get('branch') else ''}: "
                                    f"{cloud_agents.STATE_WORDS.get(str(pl.get('state')), pl.get('state'))}",
    "cloud_output_changed": lambda pl: f"{_what(pl)}: "
                                       f"{cloud_agents.STATE_WORDS.get(str(pl.get('to')), pl.get('to'))}",
    "cloud_reply_posted": lambda pl: f"Replied to the agent on PR #{pl.get('number')} ({pl.get('ask')})",
    "cloud_followed": lambda pl: f"Read the cloud agents: {pl.get('seen', 0)} new, {pl.get('changed', 0)} changed",
    "cloud_identity_declared": lambda pl: f"Counted {pl.get('name')} as an agent "
                                          f"({'all projects' if pl.get('scope') == 'platform' else 'this project'})",
    "cloud_identity_removed": lambda pl: f"{pl.get('name')} no longer counts as an agent",
    "cloud_identity_ignored": lambda pl: f"{pl.get('name')} is {'not an agent' if pl.get('on') else 'an agent again'}"
                                         " on this project",
}


__all__ = ["CLOUD_KINDS", "LINES", "MAX_RECORDS", "actor", "follow", "payload"]
