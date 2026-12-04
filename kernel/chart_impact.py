"""Charts that state their impact (FR-VIZ2): one "what it means" line per chart, by rule from its own numbers.

``impact(series, good=..., unit=..., window=..., fix=...)`` reads a series of points (numbers, or None where a point was
not measured) and says, in order of what matters: a threshold crossed, the trend from the first measured point to the
last (with its share), and the worst bar; ``tone`` is good, warning or neutral by whether the move is in the good
direction; ``fix`` is carried as given (a fix id, or {label, href}). A point not measured is never read as zero, and
fewer than two measured points say "not enough data to say".

``bars(rows, ...)`` says the largest bar and its share of the whole. The APIs that feed the main charts add an
``impact`` field beside their series (kernel/agentops.py cost and tokens, kernel/work_balance.py, kernel/
insights_facts.py); cockpit/static/charts.js draws it as the figure's caption, and cockpit/static/chart_impact.js says
a neutral factual line when a chart's API sent none.

``answer``: Ask Rihma's "what does this chart mean?" (or Point & Ask on a chart): the same server line for the chart
named or pointed at, with Take me there and the fix proposed.
"""

from __future__ import annotations

import re
from typing import Any

NOT_ENOUGH = "not enough data to say yet"
STEADY = 0.05          # a move under 5% is said as steady


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _fmt(v: float, unit: str) -> str:
    text = f"{v:,.0f}" if abs(v) >= 100 or float(v).is_integer() else f"{v:,.2f}"
    return f"{text} {unit}".strip()


def _fix(fix: Any) -> Any:
    if isinstance(fix, str):
        return {"id": fix, "label": "Fix it"}
    return fix if isinstance(fix, dict) else None


def impact(series: list[Any], *, good: str = "up", unit: str = "", window: str = "", fix: Any = None,
           threshold: float | None = None) -> dict[str, Any]:
    """{said, tone, fix}: what the series means. ``good`` is the direction that is good ("up" or "down")."""
    pts = [_num(v) for v in series or []]
    measured = [v for v in pts if v is not None]
    gaps = len(pts) - len(measured)
    tail = f" ({gaps} point{'s' if gaps != 1 else ''} not measured)" if gaps and measured else ""
    if len(measured) < 2:
        return _too_few(measured, unit, window, tail, fix)
    first, last = measured[0], measured[-1]
    when = f" {window}" if window else ""
    if threshold is not None and ((last > threshold >= first) or (last < threshold <= first)):
        bad = (last > threshold) == (good == "down")
        return {"said": f"Crossed {_fmt(threshold, unit)}{when}: now {_fmt(last, unit)}{tail}.",
                "tone": "warning" if bad else "good", "fix": _fix(fix) if bad else None}
    return _trend(first, last, good=good, unit=unit, when=when, tail=tail, fix=fix)


def _too_few(measured: list[float], unit: str, window: str, tail: str, fix: Any) -> dict[str, Any]:
    """Fewer than two measured points: what there is, and that it is not enough to say (never a zero drawn)."""
    if measured:
        return {"said": f"{_fmt(measured[0], unit)} so far: {NOT_ENOUGH}{tail}.", "tone": "neutral", "fix": _fix(fix)}
    return {"said": f"Nothing measured{' in ' + window if window else ''}: {NOT_ENOUGH}.", "tone": "nm",
            "fix": _fix(fix)}


def _trend(first: float, last: float, *, good: str, unit: str, when: str, tail: str, fix: Any) -> dict[str, Any]:
    """The move from the first measured point to the last, with its share and whether it is the good direction."""
    change = (last - first) / abs(first) if first else (1.0 if last else 0.0)
    if abs(change) < STEADY:
        return {"said": f"Steady{when} at about {_fmt(last, unit)}{tail}.", "tone": "neutral", "fix": None}
    up = last > first
    share = f"{abs(change) * 100:.0f}%" if first else "from none"
    better = up == (good == "up")
    said = f"{'Up' if up else 'Down'} {share}{when}: from {_fmt(first, unit)} to {_fmt(last, unit)}{tail}."
    if good not in ("up", "down"):
        return {"said": said, "tone": "neutral", "fix": None}
    said += " That is in the good direction." if better else " That is the wrong direction: look at why."
    return {"said": said, "tone": "good" if better else "warning", "fix": None if better else _fix(fix)}


def bars(rows: list[tuple[str, Any]], *, unit: str = "", fix: Any = None) -> dict[str, Any]:
    """{said, tone, fix} for ranked bars: the largest and its share of the measured whole."""
    measured = [(label, v) for label, v in ((lab, _num(v)) for lab, v in rows or []) if v is not None]
    gaps = len(rows or []) - len(measured)
    total = sum(v for _, v in measured)
    if not measured or not total:
        return {"said": f"Nothing measured: {NOT_ENOUGH}.", "tone": "nm", "fix": _fix(fix)}
    label, top = max(measured, key=lambda r: r[1])
    said = f"{label} is the largest: {_fmt(top, unit)}, {top / total * 100:.0f}% of {_fmt(total, unit)}"
    return {"said": said + (f" ({gaps} not measured)." if gaps else "."), "tone": "neutral", "fix": _fix(fix)}


# -- Ask Rihma: "what does this chart mean?" -------------------------------------------------------------------------

ASK = re.compile(
    r"\b(what does (this|the|that) (?:\w+ ){0,3}(chart|graph|figure|bar|line)\w* (mean|say|tell)|"
    r"what (is|'s) the (impact|so what) of (this|the|that) (?:\w+ ){0,3}(chart|graph|figure|bar|line)\w*|"
    r"mitä (?:tämä )?(?:\w+ ){0,2}kaavio\w* tarkoittaa|mitä tämä tarkoittaa)\b", re.I)
CHARTS = {   # the charts whose API states its impact: their view, control and title
    "cost": ("agentops", "agent_ops_drill", "Cost of the AI helpers"),
    "tokens": ("agentops", "agent_ops_drill", "Tokens of the AI helpers"),
    "work": ("work_balance", "work_balance", "Where the work went"),
    "by_project": ("insights", "insights_dimension", "Tokens by project"),
    "by_model": ("insights", "insights_dimension", "Tokens by model"),
    "signals": ("signals", "square_volume", "Signals arriving per week"),
    "health": ("health", "health_run", "Health checks"),
}


KEY = re.compile(r"\[chart: ([\w-]{1,40})\]")
SAID = re.compile(r"It says: \"([^\"]{1,400})\"")
_MATCHERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("by_project", ("by project", "per project")),
    ("by_model", ("by model", "per model")),
    ("signals", ("signal", "volume", "arriving")),
    ("health", ("health", "check")),
    ("work", ("work", "conformance")),
    ("tokens", ("token",)),
    ("cost", ("cost", "spend")),
)


def _which(question: str) -> str | None:
    """The chart the question names: Point & Ask sends its key ("[chart: cost]"), words name one otherwise."""
    key = KEY.search(question)
    if key:
        return key.group(1) if key.group(1) in CHARTS else None
    low = SAID.sub("", question).lower()          # the caption said back is not the chart's name
    if "usage" in low:
        if "project" in low:
            return "by_project"
        if "model" in low:
            return "by_model"
    return next((name for name, words in _MATCHERS if any(w in low for w in words)), None)


_ROUTES = {
    "agentops": ("#/p/{pid}/agentops", "#/agentops"),
    "insights": ("#/p/{pid}/insights", "#/insights"),
    "signals": ("#/square?project={pid}", "#/square"),
    "health": ("#/p/{pid}/checks", "#/health"),
    "work_balance": ("#/p/{pid}/overview", "#/home"),
}


def _route_for(view: str, pid: str | None) -> str:
    proj, plat = _ROUTES.get(view, ("#/p/{pid}/overview", "#/home"))
    return proj.format(pid=pid) if pid else plat


def _read_impact(factory: Any, which: str, project: Any, pid: str | None) -> dict[str, Any] | None:
    if which == "work":
        from kernel import work_balance

        return work_balance.kept_read(factory, pid=pid).get("impact")
    if which in ("by_project", "by_model"):
        from kernel import insights_facts

        return (insights_facts.usage(factory, pid).get("impact") or {}).get(which)
    if which == "signals":
        from kernel import signal_view

        return (signal_view.square(factory, pid=pid).get("volume") or {}).get("impact")
    if which == "health":
        from kernel.checks import health

        return (health.project_health(project) if pid else health.factory_health(factory)).get("impact")
    from kernel import agentops

    return (agentops.build(factory, pid=pid, context=False).get("impact") or {}).get(which)


def chart_line(factory: Any, which: str, project: Any) -> dict[str, Any]:
    """The server's impact for one of the charts it states, for the project open or across every project."""
    pid = project.pid if project is not None and not project.pid.startswith("_") else None
    return _read_impact(factory, which, project, pid) or {"said": NOT_ENOUGH, "tone": "nm"}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = str(question or "")
    if not ASK.search(q):
        return None
    which = _which(q)
    pid = project.pid if project is not None and not project.pid.startswith("_") else None
    if which is None:                       # a chart whose API states no impact: its own caption, said back
        said = SAID.search(q)
        text = (f"That chart says: {said.group(1)} It is drawn from the records on this page; press a mark for its "
                "number." if said else "Point at a chart with Point & Ask, or name it (the cost, the tokens, where "
                "the work went, tokens by project or model, signals, health), and I say what it means.")
        return {"answer": text, "navigate": None, "propose": [], "dropped": [], "sources": [], "by": "rule",
                "matches": []}
    view, control, title = CHARTS[which]
    line = chart_line(factory, which, project)
    route = _route_for(view, pid)
    propose: list[dict[str, Any]] = [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                      "project": pid}]
    fix = line.get("fix") or {}
    if fix.get("id"):
        from kernel import assistant_ops

        p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [fix["id"]], "projects": [pid] if pid else []},
                                   persona=persona, project=project, summary=fix.get("label") or "Apply the fix")
        if p:
            propose.insert(0, p)
    return {"answer": f"{title}: {line['said']}", "navigate": {"route": route, "control": control},
            "propose": propose, "dropped": [], "sources": [], "by": "rule", "matches": [control],
            "impact": line}


__all__ = ["ASK", "answer", "bars", "chart_line", "impact"]
