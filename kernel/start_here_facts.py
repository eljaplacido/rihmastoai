"""Start here's steps read from what other views already decided (FR-SWO1), so the panel never says otherwise.

A sweep of a real home found Start here's findings step taking every failed check of the latest assessment, most
severe first, with each rule's title: "the most severe is high: A CI pipeline is defined" for a pipeline that is
missing, and three findings to look at on a project whose assessment said "Nothing needs acting on now" (each was
filed as a change and decided). And a project whose tests ran from the wrong folder got no step at all, though Health
had the fix ready. So, by rule:

- **findings** are the assessment headline's own ``act_ids`` (kernel/assess_headline.py), in its priority order and
  in its words (what fails, not what should hold); none when it says nothing needs acting on; its gaps when only those
  are left;
- **health** is the first P1 or P2 fix of the suggestion hub for the project, from any area (kernel/fixes_hub.py,
  the same ranked list Rihma suggests and Ask Rihma's "what should I fix first?" lead with), such as running the
  tests the way the project itself does: the step says the area and the impact and opens its one confirmation
  (``fixes_apply``). Tests that cannot run here with no fix of Rihma's (kernel/test_gap.py) go before another area's
  P2, never before a real failure; Health's own P2 goes before another area's P2. Another area's P2 follows the
  project's first own steps and still takes the last step shown (kernel/start_here.py), never pushed out by them.
  Asked for one check (``health_fix(project, "tests")``), it is Health's own fix for that check.

Reading only.
"""

from __future__ import annotations

from typing import Any

PRESSING = ("P1", "P2")


def _route(pid: str, view: str) -> str:
    return f"#/p/{pid}/{view}"


def _clip(text: str, limit: int = 120) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def _headline(project: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    from kernel.assess_cards import view

    v = view(project)
    return v.get("headline") or {}, {c.get("id"): c for c in (v.get("latest") or {}).get("checks") or []}


def top_findings(project: Any, n: int = 3) -> list[dict[str, Any]]:
    """What the latest assessment says is worth acting on now, in its priority order, each said as what fails."""
    from kernel.assess_headline import said

    head, checks = _headline(project)
    rows = [checks[i] for i in head.get("act_ids") or [] if i in checks][:n]
    return [{"id": c.get("id"), "title": _clip(said(c)), "severity": c.get("severity"),
             "perspective": c.get("perspective")} for c in rows]


def findings_step(project: Any, step: Any, n: Any) -> dict[str, Any] | None:
    """Look at the findings worth acting on now, or close the assessment's gaps; None when nothing needs acting on."""
    top = top_findings(project)
    route = _route(project.pid, "assessment")
    if not top:
        gaps = _headline(project)[0].get("gaps")
        return step("findings", "Close the assessment's gaps", _clip(gaps, 300), route, None) if gaps else None
    first = top[0]
    sev = f"{first['severity']}: " if first.get("severity") else ""
    return step("findings", f"Look at the top {n(len(top), 'finding')} worth acting on",
                f"the first by priority is {sev}{first['title']}; check each is real before acting on it",
                route, None, findings=top)


def _health_fix(project: Any, check: str | None) -> dict[str, Any] | None:
    """The first fix Health has ready for the project that keeps a check (``check``, or any) from measuring it."""
    from kernel import health_fixes

    try:
        fixes = health_fixes.provide(project.factory, project)
    except (OSError, ValueError, KeyError):
        return None
    ready = sorted((f for f in fixes if f.priority in PRESSING
                    and (check is None or health_fixes.fits(f, project.pid, check))), key=lambda f: f.priority)
    if not ready:
        return None
    from kernel.fixes_hub import impact

    fix = ready[0].only([project.pid])
    return fix.as_dict() | {"impact": impact(fix)}


def _hub_fixes(project: Any) -> list[dict[str, Any]]:
    """The hub's pressing fixes for the project, from any area, most important first (kept by the hub)."""
    from kernel import fixes_hub

    try:
        rows = fixes_hub.suggest(project.factory, project)
    except (OSError, ValueError, KeyError):
        return []
    return [r for r in rows if r.get("priority") in PRESSING]


def health_fix(project: Any, check: str | None = None) -> dict[str, Any] | None:
    """The fix Start here leads with (P1 or P2), or None: for one ``check``, Health's own fix for it; else the
    hub's first P1 for the project from any area, then Health's own P2 (what keeps its checks from measuring it,
    listed by the hub or measured since), then the hub's first. Within one priority the hub orders by id, so
    Health's own P2 is chosen here, never left behind another area's."""
    own = _health_fix(project, check)
    if check is not None:
        return own
    hub = _hub_fixes(project)
    first = next((r for r in hub if r["priority"] == "P1"), None)
    if first is not None:
        return first
    if own is not None:
        return next((r for r in hub if r["id"] == own["id"]), own)
    return hub[0] if hub else None


def leads(step: dict[str, Any]) -> bool:
    """Whether a fix step goes before the project's own work: a real failure (P1), Health's own fix, or tests that
    cannot run here (a step with no fix of Rihma's); another area's P2 does not."""
    fix = step.get("fix") or {}
    return not fix or fix.get("priority") == "P1" or str(fix.get("area") or "health") == "health"


def _area_said(fix: dict[str, Any]) -> str:
    """Who suggests the fix, in the step's words: Health says, else the area suggests."""
    area = str(fix.get("area") or "health")
    if area == "health":
        return "Health says"
    return area.replace("_", " ").replace("-", " ").capitalize() + " suggests"


def health_step(project: Any, step: Any) -> dict[str, Any] | None:
    """The hub's first pressing fix as a step, with the area that suggests it and its impact: its confirmation
    opens right here; elsewhere it leads to Rihma suggests on the Overview, where the same fix is listed."""
    from kernel.health_causes import of

    fix = health_fix(project)
    if fix is None or (fix["priority"] != "P1" and fix.get("area") != "health"):
        # tests that cannot run here and no fix of Rihma's covers them: the person's step (FR-NXT1), before another
        # area's gap, never before a real failure
        from kernel.test_gap import gap

        g = gap(project)
        if g is not None or fix is None:
            return None if g is None else step("health_fix", g["title"], g["why"], g["route"], g["control"])
    cause = of(str(fix.get("cause") or "").split(":", 1)[0])
    why = f"{cause.title}: {cause.means}" if cause else (fix.get("evidence") or {}).get("said") or fix["title"]
    from kernel.say_join import clause

    said = clause(why[0].lower() + why[1:])
    impact = f" ({fix['impact']})" if fix.get("impact") else ""
    return step("health_fix", fix["title"], f"{_area_said(fix)} {said}{impact}", _route(project.pid, "overview"),
                "fixes_apply", fix=fix)


__all__ = ["findings_step", "health_fix", "health_step", "leads", "top_findings"]
