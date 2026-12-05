"""Ask Rihma, by rule, about what waits on a decision and about batches running across projects (FR-DEC1).

The natural questions of Inbox, Decide what matters and Jobs, answered from the records (kernel/decide_queue.py,
kernel/batch_jobs.py), never from a model's guess:

- "which decisions wait on me?", "what has waited longest?", "how long have my decisions waited?": what waits,
  blocking first by cause, the longest waits against the inbox target, and what Rihma can settle; with Rihma's
  proposal to confirm (``apply_decisions``) when there is one;
- "settle what you can", "apply your proposals", "decide the rest for me": the same proposal, for the open project
  or every project, to confirm once;
- "which standing rules are in force?", "is this audit only?": per project whether decisions are only audited and
  traced (every one waits for a person) or applied by a rule, and the balanced rule where the agent actions' load
  advises it;
- "what is the batch doing?", "how far are the fixes?", "stop the batch": the batches running now and the last ones,
  item by item, and a stop to confirm.

A question the decision triage already answers ("triage", "assume the rest", "what blocks work",
kernel/neverlost_chat.py) is left to it. Nothing is written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.status_chat import _out

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "apply_decisions": ("Let Rihma settle what its rules can decide", "POST", "/api/decide/apply", (),
                        ("project", "keys", "skip"), "decide_apply"),
    "cancel_batch": ("Stop the batch after the item that runs now", "POST", "/api/jobs/batches/cancel", ("batch",),
                     ("batch",), "batch_cancel"),
}
WAITING = re.compile(r"\b(?:which|what) decisions?\b.{0,30}\bwait|"
                     r"\bdecisions?\b.{0,20}\b(?:wait(?:s|ing|ed)?|pending)\b|"
                     r"\b(?:waited|waiting) (?:the )?longest\b|\boldest (?:decision|card|wait)\b|\blongest wait\b|"
                     r"\bhow long\b.{0,40}\bwait", re.I)
SETTLE = re.compile(r"\bsettle (?:what|the rest|them|my|these|those)\b|\bapply (?:your|rihma'?s|the) proposals?\b|"
                    r"\bsettle (?:all |every |the |its |open |waiting )*decisions?\b|"
                    r"\bdecide (?:the rest|what you can) for me\b|\bgo (?:on|ahead) with your proposals?\b|"
                    r"\b(?:which|what|how many) decisions? (?:can|could) (?:you|rihma) (?:take|make|settle|decide)\b",
                    re.I)
RULES = re.compile(r"\b(?:which|what) standing rules?\b|\bstanding rules? (?:in force|are on|everywhere|across)\b|"
                   r"\baudit (?:only|and trace)\b|\b(?:decided|approved) by (?:a )?rule\b", re.I)
BATCH = re.compile(r"\bbatch(?:es)?\b.{0,30}\b(?:doing|running|progress|done|did|status|left|stop|cancel|halt)\b|"
                   r"\b(?:running|last|which|what) batch(?:es)?\b|\bhow far (?:are|is) (?:the )?(?:fixes|decisions)\b|"
                   r"\bwhat did (?:rihma'?s |the )?(?:fixes|batch|decisions) do\b|"
                   r"\b(?:stop|cancel|halt) (?:the |this |that |a )?(?:running )?batch\b", re.I)
STOP = re.compile(r"\b(?:stop|cancel|halt)\b", re.I)
SHOWN = 3
# Rihma's proposals in the reader's words (cockpit/static/decidequeue.js says them the same way).
VERDICT_SAID = {"assume": "go on with their suggested answer", "defer": "deferred until they matter",
                "approve": "low-risk agent actions approved", "defer_convention": "Rihmasto's own convention items set "
                                                                                    "aside",
                "reject_stale": "items from an old plan turned down",
                "accept_current": "accepted as the project's own files say"}


def _scope(project: Any) -> Any:
    return project if project is not None and not project.pid.startswith("_") else None


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/triage" if project is not None else "#/decide"


def _apply_proposal(factory: Any, project: Any, persona: str, q: dict[str, Any]) -> dict[str, Any] | None:
    from kernel import assistant_ops

    if not q["proposal"]["count"]:
        return None
    args = {"keys": q["proposal"]["keys"], **({"project": project.pid} if project is not None else {})}
    n = q["proposal"]["count"]
    summary = (f"Settle {n} decision{'s' if n != 1 else ''} in {q['projects'][0]['title']}" if project is not None
               else f"Settle {n} decision{'s' if n != 1 else ''}: {per_project(q['proposal'])}")
    return assistant_ops.proposal(factory, "apply_decisions", args, persona=persona, project=project, summary=summary)


def per_project(p: dict[str, Any], most: int = 6) -> str:
    """'Alpha 12, Beta 4' (at most ``most`` named, then '+N more'): the proposal's count per project (ASK1-AC-32)."""
    rows = p.get("by_project") or []
    said = ", ".join(f"{r['title']} {r['count']}" for r in rows[:most])
    return said + (f", +{len(rows) - most} more" if len(rows) > most else "")


def _longest(q: dict[str, Any]) -> str:
    rows = sorted((i for i in q["items"] if i["source"] != "repo" and i["wait_h"] is not None),
                  key=lambda i: -(i["wait_h"] or 0))[:SHOWN]
    if not rows:
        return ""
    said = [f"{i['project_title']} {i['ref']} ({i['wait_said']}, {'blocks work' if i['blocking'] else 'not blocking'})"
            for i in rows]
    return " Longest waiting: " + "; ".join(said) + "."


def _queue(factory: Any, project: Any, persona: str, holding: tuple[str, ...] | None) -> dict[str, Any]:
    """The queue for the person asking: every persona they hold when viewing everything, else the one asked as."""
    from kernel import decide_queue

    return decide_queue.queue(factory, project, persona=persona,
                              holding_of=(lambda pid: holding) if holding else None)


def waiting_answer(factory: Any, project: Any, persona: str,
                   holding: tuple[str, ...] | None = None) -> dict[str, Any]:
    q = _queue(factory, project, persona, holding)
    missing = f" {q['missing'][0]['said']}" if q["missing"] else ""
    propose = [_apply_proposal(factory, project, persona, q)]
    return _out(q["said"] + _longest(q) + missing, _route(project),
                "decide_apply" if q["proposal"]["count"] else "triage_open", propose, decide=q["stats"])


def settle_answer(factory: Any, project: Any, persona: str,
                  holding: tuple[str, ...] | None = None) -> dict[str, Any]:
    q = _queue(factory, project, persona, holding)
    p = q["proposal"]
    if not p["count"]:
        return _out("Nothing Rihma's rules can decide waits here: " + q["said"], _route(project), "triage_open")
    kinds = "; ".join(f"{n} {VERDICT_SAID.get(v, v.replace('_', ' '))}" for v, n in p["by_verdict"].items())
    many = len(p["projects"])
    stays = [i for i in q["items"] if i["source"] != "repo" and not (i["proposal"] and i["yours"])]
    among = ", among them" if len(stays) > SHOWN else ""
    kept = (f" {len(stays)} stay with you{among}: "
            + "; ".join(f"{i['project_title']} {i['ref']} ({i['stays'] or i['why']})" for i in stays[:SHOWN])
            + ".") if stays else ""
    each = f": {per_project(p)}" if many > 1 else ""
    text = (f"I can settle {p['count']} decision{'s' if p['count'] != 1 else ''} in {many} project"
            f"{'s' if many != 1 else ''}{each} ({kinds}). Each is signed with your name and recorded where it "
            f"lives.{kept} "
            "Confirm below, or untick any item on the Decide page first.")
    return _out(text, _route(project), "decide_apply", [_apply_proposal(factory, project, persona, q)])


def rules_answer(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops, decide_queue, decide_score

    q = decide_queue.queue(factory, project, persona=persona)
    apply = [s for s in q["projects"] if s["rules"]["mode"] == "apply"]
    audit = [s for s in q["projects"] if s["rules"]["mode"] == "audit"]
    lines = [f"{s['title']}: " + "; ".join(
        ([f"agent actions up to {s['rules']['max_risk']} risk by {s['rules']['id']} ({s['rules']['by']}) until "
          f"{str(s['rules']['until'])[:10]}"] if s["rules"]["active"] else [])
        + [f"{', '.join(d['kinds'])} delegated by {d['by']} ({d['id']})" for d in s["rules"]["delegations"]])
        for s in apply]
    text = (f"{len(audit)} project{'s' if len(audit) != 1 else ''} only audit and trace: every decision waits for a "
            "person and nothing is decided by a rule." + (" Applied by a rule: " + " | ".join(lines) + "." if lines
                                                            else " No project applies a standing rule now."))
    advised = [s for s in audit if decide_score._advise_rule(factory.project(s["project"]))]
    propose = [assistant_ops.proposal(factory, "approval_rules", {"project": s["project"], "preset": "balanced",
                                                                  "reason": "agent actions piled up"},
                                      persona=persona, project=factory.project(s["project"]),
                                      summary=f"A balanced rule for agent actions in {s['title']}")
               for s in advised[:SHOWN]]
    if advised:
        text += (f" Agent actions pile up in {len(advised)}: a balanced rule would approve the low-risk ones in your "
                 "name.")
    return _out(text, _route(project), "act_auto", propose)


def batch_answer(factory: Any, question: str, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops, batch_jobs

    live = batch_jobs.live(factory)
    running = [b for b in live if b["state"] == "running"]
    if not live:
        past = batch_jobs.past(factory, 1)
        last = (f" The last one recorded: {past[0]['batch']} by {past[0]['person']} {past[0]['did']} "
                f"{len(past[0]['applied'])} and left {len(past[0]['left'])} ({past[0]['record']} on Rihmasto's "
                "own ledger).") if past else ""
        return _out("No batch runs now and none ran since the cockpit started." + last, "#/jobs", "batch_cancel")
    said = [f"{b['title']}: {b['steps_done']} of {b['steps_total']} items, {b['state']}"
            + (f", now {b['now']}" if b["state"] == "running" else "")
            + (f"; failed or left: {b['counts']['failed'] + b['counts']['skipped']}"
               if b["counts"]["failed"] + b["counts"]["skipped"] else "") for b in live[:SHOWN]]
    propose = []
    if running and STOP.search(question):
        propose = [assistant_ops.proposal(factory, "cancel_batch", {"batch": running[0]["id"]}, persona=persona,
                                          summary=f"Stop {running[0]['title'].lower()} after the item that runs now")]
    return _out(" | ".join(said) + ". Each item is on Jobs with what it did and its record.", "#/jobs",
                "batch_cancel", propose)


def answer(factory: Any, question: str, project: Any, persona: str,
           holding: tuple[str, ...] | None = None) -> dict[str, Any] | None:
    """The answer by rule when the question is about waiting decisions, settling them, standing rules or batches."""
    from kernel.neverlost_chat import _TRIAGE

    q = str(question or "")
    if _TRIAGE.search(q):        # the decision triage's own question (kernel/neverlost_chat.py)
        return None
    scope = _scope(project)
    if BATCH.search(q):
        return batch_answer(factory, q, persona)
    if SETTLE.search(q):
        return settle_answer(factory, scope, persona, holding)
    if RULES.search(q):
        return rules_answer(factory, scope, persona)
    if WAITING.search(q):
        return waiting_answer(factory, scope, persona, holding)
    return None


__all__ = ["OPS", "answer", "batch_answer", "rules_answer", "settle_answer", "waiting_answer"]
