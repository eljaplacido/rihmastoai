"""Ask Rihma "what changed since last time?" by rule from the assessments (FR-INS2-AC-7): guide, don't describe.

"What changed since last time", "since the last assessment", "what is new in the assessment", "mikä muuttui": the
latest assessment against the one before (kernel/insights_since.py), with the counts, the first three new findings
and what was resolved. The next step is the first new finding on the project's Assessment; with fewer than two
assessments, running the assessment (``run_assessment``, confirmed and signed). Across projects, the projects that
changed, the most new findings first. It takes the person to the Insights lens that asks it. "Since I last looked"
stays the Review's (kernel/ask_state_more.py), and "since last run" the Board's (code changes).
"""

from __future__ import annotations

import re
from typing import Any

from kernel import insights_since
from kernel.work_structures import plural

ASK = re.compile(r"\b(what (has |have )?changed since (the |my |our )?last (time|assessment)|since the last "
                 r"assessment|what('s| is| was) new in (the|its|my|our) (latest )?assessments?|new findings since|"
                 r"mikä (on )?muuttunut|mikä muuttui)", re.I)
SHOWN = 3


def _lens(persona: str) -> str:
    from kernel import insights_lens

    own = insights_lens.lens_of(persona)
    return own if "since" in insights_lens.LENSES[own]["asks"] else "developer"


def _out(text: str, route: str, propose: list[dict[str, Any]], pid: str | None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": "insights_since"},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["insights_since"]}


def _open(route: str, why: str, pid: str | None) -> dict[str, Any]:
    return {"action": "open", "args": {"route": route}, "why": why, "project": pid}


def _project(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops

    pid = project.pid
    route = f"#/p/{pid}/insights?lens={_lens(persona)}"
    s = insights_since.since(project)
    title = project.meta.get("title") or pid
    if s["state"] != "measured":
        p = assistant_ops.proposal(factory, "run_assessment", {}, persona=persona, project=project,
                                   summary=f"Assess {title} now")
        text = (f"{title}: {s['line']} Next: {s['action']['label'].lower()}; the next one is compared with this "
                "one, and I can say what changed.")
        return _out(text, route, [p] if p else [_open(s["href"], s["action"]["label"], pid)], pid)
    lines = [f"{title}: {s['line']}"]
    lines += [f"- new: {i['title']} ({i['severity'] or 'unrated'}, {i['perspective'] or 'assessment'})"
              for i in s["new"][:SHOWN]]
    if s["resolved"]:
        more = f" and {len(s['resolved']) - SHOWN} more" if len(s["resolved"]) > SHOWN else ""
        lines.append("Resolved: " + ", ".join(i["title"] for i in s["resolved"][:SHOWN]) + more + ".")
    if s["new"]:
        lines.append(f"Next: open the first new finding on Assessment: {s['new'][0]['title']}.")
        return _out("\n".join(lines), route, [_open(s["href"], f"Open {s['new'][0]['title']}", pid)], pid)
    lines.append("Next: nothing new to act on; open Assessment for what is still open.")
    return _out("\n".join(lines), route, [_open(s["href"], "Open the assessment", pid)], pid)


def _across(factory: Any, persona: str) -> dict[str, Any]:
    from kernel import insights_lens

    q = insights_since.q_since(insights_lens.Ctx(factory, None, persona))
    lines = [q["answer"]] + [f"- {r['label']}: {r['value']} ({r['why']})" for r in q["rows"][:SHOWN + 2]]
    route = f"#/insights?lens={_lens(persona)}"
    act = q.get("action") or {}
    if act.get("href"):
        lines.append(f"Next: {act['label'].lower()}.")
    more = f" ({plural(len(q['rows']) - SHOWN - 2, 'more project')} on Insights)" if len(q["rows"]) > SHOWN + 2 else ""
    return _out("\n".join(lines) + more, route, [_open(act["href"], act["label"], None)] if act.get("href") else [],
                None)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """What changed since the last assessment, or None when the question is not that."""
    q = str(question or "")
    if not ASK.search(q):
        return None
    from kernel.insights_chat import _here

    here = _here(factory, project, q)
    return _project(factory, here, persona) if here is not None else _across(factory, persona)


__all__ = ["answer"]
