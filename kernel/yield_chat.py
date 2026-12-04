"""Ask Rihma about capacity, by rule from the records (FR-F1, FR-QTA1; kernel/yield_sched.py, kernel/shared_quota.py).

- "how is capacity shared?", "what does the yield scheduler propose?", "which lanes would grow?": the proposal per lane
  (verified progress per euro, reliability), the mode in force (platform-wide, or a project's own) and the pool;
- "which model is most reliable for building?", "how reliable is <model>?": the Beta-Binomial reliability per role,
  model and work class; under five gated runs it is said as not measured;
- "apply the capacity proposal", "switch capacity to shadow", "... for Shop": one signed ``set_capacity_mode``
  proposed to IT (or in a solo home); another persona is told it is IT's;
- "who holds the GPU box?", "is a shared quota set?": the shared leases (who, since when), or that none is set;
- "share the gpu-box with 2 slots": one signed ``set_capacity_quota`` proposed to IT.

Take me there opens the capacity panel on Agent operations (capacity_panel).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "set_capacity_mode": ("Set capacity to shadow or applied", "POST", "/api/capacity/mode", ("mode",),
                          ("mode", "project"), "capacity_mode"),
    "set_capacity_quota": ("Set the shared quota", "POST", "/api/capacity/quota", ("resource", "slots"),
                           ("resource", "slots", "shared"), "capacity_quota"),
}
ROUTE = "#/agentops"
VIEW = re.compile(r"\b(how is (the )?capacity (shared|split|used)|yield scheduler|capacity (proposal|plan)|"
                  r"which lanes? would (grow|shrink)|lane capacity|verified progress per (euro|dollar))\b", re.I)
RELIABLE = re.compile(r"\b(which model is (the )?(most )?reliable"
                      r"( for (the )?(?P<role>builder|verifier|analyst|scout)s?)?|"
                      r"how reliable is (?P<model>[\w.:/-]+)|model reliability)\b", re.I)
MODE = re.compile(r"\b(apply the capacity proposal|switch capacity to (?P<mode>shadow|applied)|capacity (to|in) "
                  r"(?P<mode2>shadow|applied)( mode)?)\b(\s+(for|in|on) (?P<name>[\w .'-]{2,60}?))?\s*\??\s*$", re.I)
QUOTA = re.compile(r"\b(who holds the (gpu|shared)|shared (quota|lease)s?|is a shared quota set)\b", re.I)
SET_QUOTA = re.compile(r"\bshare the (?P<res>[a-z0-9][a-z0-9._-]{0,40}) with (?P<n>\d{1,2}) slots?\b", re.I)


def _shape(text: str, propose: list[dict[str, Any]], control: str = "capacity_panel") -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": ROUTE, "control": control},
            "propose": propose or [{"action": "open", "args": {"route": ROUTE}, "why": "Take me there"}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["capacity"]}


def _may(factory: Any, persona: str) -> bool:
    from kernel import teams
    from kernel.yield_sched import SETTERS

    return persona in SETTERS or teams.is_solo(factory)


def _view(factory: Any) -> dict[str, Any]:
    from kernel import yield_sched

    got = yield_sched.read(factory)
    s = got["setting"]
    own = ", ".join(f"{p}: {m}" for p, m in s["projects"].items())
    lines = [got["line"], f"Mode: {s['mode']} platform-wide ({'set by IT' if s['scope'] == 'platform' else 'default'})"
             + (f"; per project: {own}" if own else "") + f". Pool: {got['pool']['fixed']} lanes, "
             f"proposed {got['pool']['proposed']}, at most {got['pool']['max']}."]
    for r in sorted(got["lanes"], key=lambda r: r["proposed"] - r["used"], reverse=True)[:5]:
        y = "not measured" if r["yield"] is None else f"{r['yield']} verified per unit spent"
        lines.append(f"- {r['title']} {r['role']} on {r['model']}: {r['used']} -> {r['proposed']} ({r['why']}; {y}).")
    return _shape("\n".join(lines), [])


def _reliable(factory: Any, model: str | None, role: str | None = None) -> dict[str, Any]:
    from kernel import yield_sched

    rows = yield_sched.read(factory)["reliability"]
    if model:
        rows = [r for r in rows if model.lower() in r["model"].lower()]
    if role:   # "which model is reliable for builders?": that role's lanes only
        rows = [r for r in rows if str(r["role"]).lower().startswith(role.lower())]
    if not rows:
        return _shape("Not measured: no gated agent run " + (f"on {model} " if model else "")
                      + (f"as {role} " if role else "") + "in 30 days.", [])
    lines = []
    for r in rows[:6]:
        if r["measured"]:
            lines.append(f"- {r['model']} ({r['role']}, {r['work_class']}): {round(r['mean'] * 100)}% of gates passed"
                         f" (90% between {round(r['low'] * 100)} and {round(r['high'] * 100)}%, {r['trials']} runs).")
        else:
            lines.append(f"- {r['model']} ({r['role']}, {r['work_class']}): not measured yet, {r['why']}.")
    return _shape("Reliability per model, from gate verdicts:\n" + "\n".join(lines), [])


def _mode(factory: Any, question: str, m: re.Match[str], persona: str) -> dict[str, Any]:
    from kernel import assistant_ops
    from kernel.assistant_howto import named_project

    mode = (m.group("mode") or m.group("mode2") or "applied").lower()
    named = named_project(factory, question, None) if m.group("name") else None
    if m.group("name") and named is None:     # never a platform-wide change for a person who meant one project
        return _shape(f"No project called {m.group('name').strip()}; say which, or leave it out for platform-wide.", [],
                      "capacity_mode")
    if not _may(factory, persona):
        return _shape(f"Capacity is IT's setting, not {persona.replace('_', ' ')}'s: switch persona, or ask IT. "
                      "The proposal stays readable here.", [], "capacity_mode")
    args = {"mode": mode, **({"project": named.pid} if named is not None else {})}
    where = f"for {named.meta.get('title') or named.pid}" if named is not None else "platform-wide"
    p = assistant_ops.proposal(factory, "set_capacity_mode", args, persona=persona,
                               summary=f"Capacity {mode} {where}, signed")
    text = (f"I can set capacity to {mode} {where}, signed by you and recorded with the proposal of now. "
            + ("Applied lets the lane pool take the proposed size, bounded by GF_LANES_MAX." if mode == "applied"
               else "Shadow only proposes; nothing in the lanes changes."))
    return _shape(text, [p] if p else [], "capacity_mode")


def _quota(factory: Any) -> dict[str, Any]:
    from kernel import shared_quota

    v = shared_quota.view(factory)
    if not v["configured"]:
        return _shape(v["said"], [], "capacity_quota")
    lines = [v["said"]]
    for r in v["resources"]:
        who = "; ".join(f"{'this home' if h['mine'] else h['home']} ({h['holder']}, {h['for_s']}s)"
                        for h in r["holders"]) or "nobody"
        lines.append(f"- {r['resource']}: {r['taken']} of {r['slots'] or 'unlimited'} slots taken: {who}.")
    return _shape("\n".join(lines), [], "capacity_quota")


def _set_quota(factory: Any, m: re.Match[str], persona: str) -> dict[str, Any]:
    from kernel import assistant_ops

    if not _may(factory, persona):
        return _shape(f"A shared quota is IT's setting, not {persona.replace('_', ' ')}'s: switch persona, or ask IT.",
                      [], "capacity_quota")
    res, n = m.group("res").lower(), int(m.group("n"))
    p = assistant_ops.proposal(factory, "set_capacity_quota", {"resource": res, "slots": n}, persona=persona,
                               summary=f"Share {res} with {n} slot(s), signed")
    return _shape(f"I can share {res} with {n} slot(s) among the homes on this machine, split fairly by yield; signed "
                  "by you. A shared folder must be set (RIHMA_SHARED_QUOTA, or name one on the panel).",
                  [p] if p else [], "capacity_quota")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Capacity: the proposal, reliability, the mode, the shared quota; None when not asked."""
    q = str(question or "")
    if m := SET_QUOTA.search(q):
        return _set_quota(factory, m, persona)
    if m := MODE.search(q):
        return _mode(factory, q, m, persona)
    if QUOTA.search(q):
        return _quota(factory)
    if m := RELIABLE.search(q):
        return _reliable(factory, m.group("model"), m.group("role"))
    if VIEW.search(q):
        return _view(factory)
    return None


__all__ = ["OPS", "answer"]
