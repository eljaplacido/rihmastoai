"""Start here's steps read from what other views already decided (FR-SWO1), so the panel never says otherwise.

A sweep of a real home found Start here's findings step taking every failed check of the latest assessment, most
severe first, with each rule's title: "the most severe is high: A CI pipeline is defined" for a pipeline that is
missing, and three findings to look at on a project whose assessment said "Nothing needs acting on now" (each was
filed as a change and decided). And a project whose tests ran from the wrong folder got no step at all, though Health
had the fix ready. So, by rule:

- **findings** are the assessment headline's own ``act_ids`` (kernel/assess_headline.py), in its priority order and
  in its words (what fails, not what should hold); none when it says nothing needs acting on; its gaps when only those
  are left;
- **health** is the first P1 or P2 fix Health has ready for the project (kernel/health_fixes.py), such as running the
  tests the way the project itself does: the step opens its one confirmation (``fixes_apply``).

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


def health_fix(project: Any, check: str | None = None) -> dict[str, Any] | None:
    """The first fix Health has ready for the project that keeps a check (``check``, or any) from measuring it
    (P1 or P2), or None."""
    from kernel import health_fixes

    try:
        fixes = health_fixes.provide(project.factory, project)
    except (OSError, ValueError, KeyError):
        return None
    ready = sorted((f for f in fixes if f.priority in PRESSING
                    and (check is None or health_fixes.fits(f, project.pid, check))), key=lambda f: f.priority)
    return ready[0].only([project.pid]).as_dict() if ready else None


def health_step(project: Any, step: Any) -> dict[str, Any] | None:
    """Health's ready fix as a step: its confirmation opens right here; elsewhere it leads to Rihma suggests on the
    Overview, where the same fix is listed."""
    from kernel.health_causes import of

    fix = health_fix(project)
    if fix is None:              # tests that cannot run here and no fix of Rihma's: the person's step (FR-NXT1)
        from kernel.test_gap import gap

        g = gap(project)
        return None if g is None else step("health_fix", g["title"], g["why"], g["route"], g["control"])
    cause = of(str(fix.get("cause") or "").split(":", 1)[0])
    why = f"{cause.title}: {cause.means}" if cause else (fix.get("evidence") or {}).get("said") or fix["title"]
    from kernel.say_join import clause

    said = clause(why[0].lower() + why[1:])
    return step("health_fix", fix["title"], f"Health says {said}", _route(project.pid, "overview"),
                "fixes_apply", fix=fix)


__all__ = ["findings_step", "health_fix", "health_step", "top_findings"]
