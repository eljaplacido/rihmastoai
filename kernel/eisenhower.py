"""What to do first, per persona: a project's open work in an Eisenhower matrix (FR-ROL1-AC-1).

The owner's acceptance list asks for views per role that say what to do, not only what there is. Every open thing
a person could act on is read from the records, by rule (no model), and put where its signals say:

- **the open work**: the project's own items on the organic board (kernel/organic_board.py), the development
  board's tasks (kernel/devboard.py), the decisions waiting on the persona (the Inbox), the assessment's open
  findings, the open incidents, and the assumptions coming due;
- **urgent** when it blocks a task or the next step, a gate round failed on it, it is an open incident, an
  assumption is due, or it is older than ``OLD_DAYS`` days;
- **important** when it is under an epic or a goal, its severity is high or critical, it is on the next step's path
  (kernel/devbrief.py), or it is the persona's own kind of work;
- **do now** (urgent and important), **schedule** (important), **delegate** (urgent), **drop** (neither). Each item
  carries its reasons and the route that opens it. An item whose urgency cannot be read (no date, nothing it
  blocks) is **not measured**, with why, and never forced into a quadrant.

Reading writes nothing.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.graph_records import object_of as _d

OLD_DAYS = 14
DUE_DAYS = 3
MAX_ITEMS = 300
QUADRANTS = ("do", "schedule", "delegate", "drop")
QUADRANT_WORDS = {"do": "Do now", "schedule": "Schedule", "delegate": "Delegate", "drop": "Drop"}
HIGH = ("high", "critical")
# Each persona's own kind of work: important to them even when nothing else says so.
OWN = {"developer": ("task", "own", "finding"), "it": ("incident", "finding"), "operations": ("incident",),
       "compliance": ("finding",), "product_owner": ("decision", "assumption", "own"),
       "business_owner": ("decision", "assumption"), "ai_architect": ("finding",)}
URGENT_RULES = ("it blocks a task or the next step", "a gate round failed on it", "an incident is open",
                f"an assumption is due within {DUE_DAYS} days", f"it is older than {OLD_DAYS} days")
IMPORTANT_RULES = ("it is under an epic or a goal", "its severity is high or critical", "it is on the next step's path",
                   "it is the persona's own kind of work")


def _when(stamp: Any) -> dt.datetime | None:
    text = str(stamp or "").strip().replace("Z", "+00:00")
    try:
        at = dt.datetime.fromisoformat(text) if text else None
    except ValueError:
        return None
    if at is not None and at.tzinfo is None:
        at = at.replace(tzinfo=dt.UTC)
    return at


def _item(kind: str, iid: str, title: str, route: str, *, at: Any = None, urgent: list[str] | None = None,
          important: list[str] | None = None, source: str = "") -> dict[str, Any]:
    return {"id": iid, "kind": kind, "title": str(title or iid)[:240], "route": route, "at": at,
            "urgent_why": list(urgent or []), "important_why": list(important or []), "source": source or kind}


# -- the open work, read from each place --------------------------------------------------------------------

def _organic(project: Any) -> list[dict[str, Any]]:
    from kernel import project_scan

    doc = project_scan.latest(project) or {}
    out = []
    for c in doc.get("cards") or []:
        if not isinstance(c, dict) or c.get("old") or c.get("column") == "done":
            continue
        src = _d(c.get("source"))
        out.append(_item("own", str(c.get("id")), (f"{c['code']} " if c.get("code") else "") + str(c.get("title")),
                         f"#/p/{project.pid}/board", at=c.get("at"),
                         urgent=["it is blocked"] if c.get("blocked") else [],
                         important=[f"it is under the epic {c['epic']}"] if c.get("epic") else [],
                         source=str(src.get("said") or "the project's own work list")))
    return out


def _tasks(project: Any, board: dict[str, Any], path: set[str]) -> list[dict[str, Any]]:
    out = []
    for c in board.get("cards") or []:
        if c.get("kind") != "task" or c.get("lane") == "done":
            continue
        urgent, important = [], []
        if c.get("lane") == "blocked":
            urgent.append(f"it is blocked: {c.get('why')}")
        last = (c.get("gates") or [{}])[-1]
        if last.get("verdict") and last.get("verdict") != "passed":
            urgent.append(f"gate round {last.get('round')} failed on it")
        if c.get("epics"):
            important.append("it is under " + ", ".join(c["epics"]))
        if c["id"] in path:
            important.append("it is on the next step's path")
        out.append(_item("task", c["id"], f"{c['id']} {c.get('title')}", c.get("open") or f"#/p/{project.pid}/tasks",
                         at=c.get("last"), urgent=urgent, important=important, source="the development board"))
    return out


def _decisions(project: Any, persona: str, blocking: set[str], task_ids: set[str]) -> list[dict[str, Any]]:
    from kernel.canon import Canon

    try:
        cards = Canon(project).cards(state="open", persona=persona)
    except (OSError, ValueError):
        return []
    out = []
    for c in cards:
        refs = _d(c.get("refs"))
        urgent = []
        if c["id"] in blocking or c.get("blocking") or refs.get("task") in task_ids:
            urgent.append("it blocks " + (str(refs.get("task")) if refs.get("task") else "the work"))
        important = ["it rests on " + ", ".join(refs["requirements"])] if refs.get("requirements") else []
        out.append(_item("decision", c["id"], f"{c['id']} {c.get('title') or c['kind']}",
                         f"#/p/{project.pid}/inbox/{c['id']}", at=c.get("created"), urgent=urgent,
                         important=important, source="the Inbox"))
    return out


def _findings(project: Any) -> list[dict[str, Any]]:
    from kernel import assess, assess_precise

    try:
        latest = assess_precise.overlay(project, assess.load(project)) if assess.history(project) else {}
    except (LookupError, OSError, ValueError):
        return []
    out = []
    for c in (latest or {}).get("checks") or []:
        if c.get("verdict") != "failed" or assess_precise.is_noise(c):     # marked not relevant, for later
            continue
        sev = str(c.get("severity") or "")
        out.append(_item("finding", str(c.get("id")), str(c.get("title") or c.get("key")),
                         f"#/p/{project.pid}/assessment", at=(latest or {}).get("at"),
                         important=[f"its severity is {sev}"] if sev in HIGH else [], source="the assessment"))
    return out


def _incidents(project: Any) -> list[dict[str, Any]]:
    from kernel import incidents

    try:
        rows = incidents.incidents(project.factory, pid=project.pid)
    except (OSError, ValueError):
        return []
    return [_item("incident", i["id"], f"{i['id']} {i.get('summary') or i.get('kind')}",
                  f"#/p/{project.pid}/incidents/{i['id']}", at=i.get("opened"),
                  urgent=["an incident is open"], source="incidents") for i in rows
            if i.get("state") not in incidents.DONE]


def _assumptions(project: Any, today: dt.date) -> list[dict[str, Any]]:
    from kernel.canon import Canon

    try:
        rows = Canon(project).assumptions("open")
    except (OSError, ValueError):
        return []
    out = []
    for a in rows:
        try:
            due = dt.date.fromisoformat(str(a.get("due")))
        except ValueError:
            continue
        if (due - today).days <= DUE_DAYS:
            said = "overdue since" if due < today else "due on"
            out.append(_item("assumption", a["id"], f"{a['id']} {a.get('text')}", f"#/p/{project.pid}/assumptions",
                             at=a.get("created"), urgent=[f"an assumption is {said} {due.isoformat()}"],
                             source="assumptions"))
    return out


# -- the matrix ------------------------------------------------------------------------------------------------

def _path(board: dict[str, Any], persona: str) -> tuple[set[str], set[str]]:
    """The tasks on the next step's path and the cards that block that step (kernel/devbrief.py, by rule)."""
    from kernel.devbrief import blocking, next_step

    try:
        step = next_step(board, persona)
    except (KeyError, IndexError, TypeError, ValueError):
        return set(), set()
    task = next((c for c in board.get("cards") or [] if c["id"] == step.get("task")), None)
    path = {str(step["task"])} if step.get("task") else set()
    path |= set((task or {}).get("depends_on") or [])
    return path, {b["card"] for b in blocking(board, step)} | ({step["card"]} if step.get("card") else set())


def _judged(it: dict[str, Any], persona: str, now: dt.datetime) -> dict[str, Any]:
    at = _when(it["at"])
    age = (now - at).days if at is not None else None
    if age is not None and age > OLD_DAYS:
        it["urgent_why"].append(f"it is {age} days old")
    if it["kind"] in OWN.get(persona, ()) or it["kind"] == "decision":
        it["important_why"].append(f"it is the {persona.replace('_', ' ')}'s own kind of work")
    urgent = bool(it["urgent_why"]) if (it["urgent_why"] or age is not None) else None
    important = bool(it["important_why"])
    it.update(age_days=age, urgent=urgent, important=important)
    if urgent is None:
        it["quadrant"] = None
        it["why"] = "no date and nothing it blocks: its urgency cannot be read"
        return it
    it["quadrant"] = ("do" if important else "delegate") if urgent else ("schedule" if important else "drop")
    it["why"] = "; ".join(it["urgent_why"] + it["important_why"]) or (
        f"nothing urgent or important: younger than {OLD_DAYS} days, under no epic, not the persona's own")
    return it


def matrix(project: Any, persona: str) -> dict[str, Any]:
    """The open work of ``project`` for ``persona`` in four quadrants, each item with its reasons and route."""
    from kernel.devboard import board as dev_board

    b = dev_board(project)
    path, blocking = _path(b, persona)
    task_ids = {c["id"] for c in b.get("cards") or [] if c.get("kind") == "task"}
    now = project.factory.clock.now()
    items = (_decisions(project, persona, blocking, task_ids) + _incidents(project) + _tasks(project, b, path)
             + _findings(project) + _assumptions(project, now.date()) + _organic(project))[:MAX_ITEMS]
    judged = [_judged(it, persona, now) for it in items]
    quadrants: dict[str, list[dict[str, Any]]] = {q: [] for q in QUADRANTS}
    for it in judged:
        if it["quadrant"]:
            quadrants[it["quadrant"]].append(it)
    for q in quadrants.values():
        q.sort(key=lambda x: (-(len(x["urgent_why"]) + len(x["important_why"])), -(x["age_days"] or 0)))
    unread = [it for it in judged if it["quadrant"] is None]
    return {"project": project.pid, "persona": persona, "quadrants": quadrants, "not_measured": unread,
            "counts": {**{q: len(v) for q, v in quadrants.items()}, "not_measured": len(unread)},
            "words": QUADRANT_WORDS, "rules": {"urgent": list(URGENT_RULES), "important": list(IMPORTANT_RULES),
                                               "older_than_days": OLD_DAYS, "due_within_days": DUE_DAYS},
            "next_path": sorted(path), "measured": bool(judged),
            **({} if judged else {"why": "nothing is open on this project for this persona",
                                  "how": "scan the project, compile its tasks, or wait for a decision to come"})}


__all__ = ["OLD_DAYS", "QUADRANTS", "QUADRANT_WORDS", "matrix"]
