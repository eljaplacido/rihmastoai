"""What Rihmasto understood, read as each role (FR-UND1): the persona's lens first, with next steps as proposals, and
the goal's impact measured from the track's figures.

- ``lens_for(persona)``: developer and ai_architect read it as a developer (``dev``); it, operations, compliance and
  security as risk (``risk``); business_owner, product_owner, sponsor and stakeholder as the business (``biz``), the
  same as the Overview's "Read it as" tabs (cockpit/static/project.js ``LENS_OF``).
- ``goal_impact(project, failed)``: progress, blocking cards with their age, time and cost against the budget and
  the severe findings of the latest assessment (critical or high), each figure with its basis (kernel/track.py), and
  the verdict toward the goal: on course, at risk or off course, with the one thing that moves it. With no goal or
  no baseline it is not measured (never 0), saying how to set them.
- ``answer(project, persona)``: Ask Rihma's answer, by rule: the lens's lines and its next steps (a developer the next
  actions, risk the assessment or its top finding, the business the goal or its impact), and a line naming the other
  lenses.
"""

from __future__ import annotations

from typing import Any

LENS = {"developer": "dev", "ai_architect": "dev", "it": "risk", "operations": "risk", "compliance": "risk",
        "security": "risk", "business_owner": "biz", "product_owner": "biz", "sponsor": "biz", "stakeholder": "biz"}
LENS_WORD = {"dev": "as a developer", "risk": "for security, compliance and privacy", "biz": "for the goal and the "
                                                                                              "business"}
OFF_HOURS, RISK_SHARE = 168, 0.8


def lens_for(persona: str | None) -> str:
    return LENS.get(str(persona or ""), "biz")


def _severe(failed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [f for f in failed if f.get("severity") in ("critical", "high")]


def goal_impact(project: Any, failed: list[dict[str, Any]], assessed: bool, goal: str) -> dict[str, Any]:
    """The goal's impact: figures with their basis and the verdict, or not measured with how to measure it."""
    try:
        return _impact(project, failed, assessed, goal)
    except (OSError, ValueError, KeyError, TypeError) as exc:     # an unreadable record: not measured, said
        return {"measured": False, "verdict": "not measured", "why": f"its records could not be read "
                f"({type(exc).__name__})", "how": "open Track to see which record", "figures": []}


def _not_measured(why: str, how: str) -> dict[str, Any]:
    return {"measured": False, "verdict": "not measured", "why": why, "how": how, "figures": []}


def _figures(done: dict[str, Any], block: dict[str, Any], time_: dict[str, Any], cost: dict[str, Any],
             severe: list[dict[str, Any]], assessed: bool) -> list[dict[str, Any]]:
    """Each figure with its basis; one that is not measured has no value, never 0."""
    return [{"label": "Progress", "value": f"{done['done']} of {done['total']}" if done["measured"] else None,
             "basis": done["basis"]},
            {"label": "Blocking", "value": block["value"], "basis": block["basis"],
             "oldest_hours": block.get("oldest_hours")},
            {"label": "Time", "value": time_["value"], "basis": time_["basis"]},
            {"label": "Cost", "value": cost["value"], "basis": cost["basis"]},
            {"label": "Severe findings", "value": len(severe) if assessed else None,
             "basis": "critical or high findings of the latest assessment" if assessed else
             "not assessed yet: run the assessment"}]


def _share(f: dict[str, Any], key: str = "share") -> float:
    return float(f.get(key) or 0) if f["measured"] else 0.0


def _off(done: dict[str, Any], block: dict[str, Any], time_: dict[str, Any], cost: dict[str, Any]) -> list[str]:
    """What puts the goal off course: a card held too long, the due date passed with work left, over budget."""
    out = []
    if (block.get("oldest_hours") or 0) >= OFF_HOURS:
        out.append(f"a card has held the run for {block['oldest_hours']:g} hours: decide it")
    if time_["measured"] and time_["value"] > 1 and done.get("left"):
        out.append("the due date passed with work left: move the date or the scope")
    if _share(cost) > 1:
        out.append("spend is over the budget: raise the budget or stop runs")
    return out


def _risks(block: dict[str, Any], time_: dict[str, Any], cost: dict[str, Any],
           severe: list[dict[str, Any]]) -> list[str]:
    """What puts the goal at risk: cards that hold the run, severe findings, time or budget mostly used."""
    out = []
    if block["value"]:
        out.append(f"{block['value']} card(s) hold the run: decide them in the Inbox")
    if severe:
        out.append(f"{len(severe)} severe finding(s): fix {severe[0].get('id')} first")
    if time_["measured"] and time_["value"] >= RISK_SHARE and _share(time_, "done_share") < time_["value"]:
        out.append("most of the time is used with less of the work done")
    if _share(cost) >= RISK_SHARE:
        out.append("most of the budget is spent")
    return out


def _impact(project: Any, failed: list[dict[str, Any]], assessed: bool, goal: str) -> dict[str, Any]:
    from kernel import track

    if not goal:
        return _not_measured("no business goal is set",
                             "set the goal (Overview, Project settings) so progress and risks are judged against it")
    base = track.baseline(project)
    if not base["measured"]:
        return _not_measured(base["basis"], "approve the plan (or let the contract compile) so there is a baseline "
                                            "to be on course with")
    done, block = track.tasks(project), track.blocking(project)
    time_, cost = track.time_budget(project, base, done), track.cost_budget(project)
    severe = _severe(failed)
    off, risks = _off(done, block, time_, cost), _risks(block, time_, cost, severe)
    verdict = "off course" if off else "at risk" if risks else "on course"
    moves = (off or risks or ["keep going: nothing stands in the goal's way now"])[0]
    return {"measured": True, "verdict": verdict, "moves": moves,
            "figures": _figures(done, block, time_, cost, severe, assessed),
            "why": "; ".join(off + risks) or "no figure says otherwise"}


def _open(route: str, why: str, control: str | None = None) -> dict[str, Any]:
    return {"action": "open", "args": {"route": route}, "why": why, **({"control": control} if control else {})}


def _dev(project: Any, d: dict[str, Any]) -> tuple[list[str], list[dict[str, Any]]]:
    from kernel.next_step import next_step

    lines = ["Latest changes: " + ("; ".join(f"{r['date']} {r['subject']}" for r in (d.get("recent") or [])[:3])
                                   or d.get("history") or "none recorded on main yet") + "."]
    lines.append("Next: " + ("; ".join(d.get("next") or []) or "nothing waits on you") + ".")
    if d.get("waits_for"):
        lines.append(f"It waits for {d['waits_for']}.")
    acts = [a for a in next_step(project).get("actions") or [] if a.get("label")][:3]
    props = [_open(f"#/{a['page']}" if a.get("page") else f"#/p/{project.pid}/{a.get('view') or 'overview'}",
                   a["label"], a.get("control")) for a in acts]
    return lines, props or [_open(f"#/p/{project.pid}/tasks", "Open the tasks")]


def _risk(factory: Any, project: Any, c: dict[str, Any], persona: str) -> tuple[list[str], list[dict[str, Any]]]:
    from kernel.assistant_ops import proposal

    if not c.get("assessed"):
        op = proposal(factory, "run_assessment", {}, persona=persona, project=project) if factory else None
        return (["Security, compliance and privacy: not assessed yet, so nothing about them is measured (not 0 "
                 "findings): run the assessment to see them."],
                [op] if op else [_open(f"#/p/{project.pid}/assessment", "Run the assessment", "run_assessment")])
    lines = [f"Security: {'; '.join(c['security']) or 'no finding by rule'}.",
             f"Compliance: {'; '.join(c['compliance']) or 'no finding by rule'}.",
             f"Privacy: {'; '.join(c['privacy']) or 'no finding names personal data, secrets or consent'}."]
    top = (c["security"] or c["compliance"] or c["privacy"] or [None])[0]
    return lines, [_open(f"#/p/{project.pid}/assessment", f"Fix the top finding: {top}" if top
                         else "Open the assessment")]


def _biz(project: Any, b: dict[str, Any]) -> tuple[list[str], list[dict[str, Any]]]:
    impact = b.get("impact_measured") or {}
    lines = [f"Goal: {b['goal'] or 'not set yet'}.", f"What is agreed: {b.get('agreed') or 'nothing yet'}."]
    lines.append("Risks to it: " + ("; ".join(b["risks"]) or "no serious finding (critical or high)") + "."
                 if b.get("assessed") else "Risks to it: not assessed yet (run the assessment).")
    if not b["goal"]:
        return lines + [f"Goal impact: not measured: {impact.get('how') or 'set the goal'}."], [
            _open(f"#/p/{project.pid}/overview", "Set the goal", "project_settings")]
    if not impact.get("measured"):
        return lines + [f"Goal impact: not measured: {impact.get('why')}; {impact.get('how')}."], [
            _open(f"#/p/{project.pid}/plan", "Approve the plan")]
    figs = "; ".join(f"{f['label']} {f['value'] if f['value'] is not None else 'not measured'} ({f['basis']})"
                     for f in impact["figures"])
    return lines + [f"Toward the goal: {impact['verdict']}. {figs}. What moves it: {impact['moves']}."], [
        _open(f"#/p/{project.pid}/track", "Open Track")]


def answer(project: Any, persona: str, factory: Any = None) -> dict[str, Any] | None:
    """The persona's lens first, with its next steps as proposals; the other lenses named."""
    from kernel import understanding

    u = understanding.take(project) or {"assessment": understanding._latest_assessment(project), "contract": None,
                                        "not_understood": []}
    L = understanding.lenses(project, u)
    lens = lens_for(persona)
    if lens == "dev":
        lines, props = _dev(project, L["developer"])
    elif lens == "risk":
        lines, props = _risk(factory, project, L["compliance"], persona)
    else:
        lines, props = _biz(project, L["business"])
    title = project.meta.get("title") or project.pid
    head = f"What Rihmasto understood of {title}, {LENS_WORD[lens]}: "
    others = [w for k, w in LENS_WORD.items() if k != lens]
    tail = f" Read it also {others[0]} or {others[1]}: Overview, What Rihmasto understood, Read it as."
    gaps = u.get("not_understood") or []
    if gaps:
        tail += " Not understood yet: " + "; ".join(gaps[:3]) + "."
        props.append(_open(f"#/p/{project.pid}/overview", "Correct or add to it", "add_material"))
    for p in props:
        p.setdefault("persona", persona)
        p.setdefault("project", project.pid)
    return {"answer": head + " ".join(lines) + tail, "navigate": {"route": f"#/p/{project.pid}/overview",
                                                                  "control": "understood_lens"},
            "propose": props, "dropped": [], "sources": [], "by": "rule", "matches": ["understood_lens"],
            "lens": lens}
