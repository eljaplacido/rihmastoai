"""Operations' own questions of Insights per persona (FR-INS2-AC-9, M-194; kernel/insights_lens_roles.py).

- ``live``: what runs live (an HTTP probe, a followed deployment, an app health endpoint, TLS, DNS, destinations,
  scheduled jobs) and is down or needs a look, from Health's own rows; with none on, "nothing deployed here has been
  probed", with the fix that turns a probe on;
- ``incidents``: the open incidents grouped by cause (kernel/incident_causes.py), how often they repeat, and the
  median time from opened to resolved over the incidents resolved;
- ``automations``: each automation's runs in 14 days (kernel/automation_runs.py): failed, did nothing, ran.

Each returns the lens answer shape of kernel/insights_lens.py. Not measured is said, never 0. Reading only.
"""

from __future__ import annotations

import datetime as dt
from statistics import median
from typing import Any

from kernel.work_structures import plural

LIVE_KINDS = ("probe", "deployment", "app", "tls", "dns", "destinations", "executions")
RUN_DAYS = 14


def _lens() -> Any:
    from kernel import insights_lens

    return insights_lens


def q_live(ctx: Any) -> dict[str, Any]:
    from kernel import insights_facts as facts

    L = _lens()
    ask = "What runs live, and is any of it down?"
    rows = []
    for p in ctx.projects:
        for r in facts.health_rows(p):
            if r["kind"] in LIVE_KINDS:
                rows.append(L._row(f"{ctx.title(p.pid)}: {r['kind']}", r["cause"] or r["state"].replace("_", " "),
                                   state=r["state"], why=r["said"], href=r["href"], project=p.pid, check=r["check"]))
    order = ("failing", "look", "not_measured", "gap", "ok")
    rows.sort(key=lambda r: order.index(r["state"]) if r["state"] in order else 9)
    if not rows:
        return L._q("live", ask, "Not measured: nothing deployed here has been probed. Turn on a probe of where it "
                    "runs (Health), and Rihma watches it.", state="not_measured",
                    action=L._fix_action(L.first_fix(ctx, ("health",), ctx.pid)) or L._link(
                        f"#/p/{ctx.pid}/checks" if ctx.pid else "#/health", "Turn on a probe"))
    down = [r for r in rows if r["state"] in ("failing", "look")]
    said = (f"{len(down)} of {plural(len(rows), 'live check')} down or needing a look. First: {down[0]['label']} "
            f"({down[0]['value']})." if down else f"Every one of {plural(len(rows), 'live check')} is up.")
    return L._q("live", ask, said, state=rows[0]["state"], rows=rows, figure={"value": len(down), "of": len(rows)},
                impact="users meet a service that is down before anyone else does" if down else "",
                action=L._link(down[0]["href"], "Explain it") if down else None)


def _ttr(factory: Any, pid: str | None) -> float | None:
    """The median hours from opened to resolved over the incidents resolved (of one project, or all)."""
    from kernel import incidents as inc

    hours = []
    for d in inc.incidents(factory, pid=pid, state="fixed", limit=100000):
        r = d.get("resolution") or {}
        try:
            a = dt.datetime.fromisoformat(str(r.get("opened") or d.get("opened")).replace("Z", "+00:00"))
            b = dt.datetime.fromisoformat(str(r.get("at")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if b >= a:
            hours.append((b - a).total_seconds() / 3600)
    return round(median(hours), 1) if hours else None


def q_incidents(ctx: Any) -> dict[str, Any]:
    from kernel import incident_causes as ic

    L = _lens()
    ask = "Which incidents are open, by cause, and how fast are they resolved?"
    groups = ic.groups(ctx.factory, ctx.pid)
    ttr = _ttr(ctx.factory, ctx.pid)
    took = f" Resolved ones took {ttr} h at the median." if ttr is not None else \
        " Time to resolve is not measured: none was resolved yet."
    if not groups:
        return L._q("incidents", ask, "No open incident." + took)
    rows = [L._row(g["title"], f"{plural(g['count'], 'incident')}, seen {g['repeats']} times",
                   state="failing" if g["realness"] == "real" else "look", why=f"{g['realness_said']}; {g['age_said']}",
                   href=g["href"], group=g["id"]) for g in groups]
    return L._q("incidents", ask, ic.line(groups) + f" First: {rows[0]['label']} ({rows[0]['value']})." + took,
                state=rows[0]["state"], rows=rows, figure={"value": sum(g["count"] for g in groups), "unit": "open"},
                impact="an incident that repeats costs a person each time it is seen",
                action=L._link(rows[0]["href"], "Resolve them by cause"))


def _automation_row(L: Any, lane: dict[str, Any]) -> dict[str, Any]:
    """One automation's runs in the window: failed, did nothing, missed; the worst first by ``n``."""
    marks = lane["marks"]
    failed = sum(1 for m in marks if m["failed"])
    idle = sum(1 for m in marks if m["outcome"] == "nothing")
    state = "failing" if failed else "look" if idle or lane["missed"] else "ok" if marks else "gap"
    return L._row(lane["label"], f"{len(marks)} runs: {failed} failed, {idle} did nothing"
                  + (f", {lane['missed']} missed" if lane["missed"] else ""), state=state,
                  why=lane.get("waiting") or lane.get("tail") or "", href=lane.get("href") or "#/automations",
                  project=lane.get("project"), n=failed * 100 + idle + lane["missed"])


def q_automations(ctx: Any) -> dict[str, Any]:
    from kernel import automation_runs as ar

    L = _lens()
    ask = "Which automations failed or did nothing?"
    got = ar.runs(ctx.factory, ctx.project, days=RUN_DAYS)
    lanes = [x for x in got["lanes"] if x.get("kind") == "automation"]
    if not lanes:
        return L._q("automations", ask, "Not measured: no automation is set up here yet.", state="not_measured",
                    action=L._link("#/automations", "Set one up"))
    rows = sorted((_automation_row(L, lane) for lane in lanes), key=lambda r: -r["n"])
    bad = [r for r in rows if r["state"] in ("failing", "look")]
    said = got["said"] + (f" First: {bad[0]['label']} ({bad[0]['value']})." if bad else "")
    return L._q("automations", ask, said, state=rows[0]["state"], rows=rows,
                figure={"value": len(bad), "of": len(rows)},
                impact="an automation that fails or does nothing leaves its work undone" if bad else "",
                action=L._link(bad[0]["href"], "Open it") if bad else None)


QUESTIONS_OPS = {"live": q_live, "incidents": q_incidents, "automations": q_automations}

__all__ = ["QUESTIONS_OPS"]
