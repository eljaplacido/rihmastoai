"""Ask Rihma's answers across projects (FR-ASK1): asked with no project open, or in Rihmasto itself, a state question
is answered from every live project's records: open incidents, archived projects, what waits on the person, releases,
the ledgers, how many projects are live, what ran today, whether anything is down, the projects that come from a
machine, and a feedback item. Inside Rihmasto itself, its own cards answer first. Nothing is written.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.ask_state import _rule
from kernel.ask_state_more import _out
from kernel.say_join import persona as say_persona
from kernel.say_join import short

FB_ID = re.compile(r"\bFB-\d{3,6}\b", re.I)
# What says a running product is down: a failed probe of where it runs (a failed test or scan is not an outage)
DOWN = re.compile(r"check:(?:probe|http|uptime|tls)", re.I)



def _titled(factory: Any, pid: str | None) -> str:
    if not pid:
        return "Rihmasto itself"
    try:
        return str(factory.project(pid).meta.get("title") or pid)
    except (KeyError, FileNotFoundError, ValueError):
        return pid


def feedback_item(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """A feedback item named by its id: what was said and where it stands (Your feedback)."""
    from kernel import feedback_loop

    fid = FB_ID.search(q)
    if fid is None:
        return None
    row = next((r for r in feedback_loop.items(factory) if str(r.get("id")).upper() == fid.group(0).upper()), None)
    if row is None:
        return _out(f"No feedback item {fid.group(0).upper()} is recorded. Your feedback lists every one.",
                    "#/feedback", "fb_loop", ["fb_loop"])
    step = (" Next: it waits for a fix; a developer marks it being fixed, then fixed with the commit."
            if row["state"] in ("received", "being fixed") else "")
    return _out(feedback_loop.said(row) + "." + step, "#/feedback", "fb_loop", ["fb_loop"])


def incidents(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import incidents as inc

    rows = [i for i in inc.incidents(factory) if i["state"] not in inc.DONE]
    if not rows:
        return _out("No incident is open in any live project.", "#/incidents", "incidents_open", ["incidents_all"])
    by: dict[str, int] = {}
    for i in rows:
        by[_titled(factory, i.get("project"))] = by.get(_titled(factory, i.get("project")), 0) + 1
    said = ", ".join(f"{t} {n}" for t, n in sorted(by.items(), key=lambda x: -x[1])[:6])
    first = rows[0]
    return _out(f"{len(rows)} incident(s) open: {said}. Newest: {first['id']} {short(first.get('summary'), 90)}. Next: "
                f"open {first['id']} and press Investigate.", "#/incidents", "incidents_open", ["incidents_all"])


def archived(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import project_archive

    rows = project_archive.archived(factory)
    if not rows:
        return _out("No project is archived.", "#/projects", "archived_projects", ["archived_projects"])
    said = "; ".join(f"{r['title']} ({short((r.get('archived') or {}).get('reason') or 'no reason given', 60)})"
                     for r in rows[:6])
    return _out(f"{len(rows)} project(s) archived: {said}. Each is read-only until restored (Projects, Archived, "
                "Restore).", "#/projects", "archived_projects", ["archived_projects"])


def waiting(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """The cards that wait on the persona across projects, as the Inbox counts them."""
    from kernel.assistant_snapshot import _waiting_cards

    cards = _waiting_cards(factory, list(factory.projects()), persona)
    mine = [c for c in cards if c["yours"]]
    as_ = say_persona(persona)
    if not mine:
        return _out(f"Nothing waits on you as {as_}. {len(cards)} card(s) wait on other personas: All decisions lists "
                    "them.", "#/inbox", None, ["inbox_all"])
    by: dict[str, int] = {}
    for c in mine:
        by[_titled(factory, c["project"])] = by.get(_titled(factory, c["project"]), 0) + 1
    said = ", ".join(f"{t} {n}" for t, n in sorted(by.items(), key=lambda x: -x[1])[:6])
    first = mine[0]
    return _out(f"{len(mine)} card(s) wait on you as {as_}: {said}. First: {first['card']} ({first['kind']}) "
                f"{first['title']} in {_titled(factory, first['project'])}. Next: All decisions, or open that "
                "project's Inbox.", "#/inbox", None, ["inbox_all"])


def to_review(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """What the Review holds for the persona across projects: each group counted, the first item to look at and the
    next step, from the same records as the Review page (kernel/review.py). Reading only."""
    from kernel import review as rv

    r = rv.review(factory, persona=persona, diffs=False)
    open_ = [(g, [i for i in g["items"] if not i.get("reviewed")]) for g in r["groups"]]
    said = ", ".join(f"{len(items)} {g['label'].lower()}" for g, items in open_ if items)
    since = r["basis"]
    if not said:
        return _out(f"Since you last looked ({since}): nothing new to review in any project. Next: nothing waits; the "
                    "Review fills as agents ship, fail or decide.", "#/review", "review_mark", ["review_all"])
    group, items = next((g, items) for g, items in open_ if items)
    first = items[0]
    where = f" in {first['project_title']}" if first.get("project_title") else ""
    return _out(f"Since you last looked ({since}): {said}. First: {short(first['title'], 90)}{where} "
                f"({group['label'].lower()}). Next: open it on Review, act on it in place, then mark it reviewed.",
                "#/review", "review_mark", ["review_all"])


def releases(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel.deliver import in_production
    from kernel.deliver import releases as rels

    rows = [(p, rels(p)) for p in factory.projects() if not p.pid.startswith("_")]
    had = [(p, r) for p, r in rows if r]
    if not had:
        return _out("No project has a release yet: a project releases once its tasks pass their gates.", "#/projects",
                    None, ["projects"])
    said = "; ".join(f"{p.meta.get('title')}: release {r[-1].get('release')} {r[-1].get('state')}"
                     + (", in production" if in_production(p) else "") for p, r in had[:6])
    return _out(f"{len(had)} project(s) have releases: {said}.", "#/projects", None, ["projects"])


def ledgers(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Each live project's record of events: how many records and whether its chain is intact."""
    rows = []
    for p in factory.projects():
        led = p.ledger()
        rows.append((str(p.meta.get("title") or p.pid), len(led.records()), led.verify().intact))
    broken = [t for t, _, ok in rows if not ok]
    total = sum(n for _, n, _ in rows)
    said = ("every chain is intact" if not broken else f"broken: {', '.join(broken[:4])}")
    return _out(f"{len(rows)} ledgers, {total} records in all: {said}. Each project's Ledger shows its events and who "
                "acted; \"is the ledger intact?\" inside one anchors it.", "#/projects", None, ["projects"])


def live_count(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """How many projects are live, being built and being shaped: the Home figure, by its one definition."""
    from kernel import signals

    sq = signals.square(factory)
    c, total = sq["corners"], (sq.get("pipeline") or {}).get("total") or 0
    names = ", ".join(_titled(factory, pid) for pid in sq.get("live") or [])
    return _out(f"{c['live']} of {total} project(s) live" + (f" ({names})" if names else "")
                + f", {c['building']} being built, {c['shaping']} being shaped. Live means a production slot holds a "
                "current release, or an adopted solution is monitored where it runs.", "#/projects", None,
                ["projects"])


def down(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Whether anything that runs in production is down: its open incidents, from the records."""
    from kernel import incidents as inc
    from kernel.deliver import in_production

    live = [p for p in factory.projects() if not p.pid.startswith("_") and in_production(p)]
    rows = [i for i in inc.incidents(factory) if i["state"] not in inc.DONE and i.get("project") in
            {p.pid for p in live} and (i.get("kind") == "product_not_running" or DOWN.match(str(i.get("where") or "")))]
    if not live:
        return _out("Nothing runs in production, so nothing there can be down. Open incidents: \"any open "
                    "incidents?\".", "#/incidents", "incidents_open", ["incidents_all"])
    if not rows:
        return _out(f"Nothing in production is known to be down: {len(live)} project(s) run there with no open "
                    "incident.", "#/health", None, ["health_all"])
    said = "; ".join(f"{i['id']} {short(i.get('summary'), 80)}" for i in rows[:4])
    return _out(f"{len(rows)} open incident(s) on what runs in production: {said}. Next: open {rows[0]['id']}.",
                "#/incidents", "incidents_open", ["incidents_all"])


def from_machine(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """The projects whose code comes from a machine the question names (their origin over ssh)."""
    from kernel import project_origin

    hosts: dict[str, list[str]] = {}
    for p in factory.projects():
        o = project_origin.origin(p)
        if o.get("kind") == "machine" and o.get("host"):
            hosts.setdefault(str(o["host"]).lower(), []).append(str(p.meta.get("title") or p.pid))
    said = set(re.findall(r"[\w.-]+", q.lower()))
    named = [h for h in hosts if h in said] or (list(hosts) if re.search(r"\bgpu\b|\bmachines?\b", q, re.I) else [])
    if not named:
        return None
    lines = "; ".join(f"from {h}: {', '.join(hosts[h][:8])}" for h in named)
    return _out(f"Projects whose code comes from another machine: {lines}. Each reads its code over ssh; registering "
                "the machine lets Rihmasto test and reach it.", "#/settings", "machines_page", ["machines_page"])


# (the words, what answers them) with no project open, first match first
ACROSS: tuple[tuple[re.Pattern[str], Any], ...] = (
    (FB_ID, feedback_item),
    (_rule(r"\bfeedback\b[^?.!]{0,20}\b(?:status|state|fixed)\b|\bmy feedback\b"),
     lambda f, p, who, q: _again(f, who, "what happened to my feedback?")),
    (_rule(r"\bincidents?\b"), incidents),
    (_rule(r"\barchived?\b"), archived),
    (_rule(r"\bprojects?\b[^?.!]{0,30}\bfrom\b|\bcome from\b"), from_machine),
    (_rule(r"\bhow many projects\b|\bprojects? (?:are )?live\b|\blive projects\b"), live_count),
    (_rule(r"\bdown\b|\boutage\b|\bin production\b[^?.!]{0,20}\b(?:broken|failing)\b"), down),
    (_rule(r"\bautomations?\b[^?.!]{0,20}\b(?:ran|run|today|overnight)\b|\bwhat ran\b"),
     lambda f, p, who, q: _again(f, who, "what ran today?")),
    (_rule(r"\b(?:what|anything)\b[^?.!]{0,25}\b(?:waits?|waiting|needs?)\b[^?.!]{0,10}\b(?:on |for )?(?:me|us)\b|"
           r"\bwhat (?:do|should|must) i (?:need to )?(?:approve|decide)\b|\binbox\b|\bcards? (?:waiting|open)\b"),
     waiting),
    (_rule(r"\bwhat (?:should|do|must|can) (?:i|we) review\b|\b(?:needs?|waiting (?:for|on)) (?:my |our )?review\b|"
           r"\bto review\b"), to_review),
    (_rule(r"\bwhich projects? needs? me\b|\bwhich projects? (?:is|are) (?:in )?(?:the )?worst\b"),
     lambda f, p, who, q: _again(f, who, "what should I do next?")),
    (_rule(r"\breleases?\b"), releases),
    (_rule(r"\bledgers?\b|\baudit trail\b"), ledgers),
    (_rule(r"\bmachines?\b|\bkoneita\b"), lambda f, p, who, q: _again(f, who, "which machines do I have?")),
    (_rule(r"\bcost\w*\b|\bspend\b|\bper month\b|\bin models\b"),
     lambda f, p, who, q: _again(f, who, "what did the agents cost")),
)


def _again(factory: Any, persona: str, words: str) -> dict[str, Any] | None:
    from kernel.ask_records_more import reask

    return reask(factory, None, persona, words)


def answer(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """Across projects; in Rihmasto itself (``project`` is its own records), a card it names first."""
    from kernel import ask_records_more as more

    if project is not None and more.CARD_ID.search(q):
        return more.card(factory, project, persona, q)
    if project is not None and re.search(r"\b(?:waits?|waiting|needs?|decide|approve|propos\w*)\b", q, re.I):
        return own_cards(factory, project, persona, q)
    for pattern, handle in ACROSS:
        got = handle(factory, project, persona, q) if pattern.search(q) else None
        if got is not None:
            return got
    return None


def own_cards(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Rihmasto itself: the proposals to change it that wait, each with its choices."""
    from kernel import card_words
    from kernel.canon import Canon

    open_ = Canon(project).cards(state="open")
    if not open_:
        return _out("No proposal to change Rihmasto itself is open.", f"#/p/{project.pid}/inbox", "decide", ["inbox"])
    said = "; ".join(f"{c['id']} ({c['kind']}) {short(c['title'], 80)}: "
                     f"{card_words.choices(list(c.get('verdicts') or []))}" for c in open_[:4])
    return _out(f"Rihmasto itself has {len(open_)} open proposal(s): {said}. Health does not apply there: it runs no "
                f"pipeline of its own. Next: decide {open_[0]['id']} in its Inbox.", f"#/p/{project.pid}/inbox",
                "decide", ["inbox"])


def nothing(factory: Any, project: Any, persona: str, can: str) -> dict[str, Any]:
    """No record answers it across projects: said plainly, with what Rihma can answer and which project needs what."""
    lead = _again(factory, persona, "what should I do next?") if factory is not None else None
    where = (" " + str(lead["answer"])) if lead else ""
    nav = (lead or {}).get("navigate") or {"route": "#/projects", "control": None}
    return _out(f"I have no record that answers that directly. Across projects I can answer from the records: {can}."
                + where, nav.get("route") or "#/projects", nav.get("control")) | {"no_record": True}
