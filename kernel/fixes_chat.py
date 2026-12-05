"""Ask Rihma, by rule, for "what should I fix first?" (F2, FR-FIX1), across every project or within one.

The answer is the suggestion hub's ranked fixes (kernel/fixes_hub.py): each with its impact ("P1, a real failure,
on 3 projects") and its evidence in numbers, the first ones proposed as ``apply_fixes`` for the person to confirm:
one confirmation applies a fix to every project it fits, a critical one is proposed for one project only. Within a
project that has an assessment, its findings to fix first follow (kernel/assess_priority.py), as before; with no
fix to suggest there, the assessment's answer is the whole answer. Nothing is written until a person confirms.

A confirmed ``apply_fixes`` from here runs in the background (``background: true``): the answer says it runs on
Jobs with the batch's id, and "is my fix batch done?" is answered from the batch itself (kernel/batch_jobs.py):
how far it is and what runs now, or how it ended, what it applied and what it left. "Stop suggesting X" is
kernel/fixes_dismiss.py's rule, tried first. A project the question names ("what should I fix first on Shop?") is the
answer's scope (FR-STA1-AC-16); "my fix queue", "what should I fix first as IT?" is the persona's queue
(kernel/fix_queue_chat.py, FR-FIX1-AC-9).
"""

from __future__ import annotations

import re
from typing import Any

from kernel import fix_queue_chat

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "apply_fixes": ("Apply Rihma's suggested fixes", "POST", "/api/fixes/apply", ("fixes",),
                    ("fixes", "projects", "skip", "background"), "fixes_apply"),
}
ASKS = re.compile(
    r"\b(fix first|first to fix|what (should|do|can|must) (i|we) fix|which fixes|what needs fixing|"
    r"where (do|should) (i|we) start fixing|what does rihma suggest|rihma suggests|suggested fixes|"
    r"mitä korjaan|korjaa\w* ensin)\b", re.I)
# The word fix is required: "is my batch of decisions done?" is kernel/decide_chat.py's, over every batch kind.
BATCH = re.compile(r"\b(fix(es)? batch|batch of fixes|(are|is) (my|the) fixes)\b.{0,40}\b(done|finished|ended|over|"
                   r"ready|running|going|through|status|applied|dismissed)\b|"
                   r"\bhow (is|far is|far along is) (my|the|our|last) fix(es)? batch\b", re.I)
SHOWN = 5        # fixes named in the answer
PROPOSED = 3     # of them, proposed to apply


def asks(question: str, in_project: bool = False) -> bool:
    """Whether the question asks what to fix first (in a project, also any assessment priority question)."""
    from kernel import assess_priority

    q = str(question or "")
    return bool(ASKS.search(q)) or (in_project and assess_priority.asks_priorities(q))


def _proposal(factory: Any, row: dict[str, Any], persona: str, project: Any) -> dict[str, Any] | None:
    from kernel import assistant_ops

    pids = row["projects"][:1] if row["critical"] else row["projects"]
    n = len(pids)
    summary = f"{row['title']}: {n} project{'s' if n != 1 else ''}" + (" (critical: on its own)" if row["critical"]
                                                                        else "")
    return assistant_ops.proposal(factory, "apply_fixes", {"fixes": [row["id"]], "projects": pids,
                                                           "background": True},
                                  persona=persona, project=project, summary=summary)


def _line(row: dict[str, Any]) -> str:
    ev = row.get("evidence") or {}
    said = f": {ev['said']}" if ev.get("said") else ""
    return f"{row['rank']}. {row['title']} ({row['impact']}){said}"


def answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    """The ranked fixes with the first ones proposed; None when the question is not this rule's."""
    from kernel import assess_priority, fixes_dismiss, fixes_hub
    from kernel.learn import FACTORY_PID

    here = _named(factory, question, project) or (project if project is not None and project.pid != FACTORY_PID
                                                  else None)
    stop = fixes_dismiss.answer(factory, question, project, persona)      # "stop suggesting X" (FR-FIX1)
    if stop is not None or BATCH.search(str(question or "")):
        return stop or batch_answer(factory)
    if fix_queue_chat.asks(question):                     # a persona's fix queue (FR-FIX1-AC-9)
        return fix_queue_chat.answer(factory, question, here, persona)
    if not asks(question, here is not None):
        return None
    assessed = assess_priority.answer(here) if here is not None and assess_priority.asks_priorities(question) \
        else None
    rows = fixes_hub.suggest(factory, here)
    if rows:
        return _ranked(factory, here, rows, persona, assessed)
    return assessed if here is not None else _shape(NOTHING, "#/projects", [], [])


def _named(factory: Any, question: str, project: Any) -> Any:
    """The project the question names ("what should I fix first on Shop?"), so the answer is that project's
    (FR-STA1-AC-16); None when it names none."""
    from kernel.assistant_howto import named_project

    found = named_project(factory, question, None if project is None else project.pid)
    return found if found is not None and not found.pid.startswith("_") and found is not project else None


NOTHING = ("Nothing to fix that Rihma knows of across your projects right now. Each area (Health, Automations, "
           "signals, agents, Insights) suggests its fixes here as it finds them.")


def _ranked(factory: Any, here: Any, rows: list[dict[str, Any]], persona: str,
            assessed: dict[str, Any] | None) -> dict[str, Any]:
    """The ranked fixes in words, the first ones proposed; an assessment's own answer after them."""
    where = f"in {here.meta.get('title') or here.pid}" if here is not None else "across your projects"
    head = f"Rihma suggests, {where}, most important first ({len(rows)} in all):"
    text = "\n".join([head, *(_line(r) for r in rows[:SHOWN])])
    propose = [p for p in (_proposal(factory, r, persona, here) for r in rows[:PROPOSED]) if p]
    route = f"#/p/{here.pid}/overview" if here is not None else "#/projects"
    if assessed:
        return assessed | {"answer": text + "\n\n" + assessed["answer"], "fixes": rows[:SHOWN],
                           "propose": [*propose, *(assessed.get("propose") or [])]}
    return _shape(text + "\nConfirm one below: it is applied to every project it fits, signed once, and runs on "
                  "Jobs while you go on.", route, propose, rows[:SHOWN])


def _shape(text: str, route: str, propose: list[Any], rows: list[Any]) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": "fixes_apply"}, "propose": propose,
            "dropped": [], "sources": [], "by": "rule", "matches": ["fixes_apply"], "fixes": rows}


def _ids(rows: list[str], n: int = 3) -> str:
    return ", ".join(r.replace("@", " on ") for r in rows[:n]) + (f" and {len(rows) - n} more" if len(rows) > n else "")


def batch_answer(factory: Any) -> dict[str, Any]:
    """How the batch of fixes runs now, or how the last one ended, from Jobs' own read (kernel/batch_jobs.py)."""
    from kernel import batch_jobs

    live = next((b for b in batch_jobs.live(factory) if b["kind"] == "fixes"), None)
    if live is not None and live["state"] == "running":
        return _shape(f"Batch {live['id']} ({live['title']}) is {live['steps_done']} of {live['steps_total']} items "
                      f"in. Now: {live['now']}. Take me there follows it on Jobs, where Stop the batch stops it after "
                      "this item.", "#/jobs", [], []) | {"navigate": {"route": "#/jobs", "control": "batch_cancel"}}
    past = next((b for b in batch_jobs.past(factory) if b["kind"] == "fixes"), None)
    if past is None and live is None:
        return _shape("No batch of fixes has run yet. Ask \"what should I fix first?\" and confirm one: it runs on "
                      "Jobs.", "#/jobs", [], []) | {"navigate": {"route": "#/jobs", "control": None}}
    return _shape(_ended(live, past) + " Take me there opens Jobs.", "#/jobs", [], []) | {
        "navigate": {"route": "#/jobs", "control": None}}


def _ended(live: dict[str, Any] | None, past: dict[str, Any] | None) -> str:
    """How the last batch ended (its live end, while the cockpit runs) and its record: the record of that same
    batch (an apply batch FXB-, a dismissal FXD-), never an older one's; with no live end, the last record."""
    text = ""
    if live is not None:
        res = live.get("result") or {}
        text = (f"Batch {live['id']} ({live['title']}) ended {live['state']}: {res.get('applied', 0)} done, "
                f"{res.get('refused', 0)} refused, {res.get('held', 0)} held back.")
        left = [i for i in live["items"] if i["state"] in ("failed", "skipped")]
        text += (" Left: " + "; ".join(f"{i['label']}: {i['why']}" for i in left[:3]) + ".") if left else ""
        if past is not None and past["batch"] != res.get("batch"):
            past = None
    if past is not None:
        text += (f" Its record {past['batch']} ({past['record']}), signed by {past['person']}: "
                 f"{len(past['applied'])} {past.get('did') or 'applied'} ({_ids(past['applied'])})"
                 + (f", {len(past['left'])} left ({_ids(past['left'])})" if past["left"] else "") + ".")
    return text.strip()


__all__ = ["ASKS", "BATCH", "OPS", "answer", "asks", "batch_answer"]
