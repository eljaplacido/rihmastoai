"""The product owner's, operations' and compliance's own lenses of Insights per persona (FR-INS2-AC-9, M-194, M-011).

Before, these three personas read a borrowed lens (product owner the business owner's, operations and compliance IT's).
Each now asks its own questions, answered by rule from what the other areas already keep, in the lens answer shape of
kernel/insights_lens.py (``{id, question, answer, impact, state, figure, rows, action, ask}``):

- **Product owner**: how far what is stated is traced to a test and proven (``trace``); what changed and whether it
  was validated since (``changed``: the play-test map, any project); which open decisions miss a viewpoint
  (``viewpoints``: kernel/judgement.py); what is still open from tests and players; the one thing to fix first;
- **Operations** (kernel/insights_lens_ops.py): what runs live and is down or degrading; open incidents by cause;
  automation runs that failed or did nothing; what cannot be measured; the one thing to set up first;
- **Compliance**: the assessment's compliance failures (``basics``); proven against claimed against not measured
  criteria (``proven``); the trail: ledger integrity and decision judgement, fast unchallenged approvals
  (``trail``); which open decisions miss a viewpoint; the one thing to fix first.

Not measured is said with how to measure it, never 0. ``register`` folds these into insights_lens's tables (its
LENSES, LENS_OF, NEEDLE_AREAS, PAGES and QUESTIONS) and gives the AI architect its convergence question
(kernel/insights_lens_converge.py, FR-INS2-AC-8). Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel.work_structures import plural

LENSES_ROLES = {
    "product_owner": {"title": "Product owner", "asks": ("trace", "changed", "viewpoints", "open_issues", "needle")},
    "operations": {"title": "Operations", "asks": ("live", "incidents", "automations", "cannot_measure", "needle")},
    "compliance": {"title": "Compliance", "asks": ("basics", "proven", "trail", "viewpoints", "needle")},
}
NEEDLE_ROLES = {"product_owner": ("status", "signals", "insights", "health"),
                "operations": ("health", "automations", "insights"), "compliance": ("govern", "health", "insights")}
PAGES_ROLES = {"trace": ("spec", "#/projects", "Open its spec"), "changed": ("insights", "#/insights",
                                                                            "Open its play-test map"),
               "viewpoints": ("inbox", "#/decide", "Ask a viewpoint on Decide"),
               "basics": ("assessment", "#/health", "Open the findings"),
               "proven": ("evidence", "#/projects", "Open its evidence"), "trail": ("ledger", "#/decide",
                                                                                   "Open its record"),
               "live": ("checks", "#/health", "Open its checks"), "incidents": ("incidents", "#/incidents",
                                                                               "Open incidents"),
               "automations": ("automations", "#/automations", "Open automations"),
               "converge": ("agentops", "#/agentops", "Open agent operations")}
AI_ARCHITECT_ASKS = ("tokens", "converge", "reach", "cost", "needle")


def _lens() -> Any:
    from kernel import insights_lens

    return insights_lens


# -- the product owner --------------------------------------------------------------------------------------------

def funnel(project: Any) -> dict[str, int] | None:
    """What a project states, how much of it a test names and how much a passing gate proves; None when it states
    nothing Rihmasto can read (its contract's criteria, or its own requirements read from its repository)."""
    from kernel import status

    rows = status.evidence(project)
    native = [r for r in ((project.read("native_read.json", {}) or {}).get("requirements") or [])
              if isinstance(r, dict)]
    stated = len(rows) + len(native)
    if not stated:
        return None
    tested = sum(1 for r in rows if r["state"] in ("claimed", "verified")) + sum(1 for r in native if r.get("tests"))
    return {"stated": stated, "tested": tested, "proven": sum(1 for r in rows if r["state"] == "verified")}


def q_trace(ctx: Any) -> dict[str, Any]:
    L = _lens()
    ask = "How much of what is stated has a test, and how much is proven?"
    rows, unread = [], []
    for p in ctx.projects:
        f = funnel(p)
        if f is None:
            unread.append(p.pid)
            continue
        gap = f["stated"] - f["proven"]
        rows.append(L._row(ctx.title(p.pid), f"{f['tested']} of {f['stated']} with a test, {f['proven']} proven",
                           state="ok" if not gap else "look" if f["tested"] > f["proven"] else "gap",
                           why=f"{plural(f['stated'] - f['tested'], 'statement')} no test names yet",
                           href=f"#/p/{p.pid}/spec", project=p.pid, n=gap, funnel=f))
    rows.sort(key=lambda r: -r["n"])
    if not rows:
        return L._q("trace", ask, "Not measured: no project states a requirement Rihmasto can read yet. Read its "
                    "repository on Alignment, or write its spec.", state="not_measured",
                    action=L._link(f"#/p/{ctx.pid}/align" if ctx.pid else "#/projects", "Read what it states"))
    stated = sum(r["funnel"]["stated"] for r in rows)
    tested = sum(r["funnel"]["tested"] for r in rows)
    proven = sum(r["funnel"]["proven"] for r in rows)
    more = f"; {plural(len(unread), 'project')} states nothing readable yet" if unread else ""
    return L._q("trace", ask, f"{stated} stated, {tested} named by a test, {proven} proven by a passing gate{more}. "
                f"First: {rows[0]['label']} ({rows[0]['value']}).", state=rows[0]["state"], rows=rows,
                figure={"value": proven, "of": stated}, impact="what no test proves is a promise, not a fact"
                if proven < stated else "", action=L._link(rows[0]["href"], "Open its spec") if proven < stated
                else None)


def q_changed(ctx: Any) -> dict[str, Any]:
    from kernel.insights_playtest import view

    L = _lens()
    ask = "What changed, and was it validated since?"
    rows, unread = [], 0
    for p in ctx.projects:
        v = view(p)
        if not v["rows"]:
            unread += 1
            continue
        stale = [r for r in v["rows"] if r["state"] in ("test", "never")]
        if ctx.project is not None:
            rows += [L._row(r["label"], "changed, not validated since" if r["state"] == "test" else "never validated",
                            state="look" if r["state"] == "test" else "gap", why=r["why"],
                            href=f"#/p/{p.pid}/insights?lens=end_user", project=p.pid, part=r["key"]) for r in stale]
        elif stale:
            rows.append(L._row(ctx.title(p.pid), f"{len(stale)} of {len(v['rows'])} parts not validated since",
                               state="look", why=v["said"], href=f"#/p/{p.pid}/insights?lens=end_user", project=p.pid,
                               n=len(stale)))
    rows.sort(key=lambda r: -int(r.get("n") or 0))
    if not rows and unread == len(ctx.projects):
        return L._q("changed", ask, "Not measured: no project's code areas were read yet, so what changed is not "
                    "known.", state="not_measured", action=L._fix_action(L.first_fix(ctx, ("insights", "status"))))
    if not rows:
        return L._q("changed", ask, "Everything that changed was validated since (played, tried or tested).")
    return L._q("changed", ask, f"{plural(len(rows), 'part' if ctx.project is not None else 'project')} changed "
                f"without a validation since. First: {rows[0]['label']} ({rows[0]['value']}).", state="look",
                rows=rows, impact="a change no one tried may break what users rely on",
                figure={"value": len(rows), "unit": "to validate"},
                action=L._link(rows[0]["href"], "Open its play-test map"))


def q_viewpoints(ctx: Any) -> dict[str, Any]:
    """Which open decisions touch a viewpoint no one has weighed in from (kernel/judgement.py)."""
    from kernel import judgement

    L = _lens()
    ask = "Which open decisions miss a viewpoint?"
    s = judgement.summary(ctx.factory, ctx.project)
    q = s["quality"]
    open_ = [o for o in s["open_lenses"] if o["missing"]]
    rows = [L._row(f"{o['project_title']} {o['card']}", "missing: " + ", ".join(m["label"] for m in o["missing"]),
                   state="look", why=o["title"], href=f"#/p/{o['project']}/inbox?card={o['card']}",
                   project=o["project"], card=o["card"], missing=[m["id"] for m in o["missing"]]) for o in open_]
    head = (f"{plural(len(rows), 'open decision')} touch a viewpoint no one weighed in from. First: {rows[0]['label']}"
            f" ({rows[0]['value']})." if rows else "Every open decision has heard each viewpoint it touches.")
    return L._q("viewpoints", ask, f"{head} {q['headline']}", state="look" if rows else (
        "not_measured" if not q["measured"] else "look" if q["risk"] == "high" else "ok"),
        rows=rows, impact="a decision approved without the viewpoint it touches may be a rubber stamp" if rows else "",
        figure={"value": len(rows), "unit": "to hear"},
        action=L._link(rows[0]["href"], "Ask a viewpoint") if rows else None)


# -- compliance ---------------------------------------------------------------------------------------------------

def q_basics(ctx: Any) -> dict[str, Any]:
    from kernel import insights_facts as facts

    L = _lens()
    ask = "Are the compliance basics in place (licence, personal data, security policy)?"
    rows, unread = [], 0
    for p in ctx.projects:
        rec = facts.latest_assessment(p)
        if rec is None:
            unread += 1
            continue
        for c in rec.get("checks") or []:
            if c.get("perspective") == "compliance" and c.get("verdict") == "failed":
                rows.append(L._row(f"{ctx.title(p.pid)}: {c.get('title')}", c.get("severity") or "failed",
                                   state="failing" if c.get("severity") in ("high", "critical") else "look",
                                   why=c.get("suggestion") or "", href=f"#/p/{p.pid}/assessment", project=p.pid))
    if unread == len(ctx.projects):
        return L._q("basics", ask, "Not measured: no project was assessed yet, so its licence, personal-data note and "
                    "security policy were not read.", state="not_measured",
                    action=L._link(f"#/p/{ctx.pid}/assessment" if ctx.pid else "#/health", "Assess it"))
    more = f" ({plural(unread, 'project')} not assessed yet)" if unread else ""
    if not rows:
        return L._q("basics", ask, f"Every assessed project has its compliance basics in place{more}.")
    return L._q("basics", ask, f"{plural(len(rows), 'compliance basic')} missing{more}. First: {rows[0]['label']}.",
                state=rows[0]["state"], rows=rows, figure={"value": len(rows), "unit": "missing"},
                impact="a missing licence or personal-data note blocks a release to customers",
                action=L._fix_action(L.first_fix(ctx, ("health", "insights"))) or L._link(rows[0]["href"],
                                                                                          "Open the findings"))


def q_proven(ctx: Any) -> dict[str, Any]:
    from kernel import status

    L = _lens()
    ask = "Which criteria are proven, which only claimed, which not measured?"
    rows, tally = [], {"verified": 0, "claimed": 0, "not_measured": 0}
    for p in ctx.projects:
        ev = status.evidence(p)
        if not ev:
            continue
        mine = {k: sum(1 for r in ev if r["state"] == k) for k in tally}
        for k in tally:
            tally[k] += mine[k]
        rows.append(L._row(ctx.title(p.pid), f"{mine['verified']} proven, {mine['claimed']} claimed, "
                           f"{mine['not_measured']} not measured", state="ok" if mine["verified"] == len(ev) else
                           "look" if mine["claimed"] else "not_measured", href=f"#/p/{p.pid}/evidence",
                           project=p.pid, n=len(ev) - mine["verified"]))
    rows.sort(key=lambda r: -r["n"])
    if not rows:
        return L._q("proven", ask, "Not measured: no project has a compiled contract with criteria yet.",
                    state="not_measured", action=L._link("#/projects", "Open the projects"))
    total = sum(tally.values())
    return L._q("proven", ask, f"{tally['verified']} of {total} criteria proven by a passing gate, "
                f"{tally['claimed']} only claimed by a test name, {tally['not_measured']} not measured.",
                state="ok" if tally["verified"] == total else rows[0]["state"], rows=rows,
                figure={"value": tally["verified"], "of": total},
                impact="an auditor accepts what is proven; a claim is a test name with no passing gate"
                if tally["verified"] < total else "", action=L._link(rows[0]["href"], "Open its evidence")
                if tally["verified"] < total else None)


def q_trail(ctx: Any) -> dict[str, Any]:
    """Who approved what: the ledgers' integrity and the decisions' judgement (fast unchallenged approvals)."""
    from kernel import judgement
    from kernel.insights import governance
    from kernel.insights.base import Scope

    L = _lens()
    ask = "Is the record intact, and were the approvals real judgement?"
    intact, broken = governance._integrity(Scope(ctx.factory, pid=ctx.pid, window="all"))
    q = judgement.quality_metrics(ctx.factory, ctx.project)
    rows = [L._row(t, "its record does not verify", state="failing", why="a record was changed after it was written",
                   href="#/ledger") for t in broken]
    if q["measured"]:
        rows.append(L._row("Decisions", f"{q['rejection_rate_pct']}% revised or rejected, {q['fast_rate_pct']}% "
                           "approved under a minute without a note", state={"high": "failing", "watch": "look"}.get(
                               q["risk"], "ok"), why=q["recommendation"], href="#/decide"))
    said = (f"{plural(intact, 'ledger')} intact" + (f", {len(broken)} broken" if broken else "") + f". {q['headline']}")
    state = "failing" if broken else {"high": "look", "watch": "look", "not_measured": "not_measured"}.get(q["risk"],
                                                                                                         "ok")
    return L._q("trail", ask, said, state=state, rows=rows, figure={"value": intact, "of": intact + len(broken)},
                impact="a broken record or a rubber stamp weakens every audit built on it" if state != "ok" else "",
                action=L._link("#/decide", "Spot-check the fast approvals") if q["risk"] in ("high", "watch") else None)


QUESTIONS_ROLES = {"trace": q_trace, "changed": q_changed, "viewpoints": q_viewpoints, "basics": q_basics,
                   "proven": q_proven, "trail": q_trail}


def register(ns: dict[str, Any]) -> None:
    """Fold these lenses, their questions and pages into kernel/insights_lens.py's tables (``ns``: its globals)."""
    from kernel.insights_lens_converge import q_converge
    from kernel.insights_lens_ops import QUESTIONS_OPS

    ns["LENSES"].update(LENSES_ROLES)
    ns["LENSES"]["ai_architect"] = {**ns["LENSES"]["ai_architect"], "asks": AI_ARCHITECT_ASKS}
    for persona in LENSES_ROLES:
        ns["LENS_OF"].pop(persona, None)
    ns["NEEDLE_AREAS"].update(NEEDLE_ROLES)
    ns["PAGES"].update(PAGES_ROLES)
    ns["QUESTIONS"].update(QUESTIONS_ROLES | QUESTIONS_OPS | {"converge": q_converge})


__all__ = ["LENSES_ROLES", "QUESTIONS_ROLES", "funnel", "register"]
