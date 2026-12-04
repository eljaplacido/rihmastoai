"""The write sweep's resolvers for the build areas of 2026-12-02 (tools/write_sweep.py, FR-SWP1): a project's official
copy, development as it happens on other machines, followed deployments, cloud agents' identities and insights from
elsewhere. Each reads the record its operation acts on the way its own view reads it, and returns the project and the
arguments; with none it raises NotPressed("nothing").

What reaches another machine or a code host is not pressed, by tools/write_sweep_args.py NOT_HERE: reading the
official copy over ssh, adopting from a machine, reading a deployment, reading what cloud agents did and replying on
their pull request.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_args import PERSON, NotPressed, _projects, adopted_project, main_project

Found = tuple[Any, dict[str, Any]]
REASON = "the write sweep"
DEPLOYMENT = "web-prod"
AGENT = "nightly-bot"
PASTED = "\n".join((
    '{"title": "Gift cards", "text": "Shoppers ask for gift cards at the checkout.", "id": "sweep-1"}',
    '{"title": "Night theme", "text": "Evening shoppers would like a darker page.", "id": "sweep-2"}'))


def _main(f: Any) -> Any:
    p = main_project(f)
    if p is None:
        raise NotPressed("nothing", "no project of the home fits it")
    return p


# -- a project's official copy (FR-MCH1) ------------------------------------------------------------------------

def _readable(f: Any, folder: str) -> None:
    """The copy's own folder, allowed as a root the cockpit may read when it is not already (signed, in the copy)."""
    from kernel import source_guard
    from kernel.learn import factory_project

    try:
        source_guard.check_folder(folder, "developer", f.home)
    except source_guard.SourceRefused:
        source_guard.allow(f.home, folder, person=PERSON, persona="it", enforced=False, confirmed=True,
                           log=factory_project(f).log)


def official_copy_here(f: Any) -> Found:
    """The adopted project's official copy set to the folder it already is, on this computer."""
    from kernel.ide_connect import folder_of

    p = adopted_project(f)
    where = folder_of(p) if p is not None and p.meta.get("source_kind") == "adopted" else None
    if where is None or not p.path("repo.git").is_dir():
        raise NotPressed("nothing", "an adopted project with its folder in the copy")
    _readable(f, where.as_posix())
    return p, {"machine": "this", "path": where.as_posix(), "why": REASON}


# -- development as it happens (FR-DEV3, FR-DEV4) ---------------------------------------------------------------

def _machine(f: Any) -> str:
    from kernel import machines

    rows = machines.listed(f)
    if not rows:
        raise NotPressed("nothing", "a machine in Settings, Machines")
    return rows[0]["name"]


def dev_reading(f: Any) -> Found:
    """Reading turned on for an ssh machine; a machine reached otherwise has it set off (a record all the same)."""
    from kernel import machines

    name = _machine(f)
    return None, {"machine": name, "on": (machines.get(f, name) or {}).get("reach") == "ssh"}


def dev_token(f: Any) -> Found:
    return None, {"machine": _machine(f), "projects": [_main(f).pid], "days": 30}


def dev_token_live(f: Any) -> Found:
    from kernel import devlive_tokens

    live = [t for t in devlive_tokens.listed(f) if t.get("state") == "live"]
    if not live:
        raise NotPressed("nothing", "a live relay token")
    return None, {"id": live[0]["id"], "why": REASON}


def dev_folder(f: Any) -> Found:
    p = _main(f)
    return p, {"machine": _machine(f), "path": f"/srv/{p.pid}"}


def dev_read_machine(f: Any) -> Found:
    from kernel import devlive_reading

    read = sorted(devlive_reading.every(f))
    if not read:
        raise NotPressed("nothing", "a machine whose development is read")
    return None, {"machine": read[0]}


def dev_import(f: Any) -> Found:
    """One dev-event/1 line, as the probe prints it, imported for the machine by hand."""
    import datetime as dt
    import json

    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")   # development events are on the wall clock
    event = {"v": 1, "id": f"sweep-{at}", "at": at, "event": "session.started",
             "agent": {"harness": "opencode", "session": "sweep-1"}, "where": {"cwd": f"/srv/{_main(f).pid}"},
             "what": {}}
    return None, {"machine": _machine(f), "lines": json.dumps(event) + "\n"}


# -- followed deployments (FR-DPL1..3) --------------------------------------------------------------------------

def deployment_new(f: Any) -> Found:
    """A deployment followed at a loopback address: following it records the row, reading it is not pressed."""
    return _main(f), {"name": DEPLOYMENT, "environment": "production", "url": "http://127.0.0.1:9/", "private": True,
                      "note": REASON}


def deployment_followed(f: Any) -> Found:
    from kernel import deploy_follow

    for p in _projects(f):
        rows = deploy_follow.listed(p)
        if rows:
            return p, {"name": rows[0]["name"]}
    raise NotPressed("nothing", "a followed deployment")


# -- cloud agents' identities (FR-CLD1) -------------------------------------------------------------------------

def cloud_declare(f: Any) -> Found:
    identity = {"name": AGENT, "kind": "scheduled", "match": {"logins": [AGENT]}}
    return _main(f), {"identity": identity, "scope": "project"}


def cloud_declared(f: Any) -> Found:
    from kernel import cloud_rules

    for p in _projects(f):
        own = cloud_rules.rules(f, p)["project"]
        if own:
            return p, {"name": own[0]["name"], "scope": "project"}
    raise NotPressed("nothing", "an agent identity a project declared")


def cloud_ignore(f: Any) -> Found:
    return _main(f), {"name": "dependabot", "on": True}


# -- insights from elsewhere (FR-INS3, FR-INS4) -----------------------------------------------------------------

def feed_new(f: Any) -> Found:
    """A folder feed on the adopted project's own folder in the copy (read at once when added)."""
    from kernel.ide_connect import folder_of

    p, main = adopted_project(f), _main(f)
    where = folder_of(p) if p is not None else None
    if where is None:
        raise NotPressed("nothing", "a project folder in the copy to read notes from")
    _readable(f, where.as_posix())
    return main, {"project": main.pid, "kind": "folder", "label": "Swept notes", "path": where.as_posix()}


def _feed(state: str) -> Callable[[Any], Found]:
    def resolve(f: Any) -> Found:
        from kernel.insight_import import feeds

        for p in _projects(f):
            rows = [x for x in feeds.feeds(p) if x.get("kind") == "folder" and x.get("state") == state]
            if rows:
                return p, {"feed": rows[0]["id"], "project": p.pid}
        raise NotPressed("nothing", f"a folder feed of insights, {state}")
    return resolve


def feed_token(f: Any) -> Found:
    from kernel.insight_import import feeds, push

    for p in _projects(f):
        for feed in feeds.feeds(p):
            live = [t for t in push.tokens(f, p.pid, feed["id"]) if t.get("state") == "live"]
            if live:
                return p, {"feed": feed["id"], "project": p.pid, "token": live[0]["id"]}
    raise NotPressed("nothing", "a live push token of an insight feed")


def _unvetted(f: Any, n: int) -> tuple[Any, list[str]]:
    from kernel.insight_import import inbox

    for p in _projects(f):
        rows = inbox.items(p, state="unvetted")
        if len(rows) > n:
            return p, [rows[n]["id"]]
    raise NotPressed("nothing", "an insight from elsewhere nobody vetted")


def insight_paste(f: Any) -> Found:
    return _main(f), {"text": PASTED, "format": "jsonl"}


def insight_accept(f: Any) -> Found:
    p, ids = _unvetted(f, 0)
    return p, {"ids": ids, "as": "change"}


def insight_dismiss(f: Any) -> Found:
    p, ids = _unvetted(f, 0)
    return p, {"project": p.pid, "ids": ids, "reason": "not_now", "note": REASON}


def insight_unrouted(f: Any) -> Found:
    from kernel.insight_import import inbox
    from kernel.learn import factory_project

    rows = inbox.items(factory_project(f), state="unvetted")
    if not rows:
        raise NotPressed("nothing", "an insight that came in for no project")
    p = _main(f)
    return p, {"ids": [rows[0]["id"]], "project": p.pid}


AREAS: dict[str, Callable[[Any], Found]] = {
    "set_official_copy": official_copy_here,
    "dev_reading_set": dev_reading, "dev_token_issue": dev_token, "dev_token_revoke": dev_token_live,
    "dev_folder_map": dev_folder, "dev_reading_forget": dev_read_machine, "dev_reading_import": dev_import,
    "follow_deployment": deployment_new, "unfollow_deployment": deployment_followed,
    "declare_cloud_agent": cloud_declare, "forget_cloud_agent": cloud_declared, "ignore_cloud_agent": cloud_ignore,
    "add_insight_feed": feed_new, "read_insight_feed": _feed("active"), "stop_insight_feed": _feed("active"),
    "revoke_insight_token": feed_token, "paste_insights": insight_paste, "accept_insights": insight_accept,
    "dismiss_insights": insight_dismiss, "route_insights": insight_unrouted,
}

# >>> pru: readiness, what each project should have, and Cynefin as advice (FR-RDY1-AC-4, FR-CYN1)


def readiness_to_set(f: Any) -> Found:
    """The main project's docs set one level above what it should have now, with a reason (Undo puts it back)."""
    from kernel import readiness
    from kernel.readiness import LEVELS

    p = _main(f)
    now = readiness.expected(f, p)["docs"]["level"]
    return p, {"area": "docs", "level": LEVELS[min(len(LEVELS) - 1, LEVELS.index(now) + 1)], "project": p.pid,
               "reason": REASON}


def readiness_changed(f: Any) -> Found:
    """The last change of what a project should have, in the scope it was made (a project's first, then the home's)."""
    from kernel import readiness_override as ro

    for p in _projects(f):
        if (ro._doc(p).get("changes") or []):
            return p, {"project": p.pid}
    if ro._doc(ro._store(f, None)).get("changes"):
        return None, {}
    raise NotPressed("nothing", "a change of what a project should have")


def cynefin_to_confirm(f: Any) -> Found:
    """The main project's proposed kind of problem, kept as proposed."""
    from kernel import cynefin

    p = _main(f)
    return p, {"domain": cynefin.propose(p)["domain"], "note": REASON}


AREAS.update({"set_readiness_expectation": readiness_to_set, "undo_readiness_expectation": readiness_changed,
              "confirm_cynefin": cynefin_to_confirm})
# <<< pru

# >>> insights-capacity: endorse from a viewpoint, a play-test issue, capacity, the shared quota (JDG1, INS2, F1, QTA1)
def open_card(f: Any) -> Found:
    """The main project's first open card, endorsed from the customer viewpoint."""
    from kernel.canon import Canon

    p = _main(f)
    cards = Canon(p).cards(state="open")
    if not cards:
        raise NotPressed("nothing", "an open card to endorse")
    return p, {"card": cards[0]["id"], "lens": "customer", "verdict": "approve", "note": REASON}


AREAS.update({
    "endorse_card": open_card,
    "report_playtest_issue": lambda f: (_main(f), {"subsystem": "*", "text": f"Reported by {REASON}"}),
    "set_capacity_mode": lambda f: (None, {"mode": "shadow"}),
    "set_capacity_quota": lambda f: (None, {"resource": "gpu-box", "slots": 2,
                                            "shared": os.path.join(str(f.home), "shared-quota")}),
})
# <<< insights-capacity
