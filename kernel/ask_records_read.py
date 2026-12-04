"""The project answers of kernel/ask_records.py that read Health, the track, the cards and the assessment (FR-ASK1).

Each takes (factory, project, persona, question) and returns Ask Rihma's answer from the records the views read,
with its next step, or None to let the next topic try. Nothing is written.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from kernel.ask_state_more import _check_row, _out, _row_said
from kernel.govern_reads import title as _title
from kernel.say_join import persona as say_persona
from kernel.say_join import short


def _rows(project: Any) -> list[dict[str, Any]]:
    from kernel.checks import health as chealth

    return list(chealth.project_health(project)["checks"])


def secrets(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """The secret scan: its state, each hit as judged (real, needs a look, not secret) and the file to look at."""
    from kernel.checks import secret_hits as sh

    row = _check_row(project, "secrets")
    pid = project.pid
    if row is None:
        return _out(f"{_title(project)}'s secret scan is not turned on, so no secret is measured. Next: turn on its "
                    "Secret scan on Health (\"turn on the secret scan\").", f"#/p/{pid}/checks", "health_enable",
                    ["checks"])
    kept = sh.read(project)
    t = kept["tally"]
    look = [x for x in kept["files"] if x["realness"] in ("real", "look")]
    head = f"{_title(project)}: {_row_said(row, 'Secret scan')}"
    if t.get("total"):
        head += f". Its hits as judged: {sh.said(t)}"
    if look:
        names = ", ".join(f"{x['file']} ({x['said']})" for x in look[:3])
        step = f"Next: look at {names} on Health; mark it a test fixture or confirm it real."
    elif row["state"] == "passed" or (t.get("total") and not t.get("real") and not t.get("look")):
        step = "No hit may be real. Nothing needs you there."
    else:
        step = f"Next: {(row.get('cause') or {}).get('fix') or 'open its Explain on Health'}"
    return _out(f"{head}. {step}".replace("..", "."), f"#/p/{pid}/checks?explain=secrets", "health_run", ["checks"])


def not_measured(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """The checks that are not measured, each with why and its fix."""
    rows = [r for r in _rows(project) if r.get("state") in ("not measured", "not run yet")]
    if not rows:
        return _out(f"Every check that is on for {_title(project)} is measured. Health's suggested checks say what is "
                    "not turned on yet.", f"#/p/{project.pid}/checks", "health_run", ["checks"])
    said = "; ".join(f"{r['label']}: {(r.get('cause') or {}).get('title') or r['state']}" for r in rows[:5])
    fix = next(((r.get("cause") or {}).get("fix") for r in rows if (r.get("cause") or {}).get("fix")), None)
    return _out(f"Not measured on {_title(project)} ({len(rows)}): {said}." + (f" Next: {fix}" if fix else
                " Next: open each one's Explain on Health."), f"#/p/{project.pid}/checks", "health_run", ["checks"])


def _day(at: Any) -> str:
    return str(at or "")[:16].replace("T", " ")


def checks_ran(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """When each check last ran and with what verdict; how many ran today."""
    rows = _rows(project)
    if not rows:
        return _out(f"No check is on for {_title(project)}, so nothing ran. Next: turn on Health's suggested checks.",
                    f"#/p/{project.pid}/checks", "health_enable", ["checks"])
    today = factory.clock.now().astimezone(dt.UTC).date().isoformat()
    ran = [r for r in rows if str((r.get("last") or {}).get("at") or "").startswith(today)]
    named = [r for r in rows if re.search(_NAMES.get(r["check"], "$^"), q, re.I)]
    if named:      # "what did the last test run say?": that check's last run, with what it said
        return _one_ran(project, named[0])
    off = [k for k, w in _NAMES.items() if re.search(w, q, re.I) and k not in {r["check"] for r in rows}]
    if off:        # it names a check that is not on: no run of it is recorded, never the other checks' runs
        return _out(f"{_title(project)}'s {off[0]} check is not on, so no run of it is recorded. Next: turn it on on "
                    f"Health (\"turn on the {off[0]} check\").", f"#/p/{project.pid}/checks", "health_enable",
                    ["checks"])
    said = "; ".join(_ran_said(r) for r in rows[:6])
    return _out(f"{_title(project)}: {len(ran)} of {len(rows)} check(s) ran today. Last runs: {said}.",
                f"#/p/{project.pid}/checks", "health_run", ["checks"])


def _ran_said(r: dict[str, Any]) -> str:
    at = (r.get("last") or {}).get("at")
    return f"{r['label']} {r['state']}" + (f" at {_day(at)} UTC" if at else ", never run")


def _one_ran(project: Any, r: dict[str, Any]) -> dict[str, Any]:
    at = (r.get("last") or {}).get("at")
    return _out(f"{_title(project)}: {_row_said(r, r['label'])}" + (f", last run {_day(at)} UTC" if at else "")
                + ". Next: " + ("open its Explain on Health." if r["state"] != "passed" else "nothing needs you."),
                f"#/p/{project.pid}/checks?explain={r['check']}", "health_run", ["checks"])


# a check named in the words: its key's own words
_NAMES = {"tests": r"\btests?\b|\btest suite\b", "ci": r"\bci\b|\bgithub actions\b|\bpipeline\b",
          "secrets": r"\bsecret", "dependencies": r"\bdependenc|\bdeps\b"}


def _blocking_cards(project: Any) -> list[dict[str, Any]]:
    from kernel import track

    return list((track.blocking(project) or {}).get("cards") or [])


# A page's own control, for a next step that names only the page (Models setup: kernel/next_step.py _model_setup)
PAGE_CONTROLS = {"models": "models_set"}


def lead_route(project: Any, action: dict[str, Any]) -> tuple[str, str | None]:
    """Where a next step is done (its page, else its view in the project) and the control there."""
    page = action.get("page")
    if page:
        return f"#/{page}", action.get("control") or PAGE_CONTROLS.get(str(page))
    return f"#/p/{project.pid}/{action.get('view') or 'overview'}", action.get("control")


def blocking(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """What holds the work: the open cards that hold the run; else a refused run (said first) or what the project
    waits for, with its first step and that step's own place (FR-NXT1)."""
    from kernel.next_step import next_step
    from kernel.run_refusal import standing

    cards = _blocking_cards(project)
    nxt = next_step(project)
    waits = f" It waits for {nxt['waits_for']}." if nxt.get("waits_for") else ""
    lead = next((a for a in nxt.get("actions") or [] if a.get("label")), None)
    if not cards and lead is not None and lead.get("id") != "advance":
        route, control = lead_route(project, lead)
        refused = standing(project)
        said = (f"What holds {_title(project)}: {refused['said']}." if refused else
                f"Nothing blocks {_title(project)}: no open card holds its work.{waits}")
        return _out(f"{said} Next: {lead['label']}.", route, control, [str(lead.get("id"))])
    if not cards:
        return _out(f"Nothing blocks {_title(project)}: no open card holds its work.{waits}",
                    f"#/p/{project.pid}/overview", "next_step", ["next_step"])
    said = "; ".join(f"{c['card']} ({c.get('kind')}) {c.get('title')}" for c in cards[:3])
    return _out(f"What holds {_title(project)}: {said}.{waits} Next: decide {cards[0]['card']} in the Inbox.",
                f"#/p/{project.pid}/inbox", "decide", ["inbox"])


_FOR = {"compliance": "compliance", "operations": "operations", "ops": "operations", "developer": "developer",
        "developers": "developer", "product owner": "product_owner", "business owner": "business_owner", "it": "it"}
_NAMED = re.compile(r"\b(?:on|for) (compliance|operations|ops|developers?|product owner|business owner|it)\b(?! is\b)",
                    re.I)


def waiting(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """The open cards that wait on the asking persona (or the one the question names), then on others."""
    from kernel.assistant_snapshot import _waiting_cards

    named = _NAMED.search(q)
    who = _FOR.get(named.group(1).lower(), persona) if named else persona
    cards = _waiting_cards(factory, [project], who)
    cards = [c for c in cards if c["project"] == project.pid]
    mine, others = [c for c in cards if c["yours"]], [c for c in cards if not c["yours"]]
    as_ = say_persona(who)
    if mine:
        said = "; ".join(f"{c['card']} ({c['kind']}) {c['title']}" for c in mine[:4])
        return _out(f"{len(mine)} card(s) on {_title(project)} wait on you as {as_}: {said}. Next: decide "
                    f"{mine[0]['card']} in the Inbox.", f"#/p/{project.pid}/inbox", "decide", ["inbox"])
    rest = ("; ".join(f"{c['card']} ({c['kind']}, for {_deciders(c)})" for c in others[:3]))
    return _out(f"Nothing on {_title(project)} waits on you as {as_}."
                + (f" {len(others)} card(s) wait on others: {rest}." if others else " No card is open.")
                + " Next: " + _next_label(project), f"#/p/{project.pid}/overview", "next_step", ["next_step"])


def _deciders(c: dict[str, Any]) -> str:
    d = c.get("deciders")
    return d if isinstance(d, str) else " or ".join(say_persona(x) for x in d or []) or "a person"


def _next_label(project: Any) -> str:
    from kernel.next_step import next_step

    acts = [a for a in next_step(project).get("actions") or [] if a.get("label")]
    return (acts[0]["label"] + ".") if acts else "nothing waits; its Overview says what Rihma does meanwhile."


_STATE = {"on_track": "on track", "at_risk": "at risk", "off_track": "off track", "not_measured": "not measured"}


def risks(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Its risks from the records: the track's reasons, failing checks, open incidents and security findings."""
    from kernel import ask_health_line, track

    t = track.track(project)
    why = [str(r.get("why")) for r in t.get("reasons") or [] if r.get("why")]
    parts = [f"{_title(project)} is {_STATE.get(t.get('state', ''), t.get('state'))}"
             + (f": {'; '.join(why[:3])}" if why else "") + "."]
    health = ask_health_line.said(project)
    if health:
        parts.append(health)
    parts.append("Next: " + _next_label(project))
    return _out(" ".join(parts), f"#/p/{project.pid}/track", "track_pill", ["track"])


def findings(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """Open findings: the assessment's and the project's own findings file's."""
    from kernel import native_guide
    from kernel.assistant_live import open_findings

    own = native_guide.health_findings(project)
    if re.search(r"\bown\b|\bfindings file\b|\bissues file\b", q, re.I) and own.get("applies"):
        top = "; ".join(f"{f['id']} ({f['severity']}) {f['title']}" for f in own["findings"][:4])
        return _out(f"{_title(project)}'s own findings file holds {own.get('open', 0)} open finding(s)"
                    + (f": {top}" if top else "") + ". Next: open the first on Health, under its own findings.",
                    f"#/p/{project.pid}/checks", "evals_own_findings", ["checks"])
    every = open_findings(project)
    extra = (f" Its own findings file holds {own.get('open', 0)} more." if own.get("applies") else "")
    if not every:
        return _out(f"No assessment of {_title(project)} has open findings.{extra} Next: \"run the assessment\".",
                    f"#/p/{project.pid}/assessment", "assessment", ["assessment"])
    top = "; ".join(f"{f['id']} ({f['severity']}) {f.get('said') or f['title']}" for f in every[:4])   # what fails
    return _out(f"{len(every)} open finding(s) on {_title(project)}'s assessment, most severe first: {top}.{extra} "
                "Next: open the first on Assessment.", f"#/p/{project.pid}/assessment", "assessment",
                ["assessment"])


def questions(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel.canon import Canon

    asked = Canon(project).questions()
    open_ = [x for x in asked if x.get("status") == "open"]
    first = f" First open: {open_[0]['id']} {short(open_[0].get('text'), 100)}. Next: answer it." if open_ else ""
    return _out(f"{_title(project)}'s questions: {len(asked) - len(open_)} answered, {len(open_)} open.{first}",
                f"#/p/{project.pid}/questions", "answer" if open_ else None, ["questions"])


def tasks(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Its tasks: done, left and escalated, from the track; no date is promised that the records do not hold."""
    from kernel import track

    f = track.tasks(project)
    if not f.get("measured") or not f.get("total"):
        return _out(f"{_title(project)} has no contract tasks Rihmasto builds, so done and left are not measured: "
                    "its Board shows the work its own repository holds.", f"#/p/{project.pid}/board", "dev_filters",
                    ["board"])
    esc = f", {f['escalated']} escalated" if f.get("escalated") else ""
    when = (" Rihmasto promises no date: the Track view says whether it keeps to its plan."
            if re.search(r"\bwhen\b", q, re.I) else "")
    return _out(f"{_title(project)}: {f.get('done', 0)} of {f['total']} task(s) done, {f.get('left', 0)} left{esc}."
                f"{when} Next: " + _next_label(project), f"#/p/{project.pid}/tasks", None, ["tasks"])


def _criteria_said(project: Any) -> str:
    """The contract's criteria by evidence state ("19 not measured, 2 claimed"), or "" without a contract."""
    from kernel.status import evidence as rows

    counts: dict[str, int] = {}
    if project.path("contract.json").exists():
        for e in rows(project):
            counts[e["state"]] = counts.get(e["state"], 0) + 1
    return ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in sorted(counts.items(), key=lambda x: -x[1]))


def compliance(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Compliance: the evidence's states, the assessment's compliance findings and the open incidents."""
    from kernel import incidents as inc
    from kernel.assistant_live import open_findings

    said = _criteria_said(project)
    found = [f for f in open_findings(project) if re.search(r"complian", str(f.get("perspective")), re.I)]
    open_inc = [i for i in inc.incidents(factory, pid=project.pid) if i["state"] not in inc.DONE]
    parts = [f"{_title(project)}'s criteria: {said}." if said else
             f"{_title(project)} has no contract of Rihmasto's, so no criterion is attested."]
    if found:
        parts.append("Compliance findings open: " + "; ".join(f"{f['id']} ({f['severity']}) "
                                                            f"{f.get('said') or f['title']}" for f in found[:3]) + ".")
    if open_inc:
        parts.append(f"{len(open_inc)} incident(s) open, first {open_inc[0]['id']}.")
    parts.append("Next: " + ("open the first finding on Assessment." if found else
                             "the Evidence view exports the pack." if said else "\"run the assessment\"."))
    return _out(" ".join(parts), f"#/p/{project.pid}/{'assessment' if found else 'evidence'}",
                "assessment" if found else "export_evidence", ["evidence"])


def changes(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """The open change cards and what each asks."""
    from kernel import card_words
    from kernel.canon import Canon

    open_ = Canon(project).cards(state="open", kind="change")
    if not open_:
        return _out(f"No change is open on {_title(project)}. Next: Report a change or a defect, or work on it in "
                    "your own terminal.", f"#/p/{project.pid}/changes", "file_change", ["changes"])
    said = "; ".join(f"{c['id']}: {card_words.plain(c, project)}" for c in open_[:3])
    return _out(f"{len(open_)} change(s) open on {_title(project)}: {said}. Next: decide {open_[0]['id']} in the "
                "Inbox.", f"#/p/{project.pid}/inbox", "decide", ["inbox"])


def _round_said(r: dict[str, Any]) -> str:
    """One gate round: its verdict and the signals that failed."""
    g = r.get("gate") or {}
    bad = [s["name"] for s in g.get("signals") or [] if s.get("verdict") == "failed"]
    return f"round {r.get('round')} {g.get('verdict')}" + (f" ({', '.join(bad)} failed)" if bad else "")


def task(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """A task named by its id: its state, each gate round's verdict and the signals that failed, and its card."""
    from kernel import card_words

    tid = re.search(r"\bT-\d{3,6}\b", q, re.I)
    state = (project.read("tasks.json", {}) or {}).get(tid.group(0).upper()) if tid else None
    if not tid or not isinstance(state, dict):
        return None
    name = card_words._task_title(project, tid.group(0).upper())
    rounds = [_round_said(r) for r in state.get("rounds") or []]
    card = state.get("card")
    tail = (f" It is escalated as {card}: decide it (retry it, accept it as it is, or stop it)." if card and
            state.get("status") == "escalated" else "")
    return _out(f"{tid.group(0).upper()}" + (f" '{name}'" if name else "") + f" is {state.get('status')}"
                + (f": {'; '.join(rounds)}." if rounds else ".") + tail,
                f"#/p/{project.pid}/inbox" if tail else f"#/p/{project.pid}/tasks", "decide" if tail else None,
                ["tasks"])


def deciders(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Who decides the open cards, by kind: the personas each kind (or the card itself) names."""
    from kernel.canon import Canon, deciders_of

    by: dict[str, set[str]] = {}
    for c in Canon(project).cards(state="open"):
        by.setdefault(c["kind"], set()).update(deciders_of(c))
    if not by:
        return _out(f"No card is open on {_title(project)}, so nothing waits for a decider.",
                    f"#/p/{project.pid}/inbox", "decide", ["inbox"])
    said = "; ".join(f"{k}: {' or '.join(sorted(p.replace('_', ' ') for p in v))}" for k, v in by.items())
    return _out(f"Who decides on {_title(project)}, by kind of card: {said}. Each card says who may decide it.",
                f"#/p/{project.pid}/inbox", "decide", ["inbox"])


def many_cards(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """How many cards are open and why: grouped by what they ask, with the way to settle many at once."""
    from kernel.canon import Canon

    open_ = Canon(project).cards(state="open")
    groups: dict[str, int] = {}
    for c in open_:
        alike = re.sub(r"[0-9a-f]{7,}|\d+", "#", c["title"])[:60]      # its ids and numbers aside
        key = f"{c['kind']}: {alike}"
        groups[key] = groups.get(key, 0) + 1
    said = "; ".join(f"{n} {k}" for k, n in sorted(groups.items(), key=lambda x: -x[1])[:4])
    return _out(f"{len(open_)} card(s) are open on {_title(project)}" + (f": {said}" if said else "")
                + ". Next: Decide what matters ranks them, and a batch settles the ones alike at once.",
                f"#/p/{project.pid}/triage", None, ["triage"])
