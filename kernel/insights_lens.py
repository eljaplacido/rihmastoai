"""Insights per persona (FR-INS2; FB-0017, FB-0022, FB-0014): what each persona wants to know, answered from the
records, each answer with its impact and the one action that moves the needle most.

The owner (FB-0017): each persona should see what is actionable for them, not seven tabs of figures. A **lens** is
the questions one persona asks, three to five, each answered by rule from what the other areas already keep:

- **Business owner**: which projects are at risk and why; what waits on me; what the AI costs; the one thing that
  moves the needle most;
- **Developer**: what really fails in the build and tests; which code areas change most and carry findings; what
  infrastructure the code depends on; the one thing to fix first;
- **IT and admin**: what runs where and whether it is checked; what cannot be measured and why; whether the secret-scan
  hits are real (Health's judgement) and the other security findings; the one thing to set up first;
- **Tester**: what to play-test (a game) or try now; what is still open from earlier tests, players and the contract;
  which build is under test and whether it is green;
- **AI architect**: where the tokens go and how much runs locally; whether every coding agent hears a nudge; the one
  thing to set up first.

The other personas read the lens closest to theirs (``LENS_OF``). Every answer is ``{id, question, answer, impact,
state, figure, rows, action, ask}``: ``state`` is the scorecard's vocabulary (kernel/scorecard.py), every row links
to its record, ``action`` is a fix Rihma applies on one confirmation (kernel/fixes.py), a link to where it is done,
or the play-test record, and ``ask`` is the line Ask Rihma answers it with. Under the questions the lens carries
"Now vs should": the scorecard's aggregate across every area (``grid``), the persona's columns first, and per area
how many projects stand where (``areas``), each to its own matrix. Reading only.
"""

from __future__ import annotations

from functools import cached_property
from typing import Any

from kernel import insights_facts as facts
from kernel import insights_infra as infra
from kernel import kept_answers
from kernel import scorecard
from kernel.work_structures import plural

LENSES: dict[str, dict[str, Any]] = {
    "business_owner": {"title": "Business owner", "asks": ("risk", "waiting", "cost", "needle")},
    "developer": {"title": "Developer", "asks": ("failing", "churn", "infra", "needle")},
    "it": {"title": "IT and admin", "asks": ("infra", "cannot_measure", "security", "needle")},
    "end_user": {"title": "Tester", "asks": ("play", "open_issues", "build")},
    "ai_architect": {"title": "AI architect", "asks": ("tokens", "reach", "cost", "needle")},
}
LENS_OF = {"product_owner": "business_owner", "concept_evaluator": "business_owner", "stakeholder": "business_owner",
           "operations": "it", "compliance": "it"}
NEEDLE_AREAS = {"business_owner": None, "developer": ("health", "status", "insights", "swarm"),
                "it": ("insights", "health", "data"), "ai_architect": ("swarm", "graph", "data")}
AREA_PAGES = {"health": "#/health", "swarm": "#/agents", "data": "#/data", "graph": "#/graph", "status": "#/projects",
              "insights": "#/insights", "automations": "#/automations", "signals": "#/square"}
MAX_ROWS = 8
PROBLEMS = scorecard.PROBLEMS


def lens_of(persona: str | None) -> str:
    """The lens a persona reads: its own, or the closest one."""
    p = str(persona or "business_owner")
    return p if p in LENSES else LENS_OF.get(p, "business_owner")


class Ctx:
    """One lens read: the factory (the projects this person may see), the project when scoped, the persona."""

    def __init__(self, factory: Any, project: Any, persona: str) -> None:
        self.factory, self.project, self.persona = factory, project, persona
        self.pid = project.pid if project is not None else None

    @cached_property
    def projects(self) -> list[Any]:
        if self.project is not None:
            return [self.project]
        return [p for p in self.factory.projects() if not p.pid.startswith("_")]

    @cached_property
    def grid(self) -> dict[str, Any]:
        return scorecard.recent(self.factory, project=self.pid, persona=self.persona)

    @cached_property
    def fixes(self) -> list[dict[str, Any]]:
        from kernel import fixes_hub

        return fixes_hub.suggest(self.factory, self.project)

    def title(self, pid: str) -> str:
        p = next((x for x in self.projects if x.pid == pid), None)
        return str((p.meta.get("title") if p is not None else None) or pid)


def _q(qid: str, question: str, answer: str, *, state: str = "ok", impact: str = "", figure: Any = None,
       rows: Any = (), action: dict[str, Any] | None = None, ask: str | None = None) -> dict[str, Any]:
    return {"id": qid, "question": question, "answer": answer, "state": state, "impact": impact, "figure": figure,
            "rows": list(rows)[:MAX_ROWS], "action": action, "ask": ask or question}


def _row(label: str, value: Any, *, state: str = "ok", why: str = "", href: str | None = None,
         project: str | None = None, **more: Any) -> dict[str, Any]:
    return {"label": label, "value": value, "state": state, "why": str(why or "")[:300], "href": href,
            "project": project} | more


def _fix_action(fix: dict[str, Any] | None) -> dict[str, Any] | None:
    if not fix:
        return None
    return {"kind": "fix", "label": fix["title"], "fix": fix}


def _link(href: str, label: str) -> dict[str, Any]:
    return {"kind": "link", "href": href, "label": label}


def first_fix(ctx: Ctx, areas: Any = None, pid: str | None = None) -> dict[str, Any] | None:
    """The highest-ranked fix of these areas (any, with none), on this project when given."""
    return next((f for f in ctx.fixes if (areas is None or f["area"] in areas) and (pid is None or pid in
                                                                                   f["projects"])), None)


# -- the business owner ---------------------------------------------------------------------------------------------

def _worst_cell(row: dict[str, Any], columns: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    cols = sorted(columns, key=lambda c: scorecard.RANK[row["cells"][c["key"]]["state"]])
    return cols[0], row["cells"][cols[0]["key"]]


def _said(cell: dict[str, Any]) -> str:
    """A cell in words: 'failing (1 of 4)'."""
    word = scorecard.STATES[cell["state"]]["word"]
    return word if cell["label"] in (word, "") else f"{word} ({cell['label']})"


PROBLEM_WORDS = {"failing": "failing", "look": "needing a look", "not_measured": "not measured", "gap": "missing"}


def line(grid: dict[str, Any]) -> str:
    """How the projects stand, counted over the projects only (Rihmasto's own records are not a project)."""
    return scorecard.line([r for r in grid["rows"] if not r["own"]])


def _areas_said(row: dict[str, Any], columns: list[dict[str, Any]]) -> str:
    """One project's areas by state: '1 failing, 4 needing a look of its 6 areas'."""
    counts = {s: sum(1 for c in columns if row["cells"][c["key"]]["state"] == s) for s in PROBLEM_WORDS}
    said = ", ".join(f"{n} {PROBLEM_WORDS[s]}" for s, n in counts.items() if n)
    return f"{said} of its {len(columns)} areas" if said else f"all {len(columns)} areas as they should be"


def q_risk(ctx: Ctx) -> dict[str, Any]:
    grid = ctx.grid
    rows = [r for r in grid["rows"] if not r["own"]]
    if not rows:
        return _q("risk", "Which projects are at risk, and why?", "No project to compare yet.", state="na")
    if ctx.project is not None:
        cols = sorted((c for c in grid["columns"] if rows[0]["cells"][c["key"]]["state"] in PROBLEMS),
                      key=lambda c: scorecard.RANK[rows[0]["cells"][c["key"]]["state"]])
        out = [_row(c["label"], _said(rows[0]["cells"][c["key"]]), state=rows[0]["cells"][c["key"]]["state"],
                    why=rows[0]["cells"][c["key"]]["why"], href=rows[0]["cells"][c["key"]]["evidence_href"],
                    project=ctx.pid, area=c["key"]) for c in cols]
        said = (f"{len(cols)} of {len(grid['columns'])} areas need something: first {cols[0]['label']} "
                f"({out[0]['value']})." if cols else "Every area measured here is as it should be.")
        return _q("risk", "Which areas need something here, and why?", said, state=rows[0]["worst"],
                  impact=_areas_said(rows[0], grid["columns"]), figure={"value": len(cols), "of": len(grid["columns"])}, rows=out,
                  action=_fix_action(first_fix(ctx)))
    bad = [r for r in rows if r["worst"] in PROBLEMS]
    out = []
    for r in bad:
        col, cell = _worst_cell(r, grid["columns"])
        out.append(_row(r["title"], f"{col['label']}: {_said(cell)}", state=r["worst"], why=cell["why"],
                        href=f"#/p/{r['project']}/insights", project=r["project"], area=col["key"]))
    said = (f"{len(bad)} of {len(rows)} projects need something. First: {out[0]['label']}, {out[0]['value']}."
            if bad else "Every project measured is as it should be.")
    return _q("risk", "Which projects are at risk, and why?", said, state=bad[0]["worst"] if bad else "ok",
              impact=line(grid), figure={"value": len(bad), "of": len(rows)}, rows=out,
              action=_fix_action(first_fix(ctx)))


def q_waiting(ctx: Ctx) -> dict[str, Any]:
    from kernel import triage_all

    got = triage_all.across(ctx.factory, ctx.persona)
    blocking = [b for b in got["blocking"] if ctx.pid is None or b["project"] == ctx.pid]
    total = got["total"] if ctx.pid is None else next((p["total"] for p in got["projects"]
                                                       if p["project"] == ctx.pid), 0)
    rows = [_row(f"{b['project_title']} {b['card']}", b["why"], state="look", why=b["title"],
                 href=f"#/p/{b['project']}/inbox", project=b["project"]) for b in blocking]
    said = got["said"] if ctx.pid is None else (
        f"{plural(total, 'decision')} open here, {len(blocking)} blocking work"
        + (f": first {rows[0]['label']}, {rows[0]['value']}."
                                                                        if rows else "."))
    return _q("waiting", "What is waiting on me, and what does it hold up?", said if total else
              "Nothing waits on you.", state="look" if blocking else "ok",
              impact=f"{plural(len(blocking), 'decision')} blocking work until someone decides" if blocking else "",
              figure={"value": total, "unit": "open"}, rows=rows,
              action=_link("#/decide", "Decide what blocks work") if total else None)


def q_cost(ctx: Ctx) -> dict[str, Any]:
    u = facts.usage(ctx.factory, ctx.pid)
    ask = "What does the AI cost, and on which project?"
    if not u["measured"]:
        return _q("cost", ask, "No model ran through Rihmasto in the last 30 days: there is nothing to cost.",
                  state="na")
    ops = f"#/p/{ctx.pid}/agentops" if ctx.pid else "#/agentops"
    rows = [_row(r["label"], f"{int(r['value']):,} tokens", href=r.get("href") or ops) for r in u["by_project"]] or \
        [_row(f"Model {r['label']}", f"{int(r['value']):,} tokens", href=ops) for r in u["by_model"]]
    tokens = (u["tokens"] or {}).get("display")
    if u["cost_known"]:
        return _q("cost", ask, f"{u['cost'].get('display')} for {tokens} in the last 30 days.", rows=rows,
                  figure={"value": u["cost"].get("display")}, impact=(u["local"] or {}).get("line") or "")
    return _q("cost", ask, f"At least {u['priced']} for {tokens} in the last 30 days; "
              f"{plural(u['unpriced'], 'run')} with no "
              "price, so the whole bill is not known.", state="not_measured", rows=rows,
              impact="a cost with runs unpriced is a floor, not the bill", figure={"value": u["priced"], "floor": True},
              action=_link("#/models", f"Set the price of the models behind {plural(u['unpriced'], 'run')}"))


def _plain(fix: dict[str, Any]) -> str:
    """A fix's impact in plain words, without its priority code: 'a gap that hides one, on 3 projects'."""
    said = fix.get("priority_said") or fix.get("impact") or ""
    return f"{said}, on {plural(len(fix.get('projects') or []), 'project')}" if fix.get("priority_said") else said


def q_needle(ctx: Ctx) -> dict[str, Any]:
    areas = NEEDLE_AREAS.get(lens_of(ctx.persona))
    fix = first_fix(ctx, areas) or first_fix(ctx)
    ask = "What one thing moves the needle most?"
    if fix is None:
        return _q("needle", ask, "Rihma has nothing to suggest: every fix it knows is applied.", state="ok")
    ev = fix.get("evidence") or {}
    shown = [x for x in ctx.fixes if areas is None or x["area"] in areas][:5]   # numbered as shown: 1, 2, 3
    rows = [_row(f"{n}. {x['title']}", _plain(x), state="look" if x["priority"] == "P1" else "gap",
                 why=(x.get("evidence") or {}).get("said"), href=(x.get("evidence") or {}).get("href"), fix=x["id"])
            for n, x in enumerate(shown, 1)]
    return _q("needle", ask, f"{fix['title']}: {ev.get('said') or fix['impact']}", state="suggested",
              impact=_plain(fix), rows=rows, action=_fix_action(fix), figure={"value": len(ctx.fixes),
                                                                                "unit": "fixes"})


# -- the developer and IT -------------------------------------------------------------------------------------------

def _health(ctx: Ctx, states: tuple[str, ...]) -> list[dict[str, Any]]:
    out = []
    for p in ctx.projects:
        for r in facts.health_rows(p):
            if r["state"] in states:
                out.append(_row(f"{ctx.title(p.pid)}: {r['kind']}", r["cause"] or r["state"], state=r["state"],
                                why=f"{r['said']} {('Fix: ' + r['fix_said']) if r['fix_said'] else ''}".strip(),
                                href=r["href"], project=p.pid, check=r["check"]))
    return out


def q_failing(ctx: Ctx) -> dict[str, Any]:
    rows = _health(ctx, ("failing", "look"))
    real = sum(1 for r in rows if r["state"] == "failing")
    ask = "What really fails in the build and tests now?"
    if not rows:
        nm = len(_health(ctx, ("not_measured",)))
        return _q("failing", ask, "Nothing is really failing"
                  + (f"; {plural(nm, 'check')} cannot measure yet (IT's lens says "
                                                                  "why)." if nm else "."), state="ok" if not nm else
                  "not_measured", action=_fix_action(first_fix(ctx, ("health",))))
    return _q("failing", ask, f"{plural(real, 'real failure')} and {len(rows) - real} to look at. "
              f"First: {rows[0]['label']}, "
              f"{rows[0]['value']}.", state=rows[0]["state"], rows=rows,
              impact="a real failure blocks every change behind it", figure={"value": real, "unit": "real"},
              action=_fix_action(fix_for_check(ctx, rows[0]["project"], rows[0]["check"])) or
              _link(rows[0]["href"], "Explain it, and hand it to a coding agent"))


def fix_for_check(ctx: Ctx, pid: str | None, check: str | None) -> dict[str, Any] | None:
    """Health's fix that acts on this check of the project (the runner's mapping acts on the tests), or None."""
    kind = str(check or "").split(":")[0]
    for f in ctx.fixes:
        target = (f.get("args") or {}).get(pid or "", {}).get("check") or ("tests" if f["op"] == "map_runner" else None)
        if f["area"] == "health" and pid in f["projects"] and target in (check, kind):
            return f
    return None


def _area_rows(pid: str, c: dict[str, Any]) -> list[dict[str, Any]]:
    """One project's code areas that changed, each with the findings inside it."""
    out = []
    for a in c["rows"]:
        found = f"; {plural(a['findings'], 'finding')}, first: {a['top']}" if a["findings"] else ""
        out.append(_row(a["area"], f"{a['commits']} commits", state="look" if a["findings"] else "ok",
                        why=f"{a['files']} files changed in 30 days{found}", href=c["href"], project=pid))
    return out


def _churn_rows(ctx: Ctx) -> tuple[list[dict[str, Any]], list[str], int]:
    rows, unread, total = [], [], 0
    for p in ctx.projects:
        c = facts.churn(p)
        total += c["commits"] if c["measured"] else 0
        if not c["measured"]:
            unread.append(p.pid)
        elif ctx.project is not None:
            rows += _area_rows(p.pid, c)
        elif c["commits"]:
            top = c["rows"][0]
            rows.append(_row(ctx.title(p.pid), f"{c['commits']} commits", why=f"most in {top['area']} "
                             f"({top['commits']})", href=f"#/p/{p.pid}/insights?lens=developer", project=p.pid))
    rows.sort(key=lambda r: -int(str(r["value"]).split()[0]))
    return rows, unread, total


def q_churn(ctx: Ctx) -> dict[str, Any]:
    ask = "Which code areas change most, and which carry findings?"
    rows, unread, total = _churn_rows(ctx)
    fix = next((f for f in ctx.fixes if "areas" in f["id"] and (ctx.pid is None or ctx.pid in f["projects"])), None)
    if not rows:
        said = ("Its code was not read by area yet: Rihma reads it on one confirmation." if fix else
                "Its code was not read by area yet, and Rihma has no copy of its code to read: connect its code "
                "under Data and context first.")
        return _q("churn", ask, said if unread else "No code changed in the last 30 days.",
                  state="not_measured" if unread else "ok", action=_fix_action(fix))
    return _q("churn", ask, f"Most change: {rows[0]['label']}, {rows[0]['value']} in 30 days ({rows[0]['why']}).",
              rows=rows, impact="a finding in an area that changes often costs the most",
              action=_fix_action(fix) or _link(rows[0]["href"] or "#/projects", "Open its code areas"),
              figure={"value": total, "unit": "commits"})     # each commit once, not once per area (FR-SWO1)


CHECKED_SAID = {"checked": "checked", "unchecked": "nothing checks it", "na": "notes only"}
CHECKED_STATE = {"checked": "ok", "unchecked": "gap", "na": "na"}


def _part_row(pid: str, c: dict[str, Any]) -> dict[str, Any]:
    """One part a project's files say it runs, as a lens row: checked or not, where, and what to look at."""
    stub = f"placeholder at {c['stub']['path']}:{c['stub']['line']}" if c["stub"] else None
    found = c["findings"][0]["title"] if c["findings"] else None
    why = "; ".join(x for x in (c.get("provider"), ", ".join(c["environments"]), stub, found) if x)
    state = "look" if stub or found else CHECKED_STATE[c["checked"]["state"]]
    value = ("on, not measuring yet" if c["checked"]["state"] == "unchecked" and c["checked"].get("on") else
             CHECKED_SAID[c["checked"]["state"]])
    return _row(c["label"], value, state=state, why=why, href=f"#/p/{pid}/itops",
                project=pid, component=c)


def _infra_rows(ctx: Ctx) -> tuple[list[dict[str, Any]], str]:
    if ctx.project is not None:
        r = infra.read(ctx.project)
        return [_part_row(ctx.pid, c) for c in r["components"]], r["said"]
    rows = []
    for p in ctx.projects:
        r = infra.read(p)
        parts = [c for c in r["components"] if c["kind"] != "doc"]
        done = sum(1 for c in parts if c["checked"]["state"] == "checked")
        if parts:
            rows.append(_row(ctx.title(p.pid), f"{done} of {len(parts)} checked", state="ok" if done == len(parts)
                             else "gap", why=r["concerns"][0]["said"] if r["concerns"] else r["said"],
                             href=f"#/p/{p.pid}/insights?lens=it", project=p.pid, n=len(parts) - done))
    rows.sort(key=lambda x: -x["n"])
    if not rows:
        return rows, "No project's files say it is deployed anywhere Rihmasto can see."
    none = len(ctx.projects) - len(rows)
    gaps = sum(1 for x in rows if x["state"] == "gap")
    rest = f"; {plural(none, 'project')} deploying nothing Rihmasto can see." if none else "."
    return rows, f"{plural(len(rows), 'project')} running something, {gaps} with parts nothing checks{rest}"


def q_infra(ctx: Ctx) -> dict[str, Any]:
    rows, said = _infra_rows(ctx)
    fix = first_fix(ctx, ("insights",), ctx.pid)
    bad = [r for r in rows if r["state"] != "ok"]
    return _q("infra", "What runs where, and is it checked?", said, state=bad[0]["state"] if bad else
              ("ok" if rows else "na"), rows=rows, figure={"value": len(rows), "unit": "parts" if ctx.project else
                                                           "projects"},
              impact="a server, database or deploy step nothing checks fails in front of its users first"
              if bad else "",
              action=_fix_action(fix) or (_link(f"#/p/{ctx.pid}/itops", "Open IT checks") if ctx.project else None))


def q_cannot(ctx: Ctx) -> dict[str, Any]:
    rows = _health(ctx, ("not_measured", "gap"))
    ask = "Which checks cannot measure, and why?"
    if not rows:
        return _q("cannot_measure", ask, "Every enabled check measures.", state="ok")
    setup = sum(1 for r in rows if r["state"] == "not_measured")
    return _q("cannot_measure", ask, f"{plural(setup, 'check')} cannot measure, and "
              f"{plural(len(rows) - setup, 'suggested check')} "
              f"not on yet. First: {rows[0]['label']}, {rows[0]['value']}.", state="not_measured", rows=rows,
              impact="a check that cannot measure hides whatever it would find",
              figure={"value": len(rows), "unit": "checks"}, action=_fix_action(first_fix(ctx, ("health",))))


def q_security(ctx: Ctx) -> dict[str, Any]:
    ask = "Are the security findings real?"
    rows = []
    for p in ctx.projects:
        s = facts.security(p)
        if not s["measured"]:
            continue
        t = s["tally"]
        state = "failing" if t["real"] else "look" if t["look"] or any(
            f["severity"] in ("critical", "high") for f in s["other"]) else "ok"
        rows.append(_row(ctx.title(p.pid), f"{plural(t['real'] + t['look'], 'hit')} to look at, "
                         f"{s['other_count']} other",
                         state=state, why=f"{s['said']} ({s['source']}); {plural(s['other_count'], 'other finding')}" +
                         (f", first: {s['other'][0]['title']}" if s["other"] else ""), href=s["href"], project=p.pid,
                         security=s))
    rows.sort(key=lambda r: scorecard.RANK[r["state"]])
    if not rows:
        return _q("security", ask, "No secret scan or assessment has read the code yet.", state="not_measured",
                  action=_fix_action(first_fix(ctx, ("data", "health"))))
    real = sum(r["security"]["tally"]["real"] + r["security"]["tally"]["look"] for r in rows)
    noise = sum(r["security"]["tally"]["noise"] for r in rows)
    return _q("security", ask, f"{plural(real, 'secret-scan hit')} real or needing a look; {noise} judged not "
              f"secret by "
              f"Health's rule or a person. First: {rows[0]['label']}, {rows[0]['why']}.", state=rows[0]["state"],
              rows=rows, impact="only a real key leaks; the rest is noise Health already judged",
              figure={"value": real, "unit": "to look at"},
              action=_fix_action(next((f for f in ctx.fixes if "secret" in f["id"] and rows[0]["project"] in
                                       f["projects"]), None)) or _link(rows[0]["href"], "Look at the hits"))


from kernel.insights_lens_more import QUESTIONS_MORE  # noqa: E402  (the tester's and the AI architect's questions)

QUESTIONS = {"risk": q_risk, "waiting": q_waiting, "cost": q_cost, "needle": q_needle, "failing": q_failing,
             "churn": q_churn, "infra": q_infra, "cannot_measure": q_cannot, "security": q_security} | QUESTIONS_MORE


def areas(grid: dict[str, Any]) -> list[dict[str, Any]]:
    """Per area, how many projects stand where, worst first, each to its own matrix."""
    out = []
    for col in grid["columns"]:
        counts: dict[str, int] = {}
        for r in grid["rows"]:
            if not r["own"]:
                s = r["cells"][col["key"]]["state"]
                counts[s] = counts.get(s, 0) + 1
        worst = scorecard.worst(counts)
        out.append({"area": col["key"], "label": col["label"], "focus": col["focus"], "counts": counts,
                    "worst": worst, "href": AREA_PAGES.get(col["key"], "#/insights"),
                    "problems": sum(n for s, n in counts.items() if s in PROBLEMS)})
    return out


# Where each question is acted on when Rihma has no fix for it: (the project's view, the page across projects).
PAGES = {"risk": ("overview", "#/projects", "Open where it stands"), "waiting": ("inbox", "#/decide", "Decide"),
         "cost": ("agentops", "#/agentops", "Open agent operations"), "needle": ("overview", "#/projects", "Open it"),
         "failing": ("checks", "#/health", "Open its checks"), "cannot_measure": ("checks", "#/health",
                                                                                   "Open its checks"),
         "security": ("assessment", "#/health", "Open the findings"), "churn": ("context", "#/data",
                                                                                "Connect its code"),
         "infra": ("itops", "#/health", "Open IT checks"), "tokens": ("agentops", "#/agentops", "Open agent operations"),
         "reach": ("swarm", "#/agents", "Open the agent swarm"), "open_issues": ("try", "#/projects", "Open Try it"),
         "build": ("checks", "#/health", "Open its checks"), "play": ("overview", "#/projects", "Open it")}
ACT_ON = frozenset({"failing", "look", "not_measured", "gap", "unavailable"})


def _fallback(q: dict[str, Any], pid: str | None) -> dict[str, Any] | None:
    """A question that shows a problem and has no fix of Rihma's goes where it is acted on: its first record's page,
    else the question's own page (the project's, or across projects): never a finding without a way to act."""
    if q["action"] is not None or q["state"] not in ACT_ON:
        return q["action"]
    view, across, label = PAGES.get(q["id"], ("overview", "#/projects", "Open it"))
    first = next((r["href"] for r in q["rows"] if r.get("href")), None)
    return _link(first or (f"#/p/{pid}/{view}" if pid else across), label)


def lens(factory: Any, persona: str | None, project: Any = None) -> dict[str, Any]:
    """A persona's lens: its questions answered, and "Now vs should" across every area."""
    key = lens_of(persona)
    ctx = Ctx(factory, project, persona if persona else key)
    questions = []
    for qid in LENSES[key]["asks"]:
        try:
            questions.append(QUESTIONS[qid](ctx))
        except (OSError, KeyError, ValueError, TypeError) as exc:   # one unreadable record never hides the others
            questions.append(_q(qid, qid.replace("_", " "), f"Could not be read ({type(exc).__name__}): nothing here "
                                "means zero.", state="unavailable"))
        questions[-1]["action"] = _fallback(questions[-1], ctx.pid)
    return {"persona": persona, "lens": key, "title": LENSES[key]["title"], "project": ctx.pid,
            "lenses": [{"id": k, "title": v["title"]} for k, v in LENSES.items()],
            "questions": questions, "grid": ctx.grid, "areas": areas(ctx.grid), "line": line(ctx.grid)}


_KEPT = kept_answers.Kept("insights lenses", size=128)


def kept(factory: Any, persona: str, project: Any = None) -> dict[str, Any]:
    """``lens`` for the page, kept per persona while every project it reads stands (kernel/kept_answers.py,
    FR-PRF1), served past its fresh time while it is read again; ``measured_at`` is its oldest part's time."""
    from kernel import fixes

    home = kept_answers.home_mark(factory, automations=True)
    projects = [project] if project is not None else list(factory.projects())
    mark = tuple((p.pid, kept_answers.project_mark(p, home)) for p in projects)
    key = (str(factory.home), persona, project.pid if project is not None else None, tuple(scorecard.providers()),
           tuple(sorted(fixes._PROVIDERS.items())))
    got = _KEPT.get(key, mark, lambda: lens(factory, persona, project), stale_ok=True)
    return got.value | {"measured_at": min(got.measured_at, got.value["grid"].get("measured_at") or got.measured_at),
                        "refreshing": got.stale or bool(got.value["grid"].get("refreshing"))}


__all__ = ["AREA_PAGES", "Ctx", "LENSES", "LENS_OF", "QUESTIONS", "areas", "first_fix", "kept", "lens", "lens_of"]
