"""Ask Rihma on readiness (FR-RDY1-AC-3): "is this project ready", "what should it have", "now vs should for tests",
"why does it need CI", "set docs to basic for this project".

By rule, from the same rows the cockpit's Readiness card reads (kernel/readiness_score.py): each area's level now and
what it should have, with why (its profile and maturity) and where that is set (the shipped default, all projects or
this project). The answer ends with the next step from real state: the worst area's step, as Take me there. "Set
<area> to <level>" proposes the signed change (``set_readiness_expectation``) for this project, or for all projects
when the words say so; the person confirms it. Outside a project it answers across projects, worst first.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.readiness import AREA_WORD, AREAS, LEVELS

ASK = re.compile(r"\b(?:is (?:this|it|the) (?:project )?ready|readiness|how ready|ready for (?:production|a pilot)|"
                 r"what should (?:it|this project|the project) have|now vs should for|now versus should for|"
                 r"why does it need (?:tests|ci|docs|deploy\w*|security|structure)|"
                 r"what should (?:it|this project) have for)\b", re.IGNORECASE)
AREA_RE = re.compile(r"\b(tests?|ci|deploy\w*|docs?|documentation|security|structure)\b", re.IGNORECASE)
SET = re.compile(r"\b(?:set|make|change)\s+(?:the\s+)?(tests?|ci|deploy\w*|docs?|documentation|security|structure)"
                 r"\s+(?:expectation\s+)?(?:to|at)\s+(none|basic|solid|strict|inherit)\b", re.IGNORECASE)
ALL = re.compile(r"\b(?:for )?(?:all|every) projects?\b", re.IGNORECASE)
UNDO = re.compile(r"\bundo (?:the )?(?:last )?(?:readiness|expectation)", re.IGNORECASE)

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "set_readiness_expectation": ("Set what a project should have", "PUT", "/api/readiness/expectations",
                                  ("area", "level", "reason"), ("area", "level", "reason", "project"),
                                  "readiness_expect"),
    "undo_readiness_expectation": ("Undo the last change of what a project should have", "POST",
                                   "/api/readiness/expectations/undo", (), ("project",), "readiness_undo"),
}


def _area(word: str) -> str | None:
    w = word.lower()
    if w.startswith("test"):
        return "tests"
    if w.startswith("doc"):
        return "docs"
    if w.startswith("deploy"):
        return "deploy"
    return w if w in AREAS else None


PATHLIKE = re.compile(r"\S*[/\\]\S*")    # a folder or a link: its words are not the question's


def asks(question: str) -> bool:
    q = PATHLIKE.sub(" ", question or "")
    return bool(ASK.search(q) or SET.search(q) or UNDO.search(q))


def _out(text: str, nav: dict[str, Any] | None, propose: list[dict[str, Any]] | None = None,
         **more: Any) -> dict[str, Any]:
    return {"answer": text, "navigate": nav, "propose": propose or [], "dropped": [], "sources": [], "by": "rule",
            "matches": ["readiness"], **more}


def _line(r: dict[str, Any]) -> str:
    where = {"default": "shipped default", "home": "set for all projects", "project": "set for this project"}
    return (f"{r['word']}: now {r['now'] or 'not measured'}, should be {r['should']} ({where[r['source']]}"
            + (f": {r['reason']}" if r.get("reason") else "") + ")")


def _propose(factory: Any, project: Any, persona: str, args: dict[str, Any]) -> list[dict[str, Any]]:
    from kernel.assistant_ops import proposal
    from kernel.readiness_override import SETTERS

    if persona not in SETTERS:          # only a setter is offered the change (kernel/readiness_override.py)
        return []
    got = proposal(factory, "set_readiness_expectation" if "area" in args else "undo_readiness_expectation", args,
                   persona=persona, project=project)
    return [got] if got else []


def _set(factory: Any, question: str, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any]:
    from kernel import readiness_override as ro

    area, level = _area(m.group(1)) or "docs", m.group(2).lower()
    every = bool(ALL.search(question)) or project is None
    target = None if every else project
    seen = ro.preview(factory, target, area, level)
    args = {"area": area, "level": level, "reason": f"asked in Ask Rihma: {question.strip()[:200]}"}
    if not every:
        args["project"] = project.pid
    props = _propose(factory, project, persona, args)
    scope = "all projects" if every else "this project"
    text = (f"Proposed: {AREA_WORD[area]} should be {level} for {scope}. {seen['said']} Confirm it below; it is "
            "signed by you, recorded with your reason, and Undo puts it back. Nothing is gated by it.")
    if not props:
        text += f" You cannot confirm it as {persona.replace('_', ' ')}: a {', '.join(ro.SETTERS)} sets it."
    nav = {"route": f"#/p/{project.pid}/overview" if project is not None else "#/projects",
           "control": "readiness_expect" if props else "readiness"}
    return _out(text, nav, props, readiness_preview=seen)


def _worst(project: Any, rows: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """The area furthest under what it should have (a gap, else a look or not measured) and the step that raises it;
    what is not measured is read by the assessment."""
    worst = next((r for r in rows if r["state"] == "gap"), None) or next(
        (r for r in rows if r["state"] in ("look", "not_measured")), None)
    if worst is None:
        return None, None
    if worst["state"] == "not_measured":
        return worst, {"label": "Run the assessment", "route": f"#/p/{project.pid}/assessment",
                       "control": "run_assessment"}
    return worst, worst.get("next")


def _project(factory: Any, question: str, project: Any, persona: str = "developer") -> dict[str, Any]:
    from kernel import readiness_score

    t = readiness_score.table(factory, project)
    named = {_area(w) for w in AREA_RE.findall(question)} - {None}
    lines = [_line(r) for r in ([r for r in t["rows"] if r["area"] in named] or t["rows"])]
    why = f"It should have these as {t['family_why']}, at {t['maturity']} maturity."
    worst, nxt = _worst(project, t["rows"])
    step = " Nothing to raise now."
    nav = {"route": f"#/p/{project.pid}/overview", "control": "readiness"}
    if worst is not None and nxt is not None:
        step = (f" Next: {nxt['label']} ({worst['word']} is {worst['now'] or 'not measured'}, should be "
                f"{worst['should']}).")
        nav = {"route": nxt["route"], "control": nxt["control"]}
    text = t["said"] + " " + "; ".join(lines) + ". " + why + step + (
        " To change what it should have: say \"set docs to basic for this project\" (or for all projects).")
    props = []
    if nav["control"] == "run_assessment":    # what is not measured: the assessment reads it
        from kernel.assistant_ops import proposal

        props = [x for x in [proposal(factory, "run_assessment", {}, persona=persona, project=project)] if x]
    return _out(text, nav, props, readiness=t)


def _undo(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    from kernel import readiness_override as ro

    every = bool(ALL.search(question)) or project is None
    target = None if every else project
    where = "all projects" if every else "this project"
    route = f"#/p/{project.pid}/overview" if project is not None else "#/projects"
    if not ro.can_undo(factory, target):
        return _out(f"Nothing to undo for {where}: no change of what {where} should have is left to undo.",
                    {"route": route, "control": "readiness"})
    args = {"project": target.pid} if target is not None else {}
    props = _propose(factory, project, persona, args)
    if not props:
        return _out(f"You cannot undo what {where} should have as {persona.replace('_', ' ')}: "
                    f"a {', '.join(ro.SETTERS)} undoes it.", {"route": route, "control": "readiness"})
    return _out(f"Proposed: undo the last change of what {where} should have. Confirm it below.",
                {"route": route, "control": "readiness_undo"}, props)


def _across(factory: Any) -> dict[str, Any]:
    from kernel import readiness_score

    got = readiness_score.across(factory)
    rows = [p for p in got["projects"] if p.get("rows")]
    if not rows:
        return _out("No project to compare yet: adopt or start one, and Rihma reads its tests, CI, deploy, docs, "
                    "security and structure against what it should have.", {"route": "#/projects",
                                                                              "control": "adopt_project"})
    lines = [f"{p['title']}: {p['short']} of 6 areas under" for p in rows[:8]]
    first = rows[0]
    return _out("Readiness, worst first: " + "; ".join(lines) + ". Open a project to see each area now and what it "
                "should have.", {"route": f"#/p/{first['project']}/overview", "control": "readiness"},
                readiness_all=got)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel.learn import FACTORY_PID

    if not asks(question):
        return None
    project = None if project is not None and project.pid == FACTORY_PID else project
    who = persona or "developer"
    m = SET.search(question or "")
    if m and _area(m.group(1)):
        return _set(factory, question, project, who, m)
    if UNDO.search(question or ""):
        return _undo(factory, question or "", project, who)
    return _project(factory, question, project, who) if project is not None else _across(factory)


__all__ = ["LEVELS", "OPS", "answer", "asks"]
