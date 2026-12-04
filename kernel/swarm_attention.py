"""The swarm's attention queue (FR-SWV1-AC-5): standing rules that quiet what a person decided not to be told about,
snoozes, and acting on many Needs you items at once, without ever hiding an agent.

A **rule** is ``{id, scope, kind, match, action, threshold?, until, by, persona, at}``:

- ``scope`` platform (every project, kept in the home's ``swarm_attention.json``) or project (the project's own
  ``swarm_attention.json``); every answer says which scope applies;
- ``kind`` one of the Needs you rules: context_high, waiting_on_you, not_hearing, not_picked_up, failing;
- ``match`` any, ``tool:<tool>`` or ``lane:<lane key>``;
- ``action`` quiet, or threshold for context_high (quiet below N per cent);
- ``until`` at most 90 days ahead.

``set_rule``, ``remove_rule`` and ``snooze`` (at most 72 hours) are a named person's, signed with a persona: a
non-person or an unknown persona is refused and nothing changes. Each is ledgered (``swarm_rule_set``,
``swarm_rule_removed``, ``swarm_snoozed``: ids and kinds, never text), and an archived project takes none.

``apply(project, v)`` (a step of kernel/swarm_plus.py) moves the matching Needs you items into ``v["quieted"]`` with the
rule or snooze that quieted them and recounts the summary; the lanes stay as they are, so an agent that cannot be
heard is never hidden. ``batch`` acts on many items: withdraw each nudge (each its own record, signed once), snooze
them, or gather their fixes for one Apply confirmation (Rihma's fixes, ``/api/fixes/apply``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.people import PERSONAS, is_person
from kernel.store import read_json, updating_json
from kernel.swarm_tracker import moment

FILE = "swarm_attention.json"
KINDS = {"context_high": "context warnings", "waiting_on_you": "waiting on you", "not_hearing": "nudges not heard",
         "not_picked_up": "hand-offs not picked up", "failing": "failing runs"}
SCOPES = ("project", "platform")
MAX_DAYS = 90
MAX_SNOOZE_H = 72
ACTIONS = ("withdraw", "snooze", "fix")


class AttentionRefused(ValueError):
    """A rule, a snooze or a batch refused; nothing was changed."""


def _blank() -> dict[str, Any]:
    return {"rules": [], "snoozed": [], "seq": 0}


def _where(factory: Any, project: Any, scope: str) -> Any:
    return factory.home / FILE if scope == "platform" else project.path(FILE)


def _read(path: Any) -> dict[str, Any]:
    got = read_json(path, None)
    return got if isinstance(got, dict) else _blank()


def _live(rows: list[dict[str, Any]], now: str) -> list[dict[str, Any]]:
    return [r for r in rows if str(r.get("until") or "") > now]


def rules(factory: Any, project: Any | None, now: str | None = None) -> dict[str, Any]:
    """The standing rules in force: platform-wide and this project's, with which scope applies."""
    now = now or factory.clock.stamp()
    plat = _live(_read(factory.home / FILE)["rules"], now)
    own = _live(_read(project.path(FILE))["rules"], now) if project is not None else []
    snoozed = _live(_read(project.path(FILE))["snoozed"], now) if project is not None else []
    said = (f"{len(plat)} platform-wide rule{'s' if len(plat) != 1 else ''} (every project)"
            + (f" and {len(own)} for this project" if project is not None else "") + " are on.")
    return {"platform": plat, "project": own, "snoozed": snoozed, "kinds": KINDS, "said": said}


def _signed(person: str, persona: str, project: Any | None) -> None:
    if not is_person(person) or persona not in PERSONAS:
        raise AttentionRefused(f"{person!r} is not a person with a persona: a swarm rule is a named person's, signed")
    if project is not None and project.meta.get("archived"):
        raise AttentionRefused(f"{project.pid} is archived: it takes no rule until a person restores it")


def _until(now: str, days: Any) -> str:
    try:
        n = int(days if days not in (None, "") else 30)
    except (TypeError, ValueError):
        raise AttentionRefused("say for how many days the rule holds (1 to 90)") from None
    if not 1 <= n <= MAX_DAYS:
        raise AttentionRefused(f"a rule holds 1 to {MAX_DAYS} days")
    t = moment(now) or dt.datetime.now(dt.UTC)
    return (t + dt.timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _match(value: Any) -> str:
    m = str(value or "any").strip()
    if m == "any" or (m.startswith(("tool:", "lane:")) and 5 < len(m) <= 80):
        return m
    raise AttentionRefused("match is any, tool:<tool> or lane:<lane key>")


def _log(factory: Any, project: Any | None, scope: str, kind: str, payload: dict[str, Any]) -> None:
    from kernel.learn import factory_project

    (factory_project(factory) if scope == "platform" or project is None else project).log(kind, payload)


def set_rule(factory: Any, project: Any | None, *, kind: str, person: str, persona: str, match: Any = "any",
             scope: str = "project", days: Any = 30, threshold: Any = None) -> dict[str, Any]:
    """Keep a standing rule, signed and ledgered."""
    _signed(person, persona, project)
    if kind not in KINDS:
        raise AttentionRefused(f"the kind is one of {', '.join(KINDS)}")
    if scope not in SCOPES or (scope == "project" and project is None):
        raise AttentionRefused("the scope is this project or platform (every project)")
    action, limit = "quiet", None
    if threshold not in (None, ""):
        if kind != "context_high":
            raise AttentionRefused("only a context warning takes a threshold")
        limit = int(threshold)
        if not 50 <= limit <= 99:
            raise AttentionRefused("a context threshold is 50 to 99 per cent")
        action = "threshold"
    now = factory.clock.stamp()
    with updating_json(_where(factory, project, scope), _blank()) as doc:
        doc["seq"] = int(doc.get("seq") or 0) + 1
        rid = f"SR-{'P' if scope == 'platform' else ''}{doc['seq']}"
        rule = {"id": rid, "scope": scope, "kind": kind, "match": _match(match), "action": action,
                "threshold": limit, "until": _until(now, days), "by": person.strip(), "persona": persona, "at": now}
        doc.setdefault("rules", []).append(rule)
    _log(factory, project, scope, "swarm_rule_set", {"rule": rid, "scope": scope, "kind": kind, "match": rule["match"],
                                                     "until": rule["until"], "person": person.strip(),
                                                     "persona": persona})
    return rule | {"said": f"{rid}: {KINDS[kind]} quieted {where_said(scope)} until {rule['until'][:10]}."}


def where_said(scope: str) -> str:
    return "on every project (platform-wide)" if scope == "platform" else "on this project only"


def remove_rule(factory: Any, project: Any | None, rule: str, *, person: str, persona: str) -> dict[str, Any]:
    """Take a standing rule away, signed and ledgered."""
    _signed(person, persona, project)
    scope = "platform" if str(rule).startswith("SR-P") else "project"
    if scope == "project" and project is None:
        raise AttentionRefused("name the project the rule is on")
    with updating_json(_where(factory, project, scope), _blank()) as doc:
        hit = next((r for r in doc.get("rules") or [] if r.get("id") == rule), None)
        if hit is None:
            raise AttentionRefused(f"no swarm rule {rule} {where_said(scope)}")
        doc["rules"] = [r for r in doc["rules"] if r.get("id") != rule]
    _log(factory, project, scope, "swarm_rule_removed", {"rule": rule, "scope": scope, "person": person.strip(),
                                                         "persona": persona})
    return hit | {"removed": True, "said": f"{rule} removed: {KINDS.get(hit['kind'], hit['kind'])} show again."}


def snooze(project: Any, items: list[str], *, person: str, persona: str, hours: Any = 24) -> dict[str, Any]:
    """Snooze Needs you items for at most 72 hours, signed and ledgered."""
    _signed(person, persona, project)
    names = [str(i)[:80] for i in items if str(i).strip()][:50]
    if not names:
        raise AttentionRefused("name the items to snooze")
    try:
        h = int(hours)
    except (TypeError, ValueError):
        raise AttentionRefused("say for how many hours (1 to 72)") from None
    if not 1 <= h <= MAX_SNOOZE_H:
        raise AttentionRefused(f"a snooze lasts 1 to {MAX_SNOOZE_H} hours")
    now = project.factory.clock.stamp()
    until = ((moment(now) or dt.datetime.now(dt.UTC)) + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with updating_json(project.path(FILE), _blank()) as doc:
        doc.setdefault("snoozed", []).extend({"item": n, "until": until, "by": person.strip(), "persona": persona,
                                               "at": now} for n in names)
    project.log("swarm_snoozed", {"items": names, "until": until, "person": person.strip(), "persona": persona})
    said = f"{len(names)} item(s) snoozed until {until[:16].replace('T', ' ')}."
    return {"snoozed": names, "until": until, "said": said}


def _matches(rule: dict[str, Any], s: dict[str, Any], lanes: dict[str, dict[str, Any]]) -> bool:
    if rule["kind"] != s.get("rule"):
        return False
    lane = str(s.get("lane") or "")
    m = rule.get("match") or "any"
    if m.startswith("lane:") and m[5:] != lane:
        return False
    if m.startswith("tool:") and m[5:] != lane.split(":")[0]:
        return False
    if rule.get("action") == "threshold":
        pct = ((lanes.get(lane) or {}).get("context") or {}).get("pct") or 0
        return pct < int(rule.get("threshold") or 0)
    return True


def _quiet_by(s: dict[str, Any], every: list[dict[str, Any]], snoozed: list[dict[str, Any]],
              lanes: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    hit = next((r for r in every if _matches(r, s, lanes)), None)
    if hit is not None:
        return {"rule": hit["id"], "scope": hit["scope"], "said": f"quieted by {hit['id']} {where_said(hit['scope'])}"}
    nap = next((z for z in snoozed if z["item"] in (s.get("item"), s.get("lane"))), None)
    if nap is not None:
        return {"snooze": nap["until"], "said": f"snoozed until {nap['until'][:16].replace('T', ' ')}"}
    return None


def apply(project: Any, v: dict[str, Any], ctx: dict[str, Any]) -> None:
    """Quiet the Needs you items a rule or a snooze covers; the lanes are left as they are."""
    got = rules(project.factory, project, v["now"])
    every = got["project"] + got["platform"]
    lanes = {r["key"]: r for r in v["lanes"]}
    keep: list[dict[str, Any]] = []
    quiet: list[dict[str, Any]] = []
    for s in v["stuck"]:
        by = _quiet_by(s, every, got["snoozed"], lanes)
        if by:
            quiet.append(s | {"quieted": by})
        else:
            keep.append(s)
    v["stuck"], v["quieted"] = keep, quiet
    v["rules"] = got
    v["summary"]["stuck"] = len(keep)
    v["summary"]["waiting_on_you"] = sum(1 for s in keep if s["rule"] == "waiting_on_you")
    v["summary"]["quieted"] = len(quiet)


def _withdraw(project: Any, items: list[str], person: str, persona: str) -> dict[str, Any]:
    from kernel import nudge

    done, refused = [], []
    for nid in items:
        try:
            nudge.withdraw(project, nid, person=person, persona=persona)
            done.append(nid)
        except nudge.NudgeRefused as exc:
            refused.append({"item": nid, "why": str(exc)})
    return {"withdrawn": done, "refused": refused,
            "said": f"{len(done)} nudge(s) withdrawn" + (f", {len(refused)} refused" if refused else "") + "."}


def _short_tool(val: Any) -> str | None:
    low = str(val or "").strip().lower().split(":")[0]
    if low in ("claude", "claude-code"):
        return "claude"
    if low == "cursor":
        return "cursor"
    return None


def _selected_tools(project: Any, items: list[str]) -> tuple[set[str], set[str]]:
    from kernel import nudge, swarm

    tools: set[str] = set()
    fix_ids: set[str] = set()
    stuck = swarm.view(project, "30d").get("stuck") or []
    nudges = {str(n.get("id")): n for n in nudge.read(project).get("nudges") or []}
    for name in items:
        if name.startswith("swarm."):
            fix_ids.add(name)
        for s in stuck:
            if name not in (s.get("item"), s.get("lane")):
                continue
            fix = s.get("fix") or {}
            t = fix.get("tool") if fix.get("kind") == "connect" else _short_tool(s.get("lane"))
            if t:
                tools.add(str(t))
        if name in nudges and (t := _short_tool(nudges[name].get("to"))):
            tools.add(t)
        if t := _short_tool(name):
            tools.add(t)
    return tools, fix_ids


def _fixes(project: Any, items: list[str] | None = None) -> dict[str, Any]:
    from kernel import scorecard_swarm

    all_fixes = scorecard_swarm.provide(project.factory, project)
    if items:
        tools, fix_ids = _selected_tools(project, items)
        all_fixes = [f for f in all_fixes if f.id in fix_ids or str(f.kind).removeprefix("connect_") in tools]
    ids = [f.id for f in all_fixes]
    return {"fixes": ids, "projects": [project.pid],
            "said": (f"{len(ids)} fix(es) to apply in one confirmation." if ids else "No fix waits here.")}


def batch(project: Any, action: str, items: list[str], *, person: str, persona: str, hours: Any = 24
          ) -> dict[str, Any]:
    """Act on many Needs you items: withdraw their nudges, snooze them, or gather their fixes (no write)."""
    _signed(person, persona, project)
    if action not in ACTIONS:
        raise AttentionRefused(f"the action is one of {', '.join(ACTIONS)}")
    names = [str(i)[:80] for i in items or [] if str(i).strip()][:50]
    if action == "withdraw":
        nids = [n for n in names if n.startswith("N-")]
        if not nids:
            raise AttentionRefused("name the nudges to withdraw (N-0001 ...)")
        return _withdraw(project, nids, person, persona)
    if action == "snooze":
        return snooze(project, names, person=person, persona=persona, hours=hours)
    return _fixes(project, names)


__all__ = ["ACTIONS", "AttentionRefused", "KINDS", "apply", "batch", "remove_rule", "rules", "set_rule", "snooze",
           "where_said"]
