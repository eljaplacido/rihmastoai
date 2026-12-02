"""Ask Rihma's "is it healthy?", "what fails?" and "which checks fail?" from the project's one state (FR-PST1).

"Is it healthy?" says what the header's Track pill, the Track view, Insights and the status line say
(kernel/project_state.py): not healthy only when the state is at risk or off track, with every reason named (the
failing checks with their evidence and fix, the plan's reasons and the cards that say the work fell short, the open
incidents); a value to look at, a check that could not measure and a policy that worked as intended are said apart,
never as failures. The next step is the one that clears the first reason: the failing check's fix, the incident's
first remedy, or the card to decide.
"""

from __future__ import annotations

import re
from typing import Any

_CARD = re.compile(r"C-\d+(?!\w)")
_THEIRS = ("checks", "incidents")      # reasons said with their own detail below, not as plain lines


def _remedy(factory: Any, incident: dict[str, Any]) -> str | None:
    """The first remedy Rihmasto offers for an incident (kernel/immune.py), other than investigating it."""
    from kernel import immune

    try:
        offered = immune.offered(factory, incident)["remedies"]
    except (KeyError, OSError, ValueError):
        return None
    return next((r.get("label") for r in offered if r.get("kind") != "investigate"), None)


def _step(factory: Any, pid: str, c: dict[str, Any], risk: list[dict[str, Any]],
          others: list[dict[str, str]]) -> tuple[str, str, str, str]:
    """(the next step said, its route, its control, its button) for the first reason."""
    if c["failing"]:
        r = c["failing"][0]
        fix = str((r.get("cause") or {}).get("fix") or "read the evidence, fix what it names and press Run now")
        return (f"{r['label']}: {fix.rstrip('.')}", f"#/p/{pid}/checks?explain={r['check']}", "health_run",
                f"Explain {r['label']}")
    if risk:
        i = risk[0]
        return (f"open {i['id']} on Incidents and press \"{remedy}\"" if (remedy := _remedy(factory, i)) else
                f"open {i['id']} on Incidents and press Investigate: it reads the trace and proposes a fix",
                f"#/p/{pid}/incidents", "incidents_open", f"Open {i['id']}")
    card = next((m.group(0) for o in others if o["figure"] in ("blocking", "cards")
                 and (m := _CARD.match(o["why"]))), None)    # "C-0003: ..." or "C-0003 (question) has waited ..."
    if card:
        return f"decide {card} on Decide", f"#/p/{pid}/inbox/{card}", "decide", f"Decide {card}"
    return (f"open Track and act on \"{others[0]['why']}\"" if others else "open Track",
            f"#/p/{pid}/track", "track_settings", "Open Track")


def _its_incident(project: Any, row: dict[str, Any]) -> str:
    """A failing check's own open incident, named once on its line (the check says it, kernel/project_state.py)."""
    from kernel.health_chat import _look_incident

    iid = _look_incident(project, str(row.get("check")))
    return f" (incident {iid})" if iid else ""


def _apart(c: dict[str, Any], st: dict[str, Any]) -> list[str]:
    """What is said apart from failures: values to look at, setup gaps and notices."""
    from kernel.health_chat import _gap_lines

    out = []
    if c["look"]:
        out.append("To look at (not failures): " + "; ".join(
            f"{r['label']}: {(r.get('cause') or {}).get('title') or 'needs a look'}" for r in c["look"][:3]) + ".")
    if c["gaps"]:
        out.append("Not measured (setup gaps, not failures): " + "; ".join(_gap_lines(c["gaps"])[:3]) + ".")
    out += [f"Notice: {n['why']}." for n in st["notices"] if n["figure"] == "incidents"][:2]
    return out


def answer(factory: Any, project: Any, failures_only: bool) -> dict[str, Any] | None:
    """The answer from the one state, or None when nothing is at risk (the calm answers say that)."""
    from kernel import project_state
    from kernel.health_chat import _check_line, _out

    st = project_state.state(project)
    if not st["risky"]:
        return None
    c = project_state.checks(project)
    risk, _ = project_state.incidents(project)
    pid, title = project.pid, project.meta.get("title") or project.pid
    word = st["state"].replace("_", " ")
    others = [r for r in st["reasons"] if r["figure"] not in _THEIRS]
    parts = [f"{title} is not healthy: {word}." if not failures_only else f"On {title} ({word}):"]
    if c["failing"]:
        parts.append("Failing: " + "; ".join(_check_line(r) + _its_incident(project, r) for r in c["failing"][:4])
                     + ".")
    if others:
        parts.append(("At risk: " if not c["failing"] else "Also: ") + "; ".join(o["why"] for o in others[:4]) + ".")
    if risk:
        from kernel.say_join import clause, short, tidy  # cut on a word, never mid-bracket (SW-ask-8)

        parts.append(tidy("Open incidents: " + "; ".join(f"{i['id']} {clause(short(i.get('summary'), 120))}"
                                                         for i in risk[:3]) + "."))
    said, route, control, button = _step(factory, pid, c, risk, others)
    text = " ".join(parts + _apart(c, st) + [f"Next step: {said}."])
    return _out(text, route, control, button, pid, ["checks", "incidents", "track"])


def failing_checks(project: Any) -> dict[str, Any]:
    """"Which checks fail?": the failing checks first, each with its evidence and fix, then values to look at and
    setup gaps (never as failures), then the suggested checks not on yet; the next step clears the first."""
    from kernel import project_state
    from kernel.health_chat import _check_line, _checks, _out

    c = project_state.checks(project)
    pid, title = project.pid, project.meta.get("title") or project.pid
    if not c["enabled"]:
        return _checks(project)
    head = ("Failing on " + title + ": " + "; ".join(_check_line(r) for r in c["failing"][:4]) + "."
            if c["failing"] else f"No check on {title} fails now.")
    suggest = _checks(project)["answer"]
    text = " ".join([head, *_apart(c, {"notices": []}), suggest.split(". Next step:")[0].rstrip(".") + "."])
    if c["failing"]:
        said, route, control, button = _step(project.factory, pid, c, [], [])
    elif c["look"] or c["gaps"]:
        r = (c["look"] or c["gaps"])[0]
        said = f"{r['label']}: {str((r.get('cause') or {}).get('fix') or 'run it again').rstrip('.')}"
        route, control, button = f"#/p/{pid}/checks?explain={r['check']}", "health_run", f"Explain {r['label']}"
    else:
        return _out(f"{head} {suggest}", f"#/p/{pid}/checks", "health_enable", "Open its Health", pid, ["checks"])
    return _out(f"{text} Next step: {said}.", route, control, button, pid, ["checks"])
