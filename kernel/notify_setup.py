"""The first notification channel (FR-NOT1): what would tell a person but cannot, and IT setting a channel up.

Without a relay subscription an alert has nowhere to go: a suggested "tell me when a check fails" falls back to a
signal on the delivery square (kernel/automation_suggest.py ``_tell``), an outcome notice is dropped (``_told``) and
an adopted project's watch leaves its failures part waiting (kernel/adopt_watch.py). This module says so from the
records and lets IT fix it from the cockpit and Ask Rihma, not only from the command line:

- ``state`` (a read): the channels, each with its scope (every project, or this project only) and whether its
  variable is set on this machine (its name only, never its value), and what waits for a channel;
- ``add``: IT adds a channel through ``relay.subscribe`` (signed, ledgered ``relay_subscribed`` as before). A Teams or
  Slack address is its own secret, so only the NAME of the environment variable that holds it is taken; a webhook
  takes an https address or a variable, and the name of its signing secret's variable. Nothing secret is stored;
- ``test``: one test notice through the channel, delivered or failed, logged in the relay's delivery log and
  recorded (``relay_tested``) with no address in either;
- ``switch``: the automations that fell back to a square signal switched to notify the channel, each through the
  automations' own signed edit path;
- ``next_rule``: Start here's step for IT and operations when something waits and no channel exists.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any

from kernel import automations as au
from kernel import relay
from kernel.canon import DecisionRefused
from kernel.learn import factory_project

SINKS = ("teams", "slack", "webhook", "email")
SINK_WORDS = {"teams": "Microsoft Teams", "slack": "Slack", "webhook": "a webhook", "email": "email"}
DEFAULT_PERSONAS = ("it", "operations")
OPENERS = ("it",)          # who adds or tests a channel (relay._it_signs)
TELLS = ("it", "operations")   # whom Start here prompts


def _scope(sub: dict[str, Any]) -> str:
    only = list(sub.get("projects") or [])
    return "every project" if not only else ("this project only" if len(only) == 1 else f"{len(only)} projects")


def _var(sub: dict[str, Any]) -> str | None:
    return sub.get("url_env") or (sub.get("mail") or {}).get("password_env")


def _last_test(factory: Any, sub_id: str) -> dict[str, Any] | None:
    rows = [r for r in relay.deliveries(factory, subscription=sub_id, limit=0) if r.get("kind") == "channel_test"]
    return {k: rows[-1].get(k) for k in ("outcome", "at", "error")} if rows else None


def channels(factory: Any, project: Any = None, environ: Mapping[str, str] | None = None) -> list[dict[str, Any]]:
    """The active channels (all, or those reaching ``project``): sink, scope, the variable's name and whether it is
    set."""
    env = os.environ if environ is None else environ
    out = []
    for sub in relay.subscriptions(factory):
        only = list(sub.get("projects") or [])
        if project is not None and only and project.pid not in only:
            continue
        var = _var(sub)
        out.append({"id": sub["id"], "sink": sub["sink"], "words": SINK_WORDS.get(sub["sink"], sub["sink"]),
                    "scope": _scope(sub), "projects": only, "personas": sub.get("personas") or [],
                    "variable": var, "variable_set": bool(var and env.get(var)) if var else None,
                    "missing": relay._missing(sub, env), "by": sub.get("by"),
                    "last_test": _last_test(factory, sub["id"])})
    return out


def _projects(factory: Any, project: Any) -> list[Any]:
    return [project] if project is not None else [p for p in factory.projects() if not p.pid.startswith("_")]


def fallbacks(factory: Any, project: Any = None) -> list[dict[str, Any]]:
    """Active automations a suggestion set with a square signal because no channel existed then."""
    out = []
    for a in au.automations(factory):
        origin = a.get("origin") or {}
        if a.get("state") != "active" or a["action"].get("kind") != "signal" or origin.get("via") not in (
                "suggestion", "watch"):
            continue
        pids = list(a["scope"].get("projects") or [])
        if project is not None and pids and project.pid not in pids:
            continue
        out.append({"id": a["id"], "name": a["name"], "projects": pids, "text": a["action"].get("text") or ""})
    return out


def waiting(factory: Any, project: Any = None) -> list[dict[str, Any]]:
    """What would tell a person but has no channel: signal fall-backs, offered suggestions that need one, and the
    failures part of an adopted project's watch."""
    from kernel import adopt_watch, automation_suggest

    rows = [{"kind": "automation", "id": f["id"], "what": f"{f['id']} {f['name']} goes to the Square as a signal",
             "projects": f["projects"]} for f in fallbacks(factory, project)]
    for p in _projects(factory, project):
        try:
            offered = automation_suggest.scan(factory, p.pid)["suggestions"]
        except (KeyError, ValueError, OSError):
            offered = []
        rows += [{"kind": "suggestion", "id": s["id"], "projects": [p.pid],
                  "what": f"{p.pid}: {s['label']} would only log a square signal"}
                 for s in offered if s.get("state") == "offered" and "channel" in (s.get("needs") or [])]
        watch = p.read(adopt_watch.FILE, {}) or {}
        rows += [{"kind": "watch", "id": f"{p.pid}:watch", "projects": [p.pid],
                  "what": f"{p.pid}: {part['label']}"} for part in watch.get("parts") or []
                 if "waits for a notification channel" in str(part.get("label"))]
    return rows


def state(factory: Any, project: Any = None, *, persona: str | None = None,
          environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Read only: the channels, what waits for one, and what this persona may do about it."""
    chans, wait = channels(factory, project, environ), waiting(factory, project)
    may = persona in OPENERS if persona else None
    if chans:
        said = (f"{len(chans)} notification channel{'s' if len(chans) != 1 else ''} set up"
                + (f"; {len(fallbacks(factory, project))} automation(s) still log square signals: switch them"
                   if fallbacks(factory, project) else "."))
    elif wait:
        said = (f"No notification channel: {len(wait)} alert(s) go to the Square as signals and nobody is told. "
                + ("Set up a notification channel." if may is not False else "IT adds one: ask IT."))
    else:
        said = "No notification channel yet, and nothing waits for one."
    return {"project": project.pid if project is not None else None, "has_channel": bool(chans), "channels": chans,
            "waiting": wait, "switchable": fallbacks(factory, project), "sinks": list(SINKS), "sink_words": SINK_WORDS,
            "may_add": may, "who_adds": "IT", "said": said,
            "scopes": {"every project": "platform-wide: every project's alerts may use it",
                       "this project only": "only this project's alerts go to it"}}


def _checked(sink: str, url: str | None, url_env: str | None, secret_env: str | None) -> None:
    if sink not in SINKS:
        raise ValueError(f"a channel is one of {', '.join(SINKS)}")
    if sink in ("teams", "slack") and url:
        raise ValueError(f"a {SINK_WORDS[sink]} address holds its own secret: name the environment variable that "
                         "holds it (TEAMS_URL), never the address")
    if sink == "webhook" and url and not str(url).startswith("https://"):
        raise ValueError("a webhook's address is https (or name the variable that holds it)")
    if sink == "webhook" and not secret_env:
        raise ValueError("a webhook names the environment variable of its signing secret")


def _covers(sub: dict[str, Any], pids: list[str]) -> bool:
    """Whether ``sub`` covers every project in ``pids`` (factory-wide automations need a platform-wide channel)."""
    only = list(sub.get("projects") or [])
    if not only:
        return True
    return bool(pids) and set(pids).issubset(set(only))


def _sub_for(factory: Any, pids: list[str]) -> str | None:
    """A channel covering ``pids``: a scoped one that covers every listed project, else a platform-wide one."""
    subs = relay.subscriptions(factory)
    shared = [s for s in subs if not s.get("projects")]
    if not pids:
        return str(shared[0]["id"]) if shared else None
    own = [s for s in subs if s.get("projects") and set(pids).issubset(set(s["projects"]))]
    return str((own or shared)[0]["id"]) if own or shared else None


def add(factory: Any, *, sink: str, person: str, persona: str, url_env: str | None = None, url: str | None = None,
        secret_env: str | None = None, mail: dict[str, Any] | None = None, personas: list[str] | None = None,
        projects: list[str] | None = None, environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """IT adds a channel (relay.subscribe, signed and ledgered); it says whether its variable is set here."""
    relay._it_signs(person, persona)
    _checked(sink, url, url_env, secret_env)
    notice = sink in relay.NOTICE_SINKS
    sub = relay.subscribe(factory, sink=sink, person=person, persona=persona, url=url or None,
                          url_env=url_env or None, secret_env=secret_env or None, mail=mail,
                          personas=list(personas or DEFAULT_PERSONAS) if notice else None,
                          types=None, projects=projects or None)
    env = os.environ if environ is None else environ
    missing = relay._missing(sub, env)
    said = (f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} not set here: set "
            f"{'it' if len(missing) == 1 else 'them'} on this machine, then Test." if missing
            else f"Added {sub['id']} ({SINK_WORDS[sink]}, {_scope(sub)}). Test it now.")
    return {"channel": next(c for c in channels(factory, environ=env) if c["id"] == sub["id"]), "missing": missing,
            "said": said, "switchable": [f for f in fallbacks(factory) if _covers(sub, f["projects"])]}


def _sub(factory: Any, sub_id: str) -> dict[str, Any]:
    found = next((s for s in relay.subscriptions(factory) if s["id"] == sub_id), None)
    if found is None:
        raise KeyError(f"no active notification channel {sub_id!r}")
    return found


def test(factory: Any, sub_id: str, *, person: str, persona: str, environ: Mapping[str, str] | None = None,
         post: Any = None, send: Any = None) -> dict[str, Any]:
    """One test notice through a channel: delivered, failed or not configured, with no address said or kept."""
    from kernel import automations_actions as acts
    from kernel.ledgerstore import LedgerStore
    from kernel.notices import NOT_HERE

    relay._it_signs(person, persona)
    sub = _sub(factory, sub_id)
    env = os.environ if environ is None else environ
    missing = relay._missing(sub, env)
    now = factory.clock.now()
    notice = {"digest": True, "event_id": f"test-{sub_id}-{int(now.timestamp())}", "card_kind": None,
              "headline": "Test notice from Rihmasto",
              "detail": f"{person} tested this channel ({sub_id}). Alerts set to notify it arrive like this.\n"
                        + NOT_HERE, "link": relay.config(factory)["cockpit"].rstrip("/") + "/#/automations"}
    status: int | None = None
    error: str | None = None
    if missing:
        outcome, error = "not configured", f"{', '.join(missing)} not set on this machine"
    else:
        try:
            status = acts._deliver(sub, notice, env, SimpleNamespace(post=post, send=send), now)
            error = None if 200 <= int(status) < 300 else f"HTTP {status}"
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            error = relay._scrub(f"{type(exc).__name__}: {exc}", sub, env)
        outcome = "delivered" if error is None else "failed"
    LedgerStore(factory.home / "relay" / "deliveries.jsonl", clock=factory.clock).append(
        "channel_test", {"subscription": sub_id, "sink": sub["sink"], "outcome": outcome, "status": status,
                         "error": error})
    factory_project(factory).log("relay_tested", {"id": sub_id, "outcome": outcome, "by": person, "persona": persona})
    said = {"delivered": f"Delivered: the test notice reached {sub_id}.",
            "not configured": f"Not sent: {error}. Set it, then Test again.",
            "failed": f"Failed: {error}"}[outcome]
    return {"subscription": sub_id, "outcome": outcome, "status": status, "error": error, "said": said}


def switch(factory: Any, ids: list[str] | None, *, person: str, persona: str) -> dict[str, Any]:
    """The signal fall-backs switched to notify a channel reaching their project, each through au.edit (signed)."""
    if not relay.subscriptions(factory):
        raise ValueError("add a notification channel first: the automations switch to it")
    relay._it_signs(person, persona)
    known = {f["id"]: f for f in fallbacks(factory)}
    chosen = [i for i in (ids if ids else list(known)) if i in known]
    switched, refused = [], []
    for aid in chosen:
        f = known[aid]
        sub = _sub_for(factory, f["projects"])
        if sub is None:
            refused.append({"id": aid, "why": "no channel reaches all of its projects"})
            continue
        try:
            au.edit(factory, aid, {"action": {"kind": "notify", "subscription": sub, "text": f["text"] or "{event}"}},
                    person=person, persona=persona)
            switched.append({"id": aid, "subscription": sub})
        except (DecisionRefused, ValueError, KeyError) as exc:
            refused.append({"id": aid, "why": str(exc)[:200]})
    factory_project(factory).log("notify_switched", {"automations": [s["id"] for s in switched], "by": person,
                                                     "persona": persona})
    n = len(switched)
    return {"switched": switched, "refused": refused,
            "said": (f"Switched {n} automation{'s' if n != 1 else ''} from square signals to a channel."
                     if n else (f"Nothing switched: {len(refused)} automation(s) had no channel reaching their scope."
                                if refused else "Nothing to switch: no automation logs a square signal for want of a "
                                "channel."))}


def next_actions(project: Any) -> list[dict[str, Any]]:
    """Start here's step (kernel/next_step.py) for IT and operations: no channel, and something set up on this project
    (an automation, a watch) tells nobody for want of one; an offered suggestion only says so on itself. Nothing when
    a channel exists or nothing waits."""
    factory = project.factory
    if project.pid.startswith("_") or channels(factory, project):
        return []
    wait = [w for w in waiting(factory, project) if w["kind"] != "suggestion"]   # set up, and telling nobody
    if not wait:
        return []
    return [{"id": "notify_setup", "label": f"Set up your first notification channel: {len(wait)} alert(s) go to "
             "the Square as signals and nobody is told", "personas": list(TELLS), "control": "notify_setup",
             "view": "automations", "command": "rihmasto relay subscribe --sink teams --url-env TEAMS_URL "
             "--notify it --person ... --persona it"}]


__all__ = ["SINKS", "add", "channels", "fallbacks", "next_actions", "state", "switch", "test", "waiting"]
