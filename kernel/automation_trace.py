"""One run traced: how, why and where it worked, and what it changed (FR-AUM1, FB-0014).

A run is named by its run id (``AU-003-12``: the automation and its run's number) or by its record
(``<project>:L-<seq>``, a check's run or an automation's run recorded before run ids). ``trace`` reads it back as
steps a person follows top to bottom, each with a link to its record:

1. **why it exists**: who set the automation up and from what (the suggestion accepted, the watch, the builder;
   kernel/automation_map.py ``origin``), and its versions; for a check, who enabled it and when;
2. **what fired it**: the schedule, the new commits (from one head to the next), the record it reacted to, or Run
   now and who asked; for a check, its schedule, a person, or the automation that ran it;
3. **guard and limits**: the guard that held, the runs per hour and quiet hours;
4. **acted as**: whose rights it ran with;
5. **where**: the machine that ran it (recorded since runs carry it) and what it read;
6. **outcome**: the outcome and the verdict; an action that said done while its tests never ran is flagged;
7. **what it changed**: the records it wrote, each linked to the ledger; a run recorded before run ids is given
   the records stamped while it ran, marked approximate;
8. **who was told**: the notices it sent, or that it has none;
9. **next step**: by rule: Health's cause and fix for a check or a test run that did not measure (Health owns the
   causes), Resume for a paused one, nothing for a clean run.

Reading only; the record itself is served as people see it (kernel/custody.py), without holdout details.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import automations as au
from kernel import run_events, run_output
from kernel.automation_runs import APPROX_S, RECORD_ID, RUN_ID, SAID, TONE, _when

NOTICES = ("automation_notice", "relay_sent", "signal_received", "change_submitted", "card_opened")


def _as(person: Any, persona: Any) -> str:
    """Who acted, in words: "Dana (Business owner)"."""
    from kernel.assistant_rules import PERSONA_LABEL

    return f"{person or 'someone'} ({PERSONA_LABEL.get(str(persona), str(persona or 'no persona').replace('_', ' '))})"


def _href(pid: str | None, seq: Any) -> str | None:
    if not pid or seq is None:
        return None
    return f"#/p/{pid}/ledger?seq={seq}"


def _step(icon: str, text: str, *, at: Any = None, href: str | None = None, tone: str | None = None,
          sid: str | None = None) -> dict[str, Any]:
    return {"icon": icon, "text": text, "at": at, "href": href, "tone": tone, "id": sid}


def _project_or_home(factory: Any, pid: str) -> Any:
    from kernel.learn import factory_project

    return factory_project(factory, create=False) if pid.startswith("_") else factory.project(pid)


def find(factory: Any, run: str) -> tuple[Any, dict[str, Any]]:
    """The ledger and the record of a run, by run id or record id; KeyError when no ledger has it."""
    from kernel.learn import factory_project

    m = RUN_ID.match(str(run))
    if m:
        homes = [factory_project(factory, create=False), *factory.projects()]
        for p in [h for h in homes if h is not None]:
            for r in p.ledger().of_kind("automation_ran"):
                if r["event"]["payload"].get("run") == run:
                    return p, r
        raise KeyError(f"the run {run} is not in the ledger (it may be older than the factory ledger's start)")
    m = RECORD_ID.match(str(run))
    if not m:
        raise KeyError(f"{run!r} is neither a run id (AU-003-12) nor a record (project:L-12)")
    p = _project_or_home(factory, m.group(1))
    seq = int(m.group(2))
    rec = next((r for r in p.ledger().records() if isinstance(r, dict) and r.get("seq") == seq), None) if p else None
    if rec is None:
        raise KeyError(f"the record {run} is not in the ledger")
    return p, rec


def _approx(project: Any, rec: dict[str, Any]) -> list[dict[str, Any]]:
    """For a run without a written range: the project's records stamped in the two minutes before it ended."""
    end = _when(rec["event"].get("at"))
    if end is None:
        return []
    start = end - dt.timedelta(seconds=APPROX_S)
    out = []
    for r in project.ledger().records():
        at = _when((r.get("event") or {}).get("at")) if isinstance(r, dict) else None
        if at is None or not start <= at <= end or r.get("seq", 0) >= rec.get("seq", 0):
            continue
        if str(r["event"].get("kind", "")).startswith("automation_"):
            continue
        if (ev := run_events.normalise(r, project.pid)) is not None:
            out.append(ev)
    return out[-30:]


def _changed(factory: Any, project: Any, rec: dict[str, Any], ev: dict[str, Any]) -> tuple[list[dict], bool]:
    """The records a run wrote, and whether that is approximate."""
    got = run_events.written(factory, ev)
    if got or (ev.get("refs") or {}).get("wrote") is not None:
        return got, False
    if ev["kind"] != "automation_ran" or project is None or project.pid.startswith("_"):
        return [], False
    return _approx(project, rec), True


def _fired(pl: dict[str, Any], a: dict[str, Any] | None, pid: str | None) -> dict[str, Any]:
    from kernel import automations_text as words

    trig = pl.get("trigger")
    if pl.get("requested_by"):
        return _step("play", f"What fired it: Run now, asked by {pl['requested_by']}")
    if trig == "repo":
        moved = (f" (from {str(pl['before'])[:8]} to {str(pl['head'])[:8]})" if pl.get("head") and pl.get("before")
                 else "")
        return _step("merge", f"What fired it: new commits in the project's repository{moved}")
    if trig == "schedule":
        return _step("clock", f"What fired it: its schedule, {words.when(a['trigger']) if a else 'a schedule'}")
    if pl.get("event"):
        return _step("layers", f"What fired it: the record {pl['event']} #{pl.get('event_seq')}",
                     href=_href(pid, pl.get("event_seq")))
    return _step("info", f"What fired it: {trig or 'not recorded'}")


def _outcome_step(ev: dict[str, Any], pl: dict[str, Any]) -> dict[str, Any]:
    from kernel.automation_map import clean

    out = ev.get("outcome") or "nothing"
    said, judged = str(pl.get("outcome") or SAID.get(out, out)).replace("_", " "), _judged(pl, out)
    text = f"Outcome: {said}" + (f", judged {judged}" if judged and judged != said else "") + (
        f". {clean(pl.get('detail') or pl.get('summary'))}" if pl.get("detail") or pl.get("summary") else "")
    if said == "done" and out != "ok":
        text += f" (said done, but it was judged {judged}: nothing was measured)"
    return _step("check-circle" if out == "ok" else "x-circle" if out == "failed" else "dashed", text,
                 at=ev.get("ended"), tone=TONE.get(out, "neutral"))


def _judged(pl: dict[str, Any], out: str) -> str:
    """The verdict a run recorded, in words; a check run Health reads by its cause says so, never "failed" for a
    setup gap or values to look at (SW-automations-1)."""
    judged = str(pl.get("verdict") or "").replace("_", " ")
    if not pl.get("outcome") and judged == "failed" and out != "failed":
        return "by its cause (the check recorded failed)"
    return judged


def _as_result(pl: dict[str, Any], out: str) -> dict[str, Any]:
    """A run's record as a check's result, for Health's causes: an automation's command action is a tests run."""
    kind = pl.get("kind") or ("tests" if pl.get("action") == "command" else pl.get("action") or "")
    return {"kind": kind, "verdict": pl.get("verdict") or ("failed" if out == "failed" else "not measured"),
            "summary": pl.get("summary") or pl.get("detail") or "", "cause": pl.get("cause"),
            "evidence": pl.get("evidence") or [], "judged": pl.get("judged")}


def _next_step(project: Any, pl: dict[str, Any], ev: dict[str, Any], a: dict[str, Any] | None) -> dict[str, Any]:
    """The next step, by rule: Health's cause and fix when it did not measure or failed, Resume when paused."""
    from kernel import health_causes as hc

    if a is not None and a.get("state") == "paused":
        return _step("pause", f"{a['id']} is paused ({a.get('paused_why')}): Resume it once the cause is fixed",
                     href=f"#/automations?item={a['id']}", tone="warning")
    out = ev.get("outcome")
    if out == "would":
        return _would_step(project, a)
    if out in ("ok", "nothing") or project is None or project.pid.startswith("_"):
        return _step("check", "Nothing to do: it ran as it should", tone="good")
    cause = hc.of(hc.classify(project, _as_result(pl, str(out))))
    if cause is None:
        return _step("info", "Read the outcome above; Ask Rihma about this run for what to do", tone="warning")
    return _step("hammer", f"{cause.title}: {cause.fix}", href=f"#/p/{project.pid}/checks",
                 tone="critical" if cause.realness == "real" else "nm")


def _would_step(project: Any, a: dict[str, Any] | None) -> dict[str, Any]:
    """Why a run only recorded what it would do, and how to let it act."""
    from kernel.automation_mode import audit_only

    if a is not None and a["limits"].get("dry_run"):
        return _step("eye", f"It changed nothing: {a['id']} is a dry run. Turn its dry run off in the builder to let "
                     "it act", href=f"#/automations?item={a['id']}", tone="info")
    if project is not None and audit_only(project.factory, project.pid):
        return _step("eye", "It changed nothing: this project is set to audit and trace only. Choose Enforce and apply "
                     "on its Automations tab to let the automations act", href=f"#/p/{project.pid}/automations",
                     tone="info")
    return _step("eye", "It only recorded what it would do (a dry run)", tone="info")


def _told(changed: list[dict[str, Any]], a: dict[str, Any] | None) -> dict[str, Any]:
    sent = [c for c in changed if c["kind"] in NOTICES]
    if sent:
        return _step("send", "Told: " + "; ".join(c["what"] for c in sent[:3]), tone="good")
    if a is not None and a.get("notify"):
        return _step("send", f"It notifies {a['notify']['subscription']} when it {a['notify']['when']}s; nothing was "
                     "sent for this run")
    return _step("send", "No one was told: it has no notice set (a failure reaches a person only on the page)",
                 tone="warning")


def _automation_steps(factory: Any, project: Any, ev: dict[str, Any], pl: dict[str, Any],
                      changed: list[dict], approx: bool) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    from kernel import automation_map as amap
    from kernel import automations_text as words

    pid = ev.get("project")
    try:
        a = au.get(factory, str(pl.get("id")))
    except KeyError:
        a = None
    vers = amap.versions(factory, a["id"]) if a else []
    why = (amap.origin_said(factory, amap.origin(factory, a)) + f"; version {a['version']} ({len(vers)} "
                                                                "recorded)") if a else \
        f"{pl.get('id')} was removed since"
    reads = (amap.project_items(project)["reads"] if project is not None and not project.pid.startswith("_") else [])
    where = (f"on {ev['machine']}" if ev.get("machine") else "on this computer (its machine was not recorded then)")
    where += ", by the automations scheduler" + (f"; it read {reads[0]['words']}" if reads else "")
    steps = [_step("flag", f"Why it exists: {why}", href=f"#/automations?item={pl.get('id')}"),
             _fired(pl, a, pid),
             _step("filter", "Guard: " + (words.guard(a["guard"]) + ", which held" if a and a.get("guard") else
                                         "none: it runs whenever its trigger fires")),
             _step("gauge", "Limits: " + (words.limits(a["limits"]) if a else "not known")),
             _step("user", f"Acted as {_as(pl.get('person'), pl.get('persona'))}, with their rights"),
             _step("server", f"Where: {where}"), _outcome_step(ev, pl),
             _step("layers", (f"Changed {len(changed)} record(s)" + (" (approximate: stamped while it ran)"
                                                                    if approx else "") + ": "
                              + ", ".join(sorted({c["kind"] for c in changed}))[:200]) if changed else
                   "Changed nothing in the ledger", href=_href(pid, changed[0]["seq"]) if changed else None),
             _told(changed, a), _next_step(project, pl, ev, a)]
    return steps, a


def _enabled_by(project: Any, key: str) -> dict[str, Any] | None:
    found = [r for r in project.ledger().of_kind("check_enabled") if r["event"]["payload"].get("check") == key]
    return found[-1] if found else None


def _check_why(project: Any, key: str, entry: dict[str, Any]) -> dict[str, Any]:
    en = _enabled_by(project, key)
    if en is None:
        return _step("flag", f"Why it exists: the {key} check is enabled on this project")
    every = f", every {entry['every']}" if entry.get("every") else ""
    return _step("flag", f"Why it exists: {en['event']['payload'].get('person')} enabled the {key} check on "
                 f"{str(en['event'].get('at'))[:10]}{every}", href=_href(project.pid, en.get("seq")))


def _check_steps(project: Any, ev: dict[str, Any], pl: dict[str, Any]) -> list[dict[str, Any]]:
    from kernel.checks import store as cstore

    key = str(pl.get("check"))
    entry = cstore.enabled(project).get(key) or {}
    via = str(pl.get("via") or "")
    fired = {"schedule": f"its schedule (every {entry.get('every') or '?'}), by the checks ticker",
             "person": f"{pl.get('person')} ran it", "cockpit": f"{pl.get('person')} ran it from the cockpit",
             "automation": "an automation ran it"}.get(via, f"{via} ran it" if via else "not recorded")
    row = next((r for r in cstore.results(project, key, 50) if r.get("at") == ev.get("ended")), {})
    evidence = "; ".join(str(x) for x in (row.get("evidence") or [])[:4])
    return [_check_why(project, key, entry), _step("clock", f"What fired it: {fired}"),
            _step("user", f"Acted as {_as(pl.get('person'), pl.get('persona'))}"),
            _step("server", f"Where: on {pl.get('machine') or 'this computer (not recorded then)'}"),
            _outcome_step(ev, pl),
            _step("layers", f"Wrote its result to checks/results.json and the record #{ev.get('seq')}",
                  href=_href(project.pid, ev.get("seq"))),
            *([_step("code", "Output: " + evidence[:400])] if evidence else []),
            _next_step(project, {**pl, **{k: row[k] for k in ("summary", "evidence", "cause", "judged") if k in row},
                                 "kind": pl.get("kind")}, ev, None)]


def trace(factory: Any, run: str) -> dict[str, Any]:
    """One run as steps, its record, what it wrote and what can be done next; KeyError for an unknown run."""
    from kernel import custody

    if str(run).startswith("ci:"):                     # a CI run Health read, kept in its history (FR-AUM1-AC-14)
        return __import__("kernel.ci_run_trace", fromlist=["trace"]).trace(factory, run)
    if ":hook:" in str(run):                            # a git hook, its runs inferred from the commits
        return __import__("kernel.hook_trace", fromlist=["trace"]).trace(factory, run)
    project, rec = find(factory, run)
    ev = run_events.normalise(rec, project.pid)
    if ev is None:
        raise KeyError(f"the record {run} could not be read")
    pl = rec["event"].get("payload") or {}
    target = factory.project(ev["project"]) if ev.get("project") else None
    if ev["kind"] == "automation_ran":
        changed, approx = _changed(factory, target, _record_in(target, rec), ev)
        steps, a = _automation_steps(factory, target, ev, pl, changed, approx)
        output = run_output.read(factory, pl.get("run"))     # what it printed, masked (kernel/run_output.py)
        if output:
            steps.insert(-1, _step("code", "Output: " + " | ".join(output["lines"][-12:])[:600]
                                   + (" (Open the full output below)" if len(output["lines"]) > 12 else "")))
        title = f"{pl.get('id')} {a['name'] if a else ''}".strip()
        actions = {"automation": pl.get("id") if a else None, "state": a.get("state") if a else None}
    elif ev["kind"] == "check_ran":
        output = None
        changed, approx, actions = [], False, {"check": pl.get("check")}
        steps, title = _check_steps(project, ev, pl), f"Check {pl.get('check')}"
    else:
        return _record_only(project, rec, ev, run)
    return {"run": run, "kind": ev["kind"], "title": title, "project": ev.get("project"),
            "project_title": _title(factory, ev.get("project")), "outcome": ev.get("outcome"),
            "said": SAID.get(str(ev.get("outcome")), str(ev.get("outcome") or "").replace("_", " ")),
            "tone": TONE.get(str(ev.get("outcome")), "neutral"), "at": ev.get("ended"), "started": ev.get("started"),
            "machine": ev.get("machine"), "steps": steps, "changed": changed[:40], "approximate": approx,
            "record": custody.ledger_record(rec), "ledger": project.pid, "seq": rec.get("seq"), "actions": actions,
            "output": output}


def _title(factory: Any, pid: Any) -> str | None:
    if not pid:
        return None
    try:
        return str(factory.project(str(pid)).meta.get("title") or pid)
    except KeyError:
        return str(pid)


def _who(who: Any) -> str:
    """Who acted on a record, in words: a person's name, Rihma's role, an agent or the system."""
    if not isinstance(who, dict):
        return str(who or "no one recorded")
    name = str(who.get("name") or who.get("kind") or "no one recorded")
    return (name + (f" ({who['persona']})" if who.get("persona") else "")
            + (f", as {who['role']}" if who.get("role") else ""))


def _record_only(project: Any, rec: dict[str, Any], ev: dict[str, Any], run: str) -> dict[str, Any]:
    """A record that is no run (one a run wrote): what it says, who it names, and the record itself, so each row a
    trace lists opens its record."""
    from kernel import custody

    steps = [_step("layers", str(ev.get("what") or ev["kind"]), at=ev.get("ended"),
                   href=_href(project.pid, rec.get("seq"))),
             _step("user", f"By {_who(ev.get('who'))}")]
    return {"run": run, "kind": "record", "title": str(ev["kind"]).replace("_", " "), "project": ev.get("project"),
            "project_title": _title(project.factory, ev.get("project") or project.pid), "outcome": None,
            "tone": "neutral", "at": ev.get("ended"), "started": ev.get("started"), "machine": ev.get("machine"),
            "steps": steps, "changed": [], "approximate": False, "record": custody.ledger_record(rec),
            "ledger": project.pid, "seq": rec.get("seq"), "actions": {}}


def latest(factory: Any) -> str | None:
    """The latest automation run's id (or its record's, for a run before run ids), or None when none ran."""
    from kernel.learn import factory_project

    home = factory_project(factory, create=False)
    runs = home.ledger().of_kind("automation_ran") if home is not None else []
    if not runs or home is None:
        return None
    pl = runs[-1]["event"].get("payload") or {}
    return str(pl["run"]) if pl.get("run") else f"{home.pid}:L-{runs[-1]['seq']}"


def _record_in(project: Any, rec: dict[str, Any]) -> dict[str, Any]:
    """The project's own copy of a run recorded in the factory's ledger too (its seq is the project's)."""
    if project is None:
        return rec
    pl = rec["event"].get("payload") or {}
    for r in reversed(project.ledger().of_kind("automation_ran")):
        p2 = r["event"].get("payload") or {}
        if p2.get("id") == pl.get("id") and r["event"].get("at") == rec["event"].get("at"):
            return r
    return rec


__all__ = ["find", "latest", "trace"]
