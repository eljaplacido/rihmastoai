"""People in the loop as a governance area (FR-GOV1, FR-HITL1; M-244): do the people who must answer answer in time,
and is each check family's level as the stages need?

Read from kernel/hitl.py (its levels, the open asks and who has not answered) and the enforcement levels per stage
(kernel/enforcement.py), by rule, writing nothing:

- **a required family's answers** (``answers:<family>``): delivery waits on its open asks, so an ask unanswered past
  a day (the nudges' first step, kernel/hitl_nudge.py) needs a look and one past three days (escalated) is failing;
  none open, or all younger, is as it should be;
- **a family left at advise** (``level:<family>``) where a stage reviews or holds that family's changes: its asks
  never hold delivery, so the people who must answer may not be asked in time. A gap, with Rihma's fix (require it,
  ``govern.hitl.<family>``, one per family, through the cockpit's own ``hitl_enforce`` route);
- **nothing set up** (``configured``): no ask was ever put, no family has a level and no stage reviews: not measured,
  said with how to start, never a zero.

Each row links to People in the loop (``#/p/<pid>/loop``) and rests on ``hitl.json``.
"""

from __future__ import annotations

from typing import Any

from kernel.govern import item, link

LATE_H = 24          # as kernel/hitl_nudge.py's first step: an ask a day old is late
OVERDUE_H = 72       # the escalation step: past it, the answer is failing
REVIEWS = ("require_review", "enforce")
ENV_WORDS = {"dev": "development", "test": "testing", "prod": "production"}


def _reviewed(factory: Any, project: Any) -> dict[str, list[str]]:
    """Each check family a stage reviews or holds, with those stages (kernel/enforcement.py levels in force)."""
    from kernel import enforcement as ke

    out: dict[str, list[str]] = {}
    for c in ke.grid(factory, project):
        if c["level"] in REVIEWS:
            out.setdefault(c["family"], []).append(ENV_WORDS.get(c["env"], c["env"]))
    return out


def _configured(project: Any, reviewed: dict[str, list[str]]) -> bool:
    from kernel import hitl

    platform = hitl.settings(project.factory).get("enforcement") or {}
    return bool(reviewed) or bool(platform) or project.path(hitl.FILE).exists()


def _who(rows: list[dict[str, Any]]) -> str:
    from kernel import hitl

    names = dict.fromkeys(str(r.get("person") or hitl.persona_word(r["persona"])).lower() for r in rows)
    return ", ".join(list(names)[:3])


def _answers(project: Any, lv: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """A required family: are its open asks answered in time?"""
    fam, label = lv["family"], lv["label"]
    here = link(project.pid, "loop")
    should = "each required ask answered within a day"
    common: dict[str, Any] = {"href": here, "source": "hitl.json", "ask": "who hasn't answered?"}
    if not rows:
        return item(f"answers:{fam}", f"{label} answers", "ok", "required; nothing waits on an answer", should,
                    why=f"{label} is required ({lv['set_in']}): delivery waits on its open asks, and none is open.",
                    **common)
    oldest = max(r["hours"] for r in rows)
    state = "failing" if oldest >= OVERDUE_H else "look" if oldest >= LATE_H else "ok"
    ids = ", ".join(r["id"] for r in rows[:3])
    now = f"{len(rows)} open ask{'s' * (len(rows) != 1)}, the oldest {round(oldest)} h, waiting on {_who(rows)}"
    late = "" if state == "ok" else (" Nudge who has not answered, or answer it in People in the loop."
                                     if state == "look" else " Escalated: delivery has waited over three days.")
    return item(f"answers:{fam}", f"{label} answers", state, now, should, count=len(rows),
                why=f"{label} is required ({lv['set_in']}), so delivery waits on {ids}.{late}",
                **(common | ({"ask": "nudge who has not answered"} if state != "ok" else {})))


def _advised(project: Any, lv: dict[str, Any], stages: list[str]) -> dict[str, Any]:
    fam, label = lv["family"], lv["label"]
    where = " and ".join(dict.fromkeys(stages))
    return item(f"level:{fam}", f"{label} level", "gap", f"advised; {where} reviews or holds its changes",
                "required where a stage reviews or holds the family", href=link(project.pid, "loop"),
                source="hitl.json", fix=f"govern.hitl.{fam}", args={"family": fam, "level": "require"},
                ask=f"require {fam} answers",
                why=f"Enforcement reviews or holds {fam} changes in {where}, but its asks only advise: delivery does "
                    f"not wait on the {lv['persona'].replace('_', ' ')} who must answer. Rihma sets {fam} to require "
                    "for this project.")


def items(factory: Any, project: Any) -> list[dict[str, Any]]:
    """The area's items on the project; none on Rihmasto's own records."""
    from kernel import hitl

    if project.pid.startswith("_"):
        return []
    reviewed = _reviewed(factory, project)
    open_rows = hitl.who_has_not_answered(project)
    out = []
    for lv in hitl.levels(project):
        if lv["level"] == "require":
            out.append(_answers(project, lv, [r for r in open_rows if r["family"] == lv["family"]]))
        elif lv["family"] in reviewed:
            out.append(_advised(project, lv, reviewed[lv["family"]]))
    if out:
        return out
    here = link(project.pid, "loop")
    if not _configured(project, reviewed):
        return [item("configured", "People in the loop", "not_measured", "nothing set up: no ask, no family level",
                     "the families a stage reviews required, and their asks answered in time", href=here,
                     ask="who hasn't answered?",
                     why="No question, decision or request for feedback was put to anyone here, and no check family "
                         "is advised or required: there is nothing to measure yet. Put an ask in People in the loop, "
                         "or set a family to require.")]
    waiting = len(open_rows)
    return [item("configured", "People in the loop", "ok",
                 f"every family advises; {waiting} open ask{'s' * (waiting != 1)}",
                 "the families a stage reviews required, and their asks answered in time", href=here,
                 source="hitl.json", ask="who hasn't answered?", count=waiting or None,
                 why="No stage reviews or holds a check family, so advising is enough; open asks are reminded and "
                     "never hold delivery.")]


__all__ = ["items"]
