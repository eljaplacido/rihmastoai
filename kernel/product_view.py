"""The product owner's view: goals, then epics, then requirements, rolled up from their criteria (FR-ROL1-AC-2).

Until now a product owner read the project as a business owner did; nothing gathered the criteria and their
verification up to what the product is for. Here, from the records:

- **goals**: the project's goal in its canon (``canon/goal.md``), then each goal an epic names (kernel/epics.py
  ``goal``); an epic that names none serves the project's goal;
- **epics** under each goal (the canon's and the project's own, kernel/epics_own.py), then the **requirements**
  under each, each with its acceptance state: its criteria counted as verified, held out, claimed, failing or not
  measured (kernel/status.py ``evidence``);
- the **roll-up** per goal and per epic: the same counts over everything under it, with ``measured`` false and why
  when nothing under it has a criterion yet, never a 0 that reads as a result;
- the **backlog order**: the requirements not verified yet, by priority (must, should, could, then the rest), each
  with its epic and its next open task;
- what **waits on the product owner**: epics ready to accept (every criterion verified), epics that do not qualify
  yet, and the cards a product owner decides (the plan's approval among them).

Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import epics as kepics
from kernel.epics_accept import STATES, criteria, evidence_rows

PRIORITY = {"must": 0, "should": 1, "could": 2, "won't": 4, "wont": 4}
PO = "product_owner"


def _counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in STATES}
    out = {"counts": counts, "total": len(rows), "measured": bool(rows)}
    if not rows:
        out["why"] = "no criterion rests on anything under it yet"
    return out


def _req(r: dict[str, Any], every: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [x for x in every if x["requirement"] == r["id"]]
    tasks = r.get("tasks") or []
    open_task = next((t for t in tasks if t.get("lane") != "done"), None)
    state = ("not_measured" if not rows else "failing" if any(x["state"] == "failing" for x in rows)
             else "verified" if all(x["state"] in ("verified", "held_out") for x in rows) else "claimed")
    return {"id": r["id"], "statement": r.get("statement"), "priority": r.get("priority"), "state": state,
            "criteria": [{"id": x["criterion"], "state": x["state"]} for x in rows], **_counts(rows),
            "tasks": [{"id": t["id"], "lane": t.get("lane")} for t in tasks],
            "next_task": {"id": open_task["id"], "lane": open_task.get("lane")} if open_task else None}


def _epic(e: dict[str, Any], every: list[dict[str, Any]]) -> dict[str, Any]:
    reqs = [_req(r, every) for r in e.get("requirements") or []]
    rows = [x for x in every if x["requirement"] in {r["id"] for r in reqs}]
    return {"id": e["id"], "title": e["title"], "source": e.get("source", "canon"), "goal": e.get("goal") or "",
            "owner": e.get("owner"), "state": e.get("state"), "qualified": e.get("qualified"),
            "missing": e.get("missing") or [], "linked_to": e.get("linked_to"), "file": e.get("file"),
            "line": e.get("line"), "requirements": reqs, **_counts(rows),
            **({"criteria": e.get("criteria"), "accepted": e.get("accepted")} if e.get("source", "canon") == "canon"
               else {})}         # a canon epic's Accept on Product, as on the Board's Epics (FR-S2-AC-6)


def _place(goals: list[dict[str, Any]], e: dict[str, Any]) -> None:
    """Put an epic under the goal it names (a new goal when none has those words), else the project's goal."""
    said = str(e.get("goal") or "").strip()
    if not said:
        goals[0]["epics"].append(e)
        return
    target = next((g for g in goals if g["text"].lower() == said.lower()), None)
    if target is None:
        target = {"id": f"G-{len(goals)}", "text": said, "source": "epic", "written": True, "epics": []}
        goals.append(target)
    target["epics"].append(e)


def _goals(project: Any, epics: list[dict[str, Any]], every: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from kernel.start_here import _goal

    own_goal = _goal(project)
    goals: list[dict[str, Any]] = [{"id": "G-0", "text": own_goal or "the project's goal is not written yet",
                                    "source": "canon", "written": bool(own_goal), "epics": []}]
    for e in epics:
        if not (e["source"] == "own" and e.get("linked_to")):     # a linked own epic shows under its canon epic
            _place(goals, e)
    for g in goals:
        held = {r["id"] for e in g["epics"] for r in e["requirements"]}
        g.update(_counts([x for x in every if x["requirement"] in held]))
    return goals


def _backlog(epics: list[dict[str, Any]], loose: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = [(r, e["id"]) for e in epics if e["source"] == "canon" for r in e["requirements"]]
    rows += [(r, None) for r in loose]
    seen: dict[str, dict[str, Any]] = {}
    for r, eid in rows:
        if r["state"] != "verified" and r["id"] not in seen:
            seen[r["id"]] = {"id": r["id"], "statement": r["statement"], "priority": r["priority"],
                             "state": r["state"], "epic": eid, "next_task": r["next_task"]}
    order = sorted(seen.values(), key=lambda x: (PRIORITY.get(str(x["priority"] or "").lower(), 3),
                                                 x["epic"] is None, x["id"]))
    return [dict(x, rank=i + 1) for i, x in enumerate(order)]


def _waits(project: Any, epics: list[dict[str, Any]], every: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from kernel.canon import Canon

    out = []
    for e in epics:
        if e["source"] != "canon" or e.get("state") == "accepted":
            continue
        c = criteria(project, {"requirements": [r["id"] for r in e["requirements"]]}, every)
        if c["measured"] and not c["gaps"]:
            out.append({"kind": "accept_epic", "id": e["id"], "what": f"accept {e['id']} {e['title']}: every "
                        f"criterion under it is verified", "route": f"#/p/{project.pid}/board",
                        "control": "epic_accept"})
        elif not e.get("qualified"):
            out.append({"kind": "qualify_epic", "id": e["id"], "what": f"{e['id']} does not qualify yet: "
                        + "; ".join(e["missing"]), "route": f"#/p/{project.pid}/board", "control": "epic_link"})
    try:
        cards = Canon(project).cards(state="open", persona=PO)
    except (OSError, ValueError):
        cards = []
    out += [{"kind": c["kind"], "id": c["id"], "what": str(c.get("title") or c["kind"])[:200],
             "route": f"#/p/{project.pid}/inbox/{c['id']}", "control": "decide"} for c in cards[:30]]
    return out


def product(project: Any) -> dict[str, Any]:
    """Goals, epics and requirements with their roll-up, the backlog order and what waits on the product owner."""
    tree = kepics.tree(project)
    every = evidence_rows(project)
    epics = [_epic(e, every) for e in tree["epics"]]
    loose = [_req(r, every) for r in tree.get("unlinked") or []]
    goals = _goals(project, epics, every)
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "goals": goals,
            "unlinked": loose, "backlog": _backlog(epics, loose), "waits": _waits(project, epics, every),
            "roll_up": _counts(every), "deciders": list(kepics.DECIDERS), "own": tree.get("own"),
            "epic_links": tree.get("epic_links")}


__all__ = ["product"]
