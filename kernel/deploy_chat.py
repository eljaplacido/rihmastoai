"""Ask Rihma about followed deployments (FR-DPL3), by rule from the readings: what is deployed where, is it up, why
is it failing, what changed since the last deploy, is my fix live, when did it last deploy, what is in one but not
another; and proposals the person confirms, signed: follow, stop following, check now.

It answers only what resolves to a followed deployment (by its name or environment) or to the followed deployments
as a whole, so "is the laptop up?" still reaches the machines' answer. With a project open, "where is this running?"
is kernel/destinations_cli.py's (it lists followed rows with their commit, age and drift); this takes what that does
not. Every answer says when it was read and the way to Destinations; a proposal is never offered to a persona its
route refuses (kernel/ask_gate.py). Chat never proposes an SSH reader: the form does (Take me there).
"""

from __future__ import annotations

import re
from typing import Any

from kernel.ask_records import _title
from kernel.native_chat import _act  # a proposal by rule, the same shape as the other areas' answers

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "follow_deployment": ("Follow a deployment: check it is up and which version runs", "POST",
                          "/api/projects/{pid}/deployments", ("name", "environment"),
                          ("name", "environment", "label", "url", "private", "expect_status", "max_ms", "readers",
                           "branch", "max_behind", "every", "note"), "deploy_follow"),
    "unfollow_deployment": ("Stop following a deployment", "POST", "/api/projects/{pid}/deployments/{name}/remove",
                            ("name",), (), "deploy_unfollow"),
    "check_deployment": ("Read a deployment now", "POST", "/api/projects/{pid}/deployments/{name}/check",
                         ("name",), (), "deploy_check"),
}
W = r"[a-z0-9][a-z0-9._-]{0,40}"
WHAT_WHERE = re.compile(r"\bwhat(?:'s| is)? (?:deployed|live|running) (?:where|in prod\w*)|\bwhat version (?:runs|is "
                        r"live|is deployed)|\bwhere is (?:it|this) deployed|\bwhat is deployed\b", re.I)
IS_UP = re.compile(rf"\bis (?:the |our )?(?P<x>{W}) (?:up|healthy|down|ok|working|live|running)\b", re.I)
WHY = re.compile(rf"\bwhy is (?:the |our )?(?P<x>{W}) (?:failing|down|broken)\b", re.I)
CHANGES = re.compile(r"\bwhat (?:changed|is new|is not (?:yet )?live) since (?:the )?(?:last )?deploy|\bwhat is not "
                     rf"(?:yet )?live\b|\bis (?:the |our )?(?P<x>{W}) behind\b|\bis my fix (?:live|deployed|in prod)",
                     re.I)
WHEN = re.compile(rf"\bwhen did (?:the |our )?(?P<x>{W}) (?:last )?deploy", re.I)
GAP = re.compile(rf"\bwhat is in (?P<a>{W}) but not (?:yet )?in (?P<b>{W})", re.I)
FOLLOW = re.compile(r"^\s*(?:please\s+)?follow (?:the |our )?(?:github )?(?P<what>deployments?|site|app|service|pages)"
                    r"(?: at (?P<url>https?://\S+?))?(?: as (?P<env>[a-z0-9][a-z0-9._-]{0,39}))?\s*[?.!]*\s*$", re.I)
UNFOLLOW = re.compile(rf"\b(?:stop following|unfollow) (?:the )?(?P<x>{W})", re.I)
CHECK = re.compile(rf"\bcheck (?:the |all |my )?deployments?(?: now)?\b|\bcheck (?P<x>{W}) now\b", re.I)
RUNS = re.compile(r"\bis where it runs up\b|\btest (?:the|its) (?:site|deployment)\b", re.I)
GENERIC = ("it", "site", "app", "service", "website", "deployment", "this")
PROD = ("production", "prod", "live")


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/destinations" if project is not None else "#/health"


def _out(answer: str, project: Any, control: str = "deploy_list", propose: list | None = None) -> dict[str, Any]:
    route = _route(project)
    open_it = {"action": "open", "args": {"route": route}, "why": "See the followed deployments on Destinations: "
               "their state, deployed commit, drift, and Check now, What changed, Edit or Stop following",
               "project": project.pid if project is not None else None}
    return {"answer": answer, "navigate": {"route": route, "control": control}, "propose": [open_it, *(propose or [])],
            "dropped": [], "sources": [], "by": "rule", "matches": ["deployments"]}


def _whose(op: str, persona: str) -> str | None:
    from kernel import ask_gate

    return ask_gate.refused(op, {}, persona)


def _rows(project: Any) -> list[dict[str, Any]]:
    from kernel import deploy_view

    return deploy_view._rows(project)


def _find(project: Any, word: str | None) -> list[dict[str, Any]]:
    """The followed rows a word names: a deployment's name, an environment, production by its usual words, or every
    one for a generic word when only one is followed."""
    rows = _rows(project)
    w = str(word or "").lower()
    named = [r for r in rows if r["id"] == f"followed:{w}" or r["environment"] == w]
    if named:
        return named
    if w in PROD:
        return [r for r in rows if r["tier"] == "production"]
    if w in GENERIC and rows:
        prod = [r for r in rows if r["tier"] == "production"]
        return prod or rows[:1]
    return []


def _name(row: dict[str, Any]) -> str:
    return row["id"].split(":", 1)[1]


def _read_at(row: dict[str, Any]) -> str:
    at = (row.get("health") or {}).get("at")
    return f"read {str(at)[:16].replace('T', ' ')}" if at else "not read yet"


def _state_line(row: dict[str, Any]) -> str:
    from kernel import deploy_drift

    line = f"{row['label']} is {row['state']}"
    if row.get("last_delivery"):
        line += f", runs {row['last_delivery']['what']}"
    drift = (row.get("details") or {}).get("drift") or {}
    if drift.get("state"):
        line += f", {deploy_drift.said(drift).split(':')[0]}"
    why = (row.get("health") or {}).get("why")
    if row["state"] in ("failing", "not measured") and why:
        line += f" ({why})"
    return line + f" ({_read_at(row)})"


def _stale(row: dict[str, Any], project: Any) -> bool:
    from kernel.checks import store

    at = (row.get("health") or {}).get("at")
    every = store.minutes((row.get("details") or {}).get("every")) or 15
    if not at:
        return True
    try:
        import datetime as dt

        when = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return True
    return (project.factory.clock.now() - when).total_seconds() > 2 * every * 60


# -- the answers --------------------------------------------------------------------------------------------------

def _where(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    if project is None:
        from kernel import deploy_view

        lines = deploy_view.across(factory)
        if not lines:
            return _out("No project follows a deployment yet. Open a project's Destinations and follow where it "
                        "already runs: Rihmasto then checks it is up and which version runs.", None)
        by: dict[str, list[str]] = {}
        for x in lines:
            by.setdefault(x["title"], []).append(f"{x['environment']} {x['state']}" + (f", runs {x['runs']}"
                                                                                      if x["runs"] else ""))
        said = "; ".join(f"{t}: {', '.join(v)}" for t, v in by.items())
        return _out(f"{len(by)} project{'s' if len(by) != 1 else ''} follow deployments: {said}.", None)
    rows = _rows(project)
    if not rows:
        return _suggest(factory, project, persona, f"Rihmasto does not follow where {_title(project)} runs yet.")
    return _out(f"{_title(project)}: " + "; ".join(_state_line(r) for r in rows) + ". Next: see what is not live "
                "yet (What changed).", project, "deploy_changes")


def _suggest(factory: Any, project: Any, persona: str, lead: str) -> dict[str, Any]:
    from kernel import deploy_discover

    found = deploy_discover.suggest(project)
    items = found["suggestions"][:3]
    if not items:
        note = f" {found['note']}" if found.get("note") else ""
        return _out(f"{lead} Follow one on Destinations (Follow a deployment): its address and a reader of which "
                    f"version runs.{note}", project, "deploy_follow")
    said = "; ".join(s["why"] for s in items)
    whose = _whose("follow_deployment", persona)
    if whose:
        return _out(f"{lead} It found {said}. Following it is not yours to confirm: {whose}.", project, "deploy_follow")
    props = [p for s in items for p in _act(factory, "follow_deployment", dict(s["fields"]), persona, project,
                                            f"Follow {s['fields']['name']} ({s['fields']['environment']})")]
    return _out(f"{lead} It found {said}. Follow {'them' if len(items) > 1 else 'it'}?", project, "deploy_suggest",
                props)


def _is_up(factory: Any, project: Any, persona: str, word: str) -> dict[str, Any] | None:
    rows = _find(project, word)
    if not rows:
        if _rows(project) or word.lower() not in (*GENERIC, *PROD):
            return None
        from kernel import deploy_discover

        if not deploy_discover.suggest(project)["suggestions"]:
            return None                     # the existing "is it up" route answers (it re-asks where it runs)
        return _suggest(factory, project, persona, f"Rihmasto does not follow where {_title(project)} runs yet.")
    props = []
    if not _whose("check_deployment", persona):
        props = [p for r in rows if _stale(r, project) for p in _act(factory, "check_deployment", {"name": _name(r)},
                                                                     persona, project, f"Read {_name(r)} now")]
    old = " The reading is old: Check now reads it again." if props else ""
    return _out("; ".join(_state_line(r) for r in rows) + "." + old, project, "deploy_check", props[:5])


def _why(project: Any, persona: str, word: str) -> dict[str, Any] | None:
    from kernel import health_causes

    rows = _find(project, word)
    if not rows:
        return None
    r = rows[0]
    details = r.get("details") or {}
    cause = health_causes.of(details.get("cause"))
    text = _state_line(r) + "."
    if cause:
        text += f" Cause: {cause.title}. Fix: {cause.fix}"
    if details.get("incident"):
        text += f" Incident {details['incident']} is open in the Inbox."
    props = []
    draft = details.get("draft")
    if draft:
        props.append({"action": "ask_put", "why": f"Ask {draft['to']} on {draft.get('machine')}.", "persona": persona,
                      "project": project.pid, "args": {k: draft.get(k) for k in ("to", "machine", "text", "why",
                                                                                   "expects", "source")}})
        text += f" I drafted an ask to {draft['to']} on {draft.get('machine')}: confirm it to send."
    return _out(text, project, "destinations_investigate", props)


def _spec_and_last(project: Any, row: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    from kernel import deploy_follow

    return deploy_follow.get(project, _name(row)), (row.get("details") or {}).get("deployed")


def _changes(project: Any, word: str | None) -> dict[str, Any] | None:
    from kernel import deploy_drift

    rows = _find(project, word or "it")
    if not rows:
        return None
    spec, deployed = _spec_and_last(project, rows[0])
    if spec is None:
        return None
    found = deploy_drift.changes(project, spec, deployed)
    subjects = "; ".join(f"{c['sha']} {c['subject']}" for c in found["commits"][:8])
    text = f"{rows[0]['label']}: {found['said']}" + (f". Not live yet: {subjects}" if subjects else "")
    if found["fixed"]:
        text += ". Fixed and not live yet: " + "; ".join(f"{f['id']} (commit {f['commit']})" for f in found["fixed"])
    return _out(text + f" ({_read_at(rows[0])}).", project, "deploy_changes")


def _when(project: Any, word: str) -> dict[str, Any] | None:
    from kernel import deploy_events

    rows = _find(project, word)
    if not rows:
        return None
    r = rows[0]
    seen = [x for x in deploy_events.seen(project, _name(r)) if x.get("commit") or x.get("version")]
    if not seen:
        return _out(f"{r['label']}: no deploy seen yet ({_read_at(r)}).", project, "deploy_check")
    last = seen[-1]
    what = (last.get("commit") or "")[:7] or last.get("version")
    when = last.get("deployed_at") or last.get("at")
    return _out(f"{r['label']} last deployed {what} at {str(when)[:16].replace('T', ' ')} (seen "
                f"{str(last.get('at'))[:16].replace('T', ' ')}).", project, "deploy_list")


def _gap(project: Any, a: str, b: str) -> dict[str, Any] | None:
    from kernel import deploy_drift

    ra, rb = _find(project, a), _find(project, b)
    if not ra or not rb:
        return None
    found = deploy_drift.gap(project, _name(ra[0]), _name(rb[0]))
    when = f" ({_read_at(ra[0])}; {_read_at(rb[0])})"
    if found["state"] != "measured":
        return _out(f"What is in {a} but not in {b} is not measured: {found['why']}{when}.", project,
                    "deploy_changes")
    subjects = "; ".join(f"{c['sha']} {c['subject']}" for c in found["commits"][:8])
    return _out(f"{found['said']}" + (f": {subjects}" if subjects else "") + f"{when}.", project, "deploy_changes")


def _follow(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any]:
    from kernel import deploy_follow, deploy_readers

    whose = _whose("follow_deployment", persona)
    if whose:
        return _out(f"Following a deployment is not yours to confirm: {whose}.", project, "deploy_follow")
    if not m.group("url"):
        return _suggest(factory, project, persona, "Here is what Rihmasto found to follow.")
    host = deploy_readers.host_of(m.group("url"))
    env = (m.group("env") or "production").lower()
    fields = {"name": _slug(env), "environment": env, "url": m.group("url"),
              "label": host.split(".")[0][:60] if host else ""}
    try:
        deploy_follow.checked(fields, None, persona=persona, project=project)
    except deploy_readers.DeploymentRefused as exc:
        return _out(f"That cannot be followed as said: {exc}. The form on Destinations helps.", project,
                    "deploy_follow")
    props = _act(factory, "follow_deployment", fields, persona, project, f"Follow {fields['name']} ({env})")
    return _out(f"I can follow {host} as {env}: Rihmasto then checks it is up every 15 minutes. Add a reader of which "
                "version runs on Destinations (Edit).", project, "deploy_follow", props)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", text.lower()).strip("-")[:31] or "deployment"


def _unfollow(factory: Any, project: Any, persona: str, word: str) -> dict[str, Any] | None:
    rows = _find(project, word)
    if not rows or word.lower() in GENERIC:
        return None
    whose = _whose("unfollow_deployment", persona)
    if whose:
        return _out(f"Stopping following {_name(rows[0])} is not yours to confirm: {whose}.", project,
                    "deploy_unfollow")
    return _out(f"I can stop following {_name(rows[0])}: its check is disabled; past readings and incidents keep "
                "their record.", project, "deploy_unfollow",
                _act(factory, "unfollow_deployment", {"name": _name(rows[0])}, persona, project,
                     f"Stop following {_name(rows[0])}"))


def _check(factory: Any, project: Any, persona: str, word: str | None) -> dict[str, Any] | None:
    rows = _find(project, word) if word else _rows(project)
    if not rows:
        return None
    whose = _whose("check_deployment", persona)
    if whose:
        return _out(f"Reading a deployment now is not yours to confirm: {whose}.", project, "deploy_check")
    props = [p for r in rows[:5] for p in _act(factory, "check_deployment", {"name": _name(r)}, persona, project,
                                               f"Read {_name(r)} now")]
    return _out(f"I can read {len(rows[:5])} followed deployment{'s' if len(rows) != 1 else ''} now; each result "
                "is recorded on Health.", project, "deploy_check", props)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The answer by rule, or None when the question is not about a followed deployment."""
    q = str(question or "")
    if project is not None and str(project.pid).startswith("_"):
        project = None
    if WHAT_WHERE.search(q):
        return _where(factory, project, persona)
    if project is None:
        return None
    return _project_answer(factory, project, persona, q)


def _project_answer(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """The first rule whose words match answers (or says None for the chain): "is where it runs up" and "test the
    deployment" are RUN's once anything is followed (C10), and Test connection's (kernel/conn_test_chat.py) before."""
    rules = ((FOLLOW, lambda m: _follow(factory, project, persona, m)),
             (UNFOLLOW, lambda m: _unfollow(factory, project, persona, m.group("x"))),
             (GAP, lambda m: _gap(project, m.group("a"), m.group("b"))),
             (WHY, lambda m: _why(project, persona, m.group("x"))),
             (CHANGES, lambda m: _changes(project, m.group("x"))),
             (WHEN, lambda m: _when(project, m.group("x"))),
             (RUNS, lambda m: _is_up(factory, project, persona, "it") if _rows(project) else None),
             (CHECK, lambda m: _check(factory, project, persona, m.group("x"))),
             (IS_UP, lambda m: _is_up(factory, project, persona, m.group("x"))))
    for pattern, handle in rules:
        m = pattern.search(q)
        if m:
            return handle(m)
    return None
