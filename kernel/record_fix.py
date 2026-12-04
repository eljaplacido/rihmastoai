"""What fixes a traced record (FR-DAT2-AC-3): the drill drawer's next step, by rule from the record's kind and state.

kernel/record_trail.py ``record`` says what an id names, where it is kept and its trail; ``fix`` says what moves it
on, so a person who traced a number lands on the act, not only on its history:

- an open question: **Answer it** (the card in the Inbox; the answer is the person's own words), or **Let Rihma
  assume** (the assistant action, proposed for a Confirm);
- an open card: **Decide it** in the Inbox; a stale decision: **Give it again** on its card;
- an open assumption: a link to it, to confirm or overturn (overdue said so);
- a task not merged: **Try it**; a requirement with no criterion: the spec view;
- an own source whose plans are old or never read: its own signed re-read (kernel/data_sources.py ``reread``);
- an assessment with open critical or high findings: its findings;
- a ledger record: **Open what it names** (the first id in its payload).

Anything else is ``{"none": why}`` ("nothing to fix: it is answered"). Reading writes nothing.
"""

from __future__ import annotations

import re
from typing import Any

ID = re.compile(r"\b((?:C|D|Q|A|T|AS|SRC)-\d{1,6})\b")
DONE_TASK = ("merged", "task_done", "task_marked_done", "try_confirmed")
SERIOUS = ("critical", "high")


def _go(label: str, why: str, href: str, control: str | None = None, **more: Any) -> dict[str, Any]:
    return {"label": label, "why": why, "href": href, **({"control": control} if control else {}), **more}


def _question(pid: str, ref: str, state: str, rec: dict[str, Any]) -> dict[str, Any]:
    if state != "open":
        return {"none": f"nothing to fix: it is {state or 'settled'}"}
    card = (rec.get("record") or {}).get("card")
    href = f"#/p/{pid}/inbox?card={card}" if card else f"#/p/{pid}/questions"
    return _go("Answer it", "an open question waits on a person's answer; or let Rihma assume and say so", href,
               "answer", also={"action": "let_rihma_assume", "args": {"question": ref}, "label": "Let Rihma assume"})


def _assumption(pid: str, ref: str, state: str, rec: dict[str, Any], today: str) -> dict[str, Any]:
    if state != "open":
        return {"none": f"nothing to fix: it is {state or 'settled'}"}
    due = str((rec.get("record") or {}).get("due") or "")
    late = bool(due) and due[:10] < today
    why = (f"overdue since {due[:10]}: confirm it or overturn it" if late else
           "an assumption the factory made: confirm it or overturn it" + (f" by {due[:10]}" if due else ""))
    return _go("Confirm or overturn it", why, f"#/p/{pid}/assumptions", "assume")


def _task(pid: str, ref: str, rec: dict[str, Any]) -> dict[str, Any]:
    if any(s.get("kind") in DONE_TASK for s in rec.get("trail") or []):
        return {"none": "nothing to fix: it is merged"}
    return _go("Try it", "a task not merged yet: try what was built, or open the task", f"#/p/{pid}/try", "try_build")


def _requirement(pid: str, rec: dict[str, Any]) -> dict[str, Any]:
    r = rec.get("record") or {}
    if r.get("acceptance") or r.get("criteria"):
        return {"none": "nothing to fix: it has its criteria"}
    return _go("Give it a criterion", "a requirement with no acceptance criterion cannot be tested", f"#/p/{pid}/spec",
               "comment")


def _source(project: Any) -> dict[str, Any]:
    from kernel import data_sources

    try:
        row = data_sources.one(project, "own_plans")
    except KeyError:
        return {"none": "nothing to fix: its own plans are not read here"}
    rr = row.get("reread")
    if row["state"] == "ok" or not rr:
        return {"none": f"nothing to fix: its own plans are {row['cell']}"}
    return _go(rr["label"], f"its own plans are {row['cell']}: read them again, signed", f"#/p/{project.pid}/context"
               f"?source=own_plans", rr["control"], op=rr["op"], path=rr["path"], method=rr["method"])


def _assessment(pid: str, ref: str, rec: dict[str, Any]) -> dict[str, Any]:
    by = ((rec.get("record") or {}).get("counts") or {}).get("by_severity") or {}
    n = sum(int(by.get(s) or 0) for s in SERIOUS)
    if not n:
        return {"none": "nothing to fix: no critical or high finding"}
    return _go("Open its findings", f"{n} critical or high finding{'s' if n != 1 else ''} wait on a fix",
               f"#/p/{pid}/assessment", "assessment_changes")


def _ledger(pid: str, rec: dict[str, Any]) -> dict[str, Any]:
    import json

    found = ID.search(json.dumps((rec.get("trail") or [{}])[0].get("payload") or {}, ensure_ascii=False))
    if found is None:
        return {"none": "nothing to fix: a ledger record is kept as it is; it names no record to open"}
    return _go(f"Open {found.group(1)}", "the record it names, with its own trail and what fixes it",
               f"#/p/{pid}/context?trace={found.group(1)}", "record_trail", ref=found.group(1))


def fix(project: Any, rec: dict[str, Any]) -> dict[str, Any]:
    """The next step for the record ``record_trail.record`` returned: {label, why, href, control, op?, path?, also?}
    or {none: why}."""
    pid, ref = project.pid, str(rec.get("ref") or "")
    state = str(rec.get("state") or "")
    by_kind = {
        "question": lambda: _question(pid, ref, state, rec),
        "card": lambda: _card(pid, ref, state),
        "decision": lambda: _decision(pid, state, rec),
        "assumption": lambda: _assumption(pid, ref, state, rec, project.factory.clock.stamp()),
        "task": lambda: _task(pid, ref, rec),
        "requirement": lambda: _requirement(pid, rec),
        "own source": lambda: _source(project),
        "assessment": lambda: _assessment(pid, ref, rec),
        "ledger record": lambda: _ledger(pid, rec),
    }
    step = by_kind.get(str(rec.get("kind") or ""))
    return step() if step else {"none": "nothing to fix here"}


def _card(pid: str, ref: str, state: str) -> dict[str, Any]:
    return (_go("Decide it", "an open card waits on a decision", f"#/p/{pid}/inbox?card={ref}", "decide")
            if state == "open" else {"none": f"nothing to fix: it is {state or 'decided'}"})


def _decision(pid: str, state: str, rec: dict[str, Any]) -> dict[str, Any]:
    card = (rec.get("record") or {}).get("card") or ""
    return (_go(f"Give it again on {card}", "a stale decision: what it decided on changed since", f"#/p/{pid}/inbox"
                + (f"?card={card}" if card else ""), "decide") if state == "stale"
            else {"none": "nothing to fix: it is decided and current"})


def proposal(factory: Any, project: Any, f: dict[str, Any], persona: str) -> dict[str, Any] | None:
    """The fix as an Ask Rihma proposal: its signed operation or action when it has one and the persona may, else
    Take me there to its place (``None`` when there is nothing to fix)."""
    if f.get("none"):
        return None
    if f.get("op"):
        from kernel import assistant_ops

        p = assistant_ops.proposal(factory, f["op"], {}, persona=persona, project=project, summary=f["label"])
        if p:
            return p
    also = f.get("also")
    if also:
        from kernel.assistant_rules import check_proposal

        p = {"action": also["action"], "args": dict(also["args"])}
        if not check_proposal(factory, project, persona, p):
            return p | {"persona": persona, "project": project.pid, "summary": also["label"]}
    return {"action": "open", "args": {"route": f["href"]}, "why": f["label"], "project": project.pid}


__all__ = ["fix", "proposal"]
