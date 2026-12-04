"""Ask Rihma about what runs by itself, by rule from the records (FR-AUM1, FB-0014): guide, don't describe.

The natural questions of the Automations area, answered from the same reads the page draws (no model):

- **what runs where**: "what runs where?", "what runs on the build server?", "what runs on Loans?",
  "is the scheduler running?": each place with what runs there and what is only read from it
  (kernel/automation_map.py), the places nothing runs, and what cannot be seen with its fix;
- **trace a run**: "trace AU-005-3", "why did AU-005 run?", "what did the last run of AU-003 change?": the run's
  steps in short (why it exists, what fired it, where, its outcome and verdict, the records it wrote, the next
  step; kernel/automation_trace.py), with Take me there to its trace;
- **what to automate**: "what should I automate?", "which projects are not covered?": the coverage across projects
  (kernel/automation_score.py) and the top suggestions ranked by evidence, each proposed as ``apply_fixes`` (set it
  up on every project it fits, signed once). Within one project, kernel/setup_chat.py answers with its ranked list;
- **did they run**: "did the automations miss a run?", "what ran overnight?": the run timeline's tally, the missed
  expected runs and the lanes that failed (kernel/automation_runs.py), and the next planned runs;
- **what runs next**: "what runs next?", "when does AU-011 run next?", "what is scheduled?": the next planned runs,
  soonest first (a scheduled automation's next slot, a scheduled check's last run plus its schedule);
- **CI over time**: "how has CI done?", "CI history of tests" (kernel/ci_history_chat.py);
- **audit or apply**: "only audit the automations on Loans", "let the automations apply on X": proposes
  ``set_automation_mode``, which the person confirms, signed.

``OPS`` adds that one operation. Anything else returns None and Ask Rihma answers as before.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.automation_links import links as links_of
from kernel.automation_links import said
from kernel.data_chat import _here, _out  # the same answer shape, and the project a question names

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "set_automation_mode": ("Audit only, or let the automations apply, on a project", "PUT",
                            "/api/projects/{pid}/automations/mode", ("mode",), ("mode",), "automations_mode"),
}
WHERE = re.compile(r"\b(what runs (where|on|in|at)|where (does|do|is) (\S+ ){0,6}(run|placed)|what (runs|is running) "
                   r"by itself|(is|are) the (scheduler|ticker)s? running|which machine runs|mikä ajaa missä|"
                   r"missä (\w+ )?(ajetaan|pyörii))", re.I)
LINKS = re.compile(r"\b(what (do|does) (\S+ ){0,4}(read|act on)|where (do|does) (\S+ ){0,4}(send|write|act)|"
                   r"what (do|does) (the )?automations? (touch|reach))\b", re.I)
LINK_TOPIC = re.compile(r"\b(automat\w*|workflows?|ci\b|hooks?|scheduled checks?|AU-\d{3,6})\b", re.I)
RUN_ID = re.compile(r"\b(AU-\d{3,6}-\d{1,7})\b")
AID = re.compile(r"\b(AU-\d{3,6})\b")
TRACE = re.compile(r"\b(trace|why did|what did|how did|where did|what (has|have) .{0,30} (done|changed)|last run of|"
                   r"jäljitä)\b", re.I)
WHAT_NEXT = re.compile(r"\b(what (should|could|can) (i|we) automate|what automations should|which projects? (are|is) "
                       r"not (covered|automated|watched|tested)|automation coverage|what (should|could) run by itself|"
                       r"set up (\w+ ){0,2}automations? (for|across) (all|every|my))", re.I)
MISSED = re.compile(r"\b(did (the )?automations? (miss|run|fail)|missed (a )?runs?|what ran (overnight|last night|"
                    r"today|this week)|which automations? failed)\b", re.I)
ABOUT = re.compile(r"\b(what (does|is)|why (is|isn.t|does|doesn.t)|is .{0,30} (waiting|stuck|running)|never runs?)\b",
                   re.I)
SCHED = re.compile(r"\b(scheduler|ticker)s?\b", re.I)
NEXT = re.compile(r"\b(what (runs|is running|will run|is going to run) next|when (does|will|is) .{0,40}(run|due) "
                  r"next|what(?: is|'s) (scheduled|planned|due)|next (planned|scheduled) runs?|scheduled to run)\b",
                  re.I)
AUDIT = re.compile(r"\b(only audit|audit only|just (audit|trace|watch)|dry.?run (every|all|the automations)|"
                   r"(let|allow) (the )?automations? (to )?(act|apply)|enforce and apply|stop (the )?automations? "
                   r"(from )?(acting|changing))\b", re.I)


# -- what runs where -----------------------------------------------------------------------------------------------

def _band_line(b: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> str:
    rows = [by_id[i] for i in b["items"] if i in by_id]
    kinds: dict[str, int] = {}
    for it in rows:
        kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
    from kernel.automation_map import KINDS

    said = ", ".join(f"{n} {KINDS[k]}{'s' if n != 1 else ''}" for k, n in kinds.items())
    states = [(sum(1 for it in rows if it["health"] == h), w) for h, w in HEALTH_WORDS]
    bad = ", ".join(f"{n} {w}" for n, w in states if n)    # each state named, never one lumped count (SW-automations-1)
    return f"{b['label']}: " + (said + (f" ({bad})" if bad else "") if rows else b["note"].rstrip("."))


HEALTH_WORDS = (("failing", "failing"), ("look", "needing a look"), ("not_measured", "not measured"))


def _bands_said(bands: list[dict[str, Any]], by_id: dict[str, dict[str, Any]], question: str) -> str:
    low = question.lower()
    named = [b for b in bands if b["kind"] in ("machine", "runner") and b["label"].lower() in low]
    shown = named or [b for b in bands if b["items"] or b["reads"]]
    text = "; ".join(_band_line(b, by_id) for b in shown[:5]) + "."
    unresolved = [b for b in bands if b["kind"] == "runner"] if not named else []
    return text + (f" Not placed yet: {unresolved[0]['note']}" if unresolved else "")


def _norm(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", text.lower()) + " "


def named_item(items: list[dict[str, Any]], question: str) -> dict[str, Any] | None:
    """The item a question names: by its id (AU-003), else by its own name ("the nightly gates workflow")."""
    m = AID.search(question)
    if m:
        return next((it for it in items if it["id"] == m.group(1)), None)
    q = _norm(question)
    found = [it for it in items if len(_norm(it["name"]).strip()) >= 5 and _norm(it["name"]) in q]
    return max(found, key=lambda it: len(it["name"]), default=None)


def item_said(it: dict[str, Any]) -> str:
    """One thing that runs by itself, in words: where, what starts it, how it stands and why it exists."""
    from kernel.automation_map import KINDS

    health = {"ok": "its last run was fine", "failing": "its last run failed", "not_measured": "its last run measured "
              "nothing", "waiting": "it waits for its first run", "paused": f"it is paused ({it.get('paused_why')})",
              "look": "it needs a look", "unknown": "nothing records its runs"}.get(it["health"], it["health"])
    text = (f"{it['name']} ({KINDS[it['kind']]}) runs on {it['runner']}; what starts it: {it['trigger']['words']}; "
            f"{health}.")
    if it.get("orphan"):
        text += " " + it["orphan"]
    if it.get("origin_said"):
        text += f" Why it exists: {it['origin_said']}."
    if it.get("cause"):
        text += f" Health: {it['cause'].get('title')}. {it['cause'].get('fix')}"
    return text


def _scheduler_said(factory: Any) -> str:
    from kernel import automation_trace

    run = automation_trace.latest(factory)
    if not run:
        return " No automation has run yet."
    try:
        t = automation_trace.trace(factory, run)
    except KeyError:
        return ""
    return (f" The last automation run was {run} at {str(t.get('at'))[:16].replace('T', ' ')} UTC; the This PC band "
            "on the page says whether the scheduler and the checks ticker run in this cockpit now.")


def map_answer(factory: Any, project: Any, question: str) -> dict[str, Any]:
    from kernel import automation_map as amap

    here = _here(factory, project, question)
    got = amap.items(factory, here)
    placed = amap.bands(factory, got)
    lines = {"links": links_of(factory, got, placed)}       # what is read and acted on (FR-AUM1-AC-16)
    it = named_item(got["items"], question)
    if it is not None:
        pid = it["projects"][0] if it["projects"] else None
        rw = said(lines, it["id"])
        return _out(item_said(it) + (f" It {rw}." if rw else ""),
                    f"#/p/{pid}/automations?item={it['id']}" if pid else f"#/automations?item={it['id']}",
                    "automations_open", [], pid)
    text = _bands_said(placed, {it["id"]: it for it in got["items"]}, question)
    if rw := said(lines):
        text = text.rstrip() + f" Together they {rw}."
    if SCHED.search(question):
        text += _scheduler_said(factory)
    if here is None:
        return _out(f"What runs by itself for your projects: {text.strip()}", "#/automations", "automations_open", [],
                    None)
    return _out(f"What runs by itself for {here.meta.get('title') or here.pid}: {text.strip()}",
                f"#/p/{here.pid}/automations", "automations_open", [], here.pid)


# -- trace a run ---------------------------------------------------------------------------------------------------

def _last_run(factory: Any, aid: str) -> str | None:
    """The last run to trace; "" when it ran but left no record here to trace, None when it never ran."""
    from kernel.automations_run import history

    runs = [r for r in history(factory, aid, limit=200) if r.get("kind") == "automation_ran"]
    if not runs:
        return None
    last = runs[-1]
    if last.get("run"):
        return str(last["run"])
    pid = last.get("project")
    if not pid:
        return ""        # it ran, with no record to trace: Health answers from the run itself
    rows = [r for r in factory.project(pid).ledger().of_kind("automation_ran")
            if r["event"]["payload"].get("id") == aid]
    return f"{pid}:L-{rows[-1]['seq']}" if rows else ""


def trace_answer(factory: Any, question: str) -> dict[str, Any] | None:
    from kernel import automation_trace

    m = RUN_ID.search(question)
    run = m.group(1) if m else None
    if run is None and (a := AID.search(question)):
        run = _last_run(factory, a.group(1))
        if run is None:
            return _out(f"{a.group(1)} has not run yet: it waits for its trigger. Take me there shows when it runs "
                        "next.", f"#/automations?item={a.group(1)}", "automations_open", [], None)
    if not run:
        return None
    try:
        t = automation_trace.trace(factory, run)
    except KeyError as exc:
        return _out(str(exc.args[0]), "#/automations", "automations_open", [], None)
    keep = [s["text"] for s in t["steps"] if s["icon"] in ("flag", "merge", "clock", "play", "layers", "server")]
    out = next((s["text"] for s in t["steps"] if s["text"].startswith("Outcome")), "")
    nxt = t["steps"][-1]["text"] if t["steps"] else ""
    text = f"{t['title']}, run {run}: " + "; ".join(keep[:4]) + f". {out}. Next: {nxt}."
    route = (f"#/p/{t['project']}/automations?run={run}" if t.get("project") else f"#/automations?run={run}")
    return _out(text, route, "automations_open", [], t.get("project"))


# -- what to automate ----------------------------------------------------------------------------------------------

def _proposals(factory: Any, rows: list[Any], persona: str) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    out = []
    for f in rows[:3]:
        p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [f.id], "projects": f.projects}, persona=persona,
                                   summary=f"{f.title}: {len(f.projects)} project(s)")
        if p:
            out.append(p)
    return out


def portfolio_answer(factory: Any, persona: str) -> dict[str, Any]:
    from kernel import automation_score, scorecard

    grid = scorecard.grid(factory, "automations", persona=persona)
    fixes = automation_score.provide(factory)
    gaps = {c["label"]: sum(1 for r in grid["rows"] if r["cells"][c["key"]]["state"] in ("suggested", "gap"))
            for c in grid["columns"]}
    worst = ", ".join(f"{k} on {n}" for k, n in sorted(gaps.items(), key=lambda kv: -kv[1])[:3] if n)
    top = "; ".join(f"{f.priority} {f.title} on {len(f.projects)} project(s), such as "
                    f"{f.evidence['said'].split('; ')[0]}" for f in fixes[:3])
    p1 = next((f for f in fixes if f.priority == "P1"), None)
    lead = (f"Top priority: {p1.title} on {len(p1.projects)} project(s): {p1.evidence['said'].split('; ')[0]}. "
            if p1 is not None else "")
    text = (f"{lead}Coverage: {grid['line']}." + (f" The biggest gaps: {worst}." if worst else "")
            + (f" Set up first: {top}. Each applies to every project it fits, signed once." if top else
               " Nothing more to suggest: what the projects call for is set up or was dismissed."))
    return _out(text, "#/automations", "fixes_apply", _proposals(factory, fixes, persona), None)


# -- did they run --------------------------------------------------------------------------------------------------

def _failed(lanes: list[dict[str, Any]]) -> list[str]:
    """What failed, by what ran: "Loans: Check tests (7)" across projects, an automation's lane in one."""
    out: dict[str, int] = {}
    for lane in lanes:
        for m in lane["marks"]:
            if m["outcome"] in ("failed", "refused"):
                what = (str(m.get("item") or m.get("label") or lane["label"]) if lane["kind"] == "project"
                        else lane["label"])
                key = f"{lane['label']}: {what}" if lane["kind"] == "project" else what
                out[key] = out.get(key, 0) + 1
    return [f"{k} ({n})" for k, n in sorted(out.items(), key=lambda kv: -kv[1])]


def runs_answer(factory: Any, project: Any, question: str) -> dict[str, Any]:
    from kernel import automation_runs

    here = _here(factory, project, question)
    r = automation_runs.runs(factory, here, days=7 if "week" in question.lower() else 2)
    bad = _failed(r["lanes"])
    missed = [lane for lane in r["lanes"] if lane.get("missed")]
    text = r["said"] + (f" Failed: {'; '.join(bad[:5])}." if bad else "") + (
        f" Missed an expected run: {', '.join(lane['label'] for lane in missed[:4])}." if missed else "")
    soon = [] if re.search(r"\bfail", question, re.I) else automation_runs.upcoming(r["lanes"], factory.clock.now())
    text += (" Next planned: " + ", ".join(f"{n['label']} {n['said']}" for n in soon) + ".") if soon else ""
    route = f"#/p/{here.pid}/automations" if here is not None else "#/automations"
    return _out(text + " Take me there opens the timeline; a mark opens its trace.", route, "automations_open", [],
                here.pid if here is not None else None)


def next_answer(factory: Any, project: Any, question: str) -> dict[str, Any]:
    """The next planned runs, soonest first (of the automation the question names, when it names one)."""
    from kernel import automation_runs

    here = _here(factory, project, question)
    r = automation_runs.runs(factory, here, days=2)
    lanes = r["lanes"]
    if (named := AID.search(question)) is not None:
        lanes = [lane for lane in lanes if lane.get("item") == named.group(1)
                 or str(lane["label"]).startswith(named.group(1))] or lanes
    soon = automation_runs.upcoming(lanes, factory.clock.now(), 5)
    route = f"#/p/{here.pid}/automations" if here is not None else "#/automations"
    if not soon:
        why = ("; ".join(f"{lane['label']}: {lane['waiting']}" for lane in lanes if lane.get("waiting"))[:300]
               or "nothing here runs on a schedule")
        return _out(f"Nothing is planned to run: {why}. Take me there shows what each waits for.", route,
                    "automations_open", [], here.pid if here is not None else None)
    text = "Next planned: " + ", ".join(f"{n['label']} {n['said']} ({n['at']})" for n in soon) + "."
    return _out(text + " Take me there shows each as a hollow diamond on the timeline.", route, "automations_open",
                [], here.pid if here is not None else None)


# -- audit or apply -----------------------------------------------------------------------------------------------

def audit_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    from kernel import assistant_ops, automation_mode

    here = _here(factory, project, question)
    if here is None:
        return None
    want = "apply" if re.search(r"\b(let|allow|apply|enforce)\b", question, re.I) and not re.search(
        r"\b(only audit|audit only)\b", question, re.I) else "audit"
    now = automation_mode.mode(here)
    title = here.meta.get("title") or here.pid
    if now == want:
        return _out(f"{title} is already {automation_mode.MODES[now].lower()}.", f"#/p/{here.pid}/automations",
                    "automations_mode", [], here.pid)
    p = assistant_ops.proposal(factory, "set_automation_mode", {"mode": want}, persona=persona, project=here,
                               summary=f"{title}: {automation_mode.MODES[want]}")
    return _out(f"{title}: now {automation_mode.MODES[now].lower()}. Confirm below to switch to: "
                f"{automation_mode.MODES[want].lower()}. Health's scheduled checks only read and keep running.",
                f"#/p/{here.pid}/automations", "automations_mode", [p] if p else [], here.pid)


def _asks_map(factory: Any, project: Any, q: str) -> bool:
    """What runs where, or what an automation/CI/hook reads or acts on (FR-AUM1-AC-16)."""
    if WHERE.search(q):
        return True
    if not LINKS.search(q):
        return False
    if LINK_TOPIC.search(q):
        return True
    from kernel import automation_map as amap

    got = amap.items(factory, _here(factory, project, q))
    return named_item(got["items"], q) is not None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """This area's answer to the question, or None when it is not this area's."""
    q = str(question or "")
    if AUDIT.search(q) and re.search(r"\bautomat", q, re.I):
        return audit_answer(factory, project, q, persona)
    from kernel import ci_history_chat

    if (ci := ci_history_chat.answer(factory, q, project, persona)) is not None:     # CI over time (FR-AUM1)
        return ci
    if NEXT.search(q):
        return next_answer(factory, project, q)
    if _asks_map(factory, project, q):
        return map_answer(factory, project, q)
    if (RUN_ID.search(q) or (AID.search(q) and TRACE.search(q))):
        return trace_answer(factory, q)
    if AID.search(q) and ABOUT.search(q):
        return map_answer(factory, project, q)
    if MISSED.search(q):
        return runs_answer(factory, project, q)
    if WHAT_NEXT.search(q) and _here(factory, project, q) is None:
        return portfolio_answer(factory, persona)
    return None


__all__ = ["OPS", "answer", "audit_answer", "map_answer", "next_answer", "portfolio_answer", "runs_answer",
           "trace_answer"]
