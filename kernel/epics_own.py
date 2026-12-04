"""A project's own epics in the one linked work hierarchy (FR-S2-AC-4, FR-S2-AC-5).

A project brought in with a structure of its own keeps its epics in its own files: the scan (kernel/project_scan.py)
finds them (kernel/work_structures.py ``_epic``) and the items that name them. Until now they were only a group key
on the organic board. Here they join the epics of the canon (kernel/epics.py) as one hierarchy, per role:

- ``own`` reads the own epics and their items from the newest scan, each with its file and line; an item that names
  an epic its files do not declare still makes that epic (named only);
- ``merged`` adds them to ``epics.tree`` as ``source="own"`` nodes, each item resolved to the requirements (R-n in
  its words), the contract tasks (T-n, or the tasks resting on those requirements) and the commits that carry its
  code or its tasks, as the development board reads them; with the epic_links convention's level beside it;
- ``link_own`` links an own epic to a canon epic, or brings it in as a canon epic carrying its source, signed by a
  person as a business owner or product owner and recorded as ``epic_linked`` with ``source`` (file:line);
- ``findings`` is what the epic_links convention finds open (kernel/structure_policy.py): requirements and own
  items under no epic, and merged tasks under an epic nobody accepted yet.

Reading writes nothing. Nothing is written to the project's own files.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import epics as kepics
from kernel.graph_records import object_of as _d
from kernel.store import updating_json

REQ = re.compile(r"\bR-\d{1,6}\b")
TASK = re.compile(r"\bT-\d{1,6}\b")
PLAIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_:.-]{0,80}\Z")
CODE = r"[A-Za-z0-9][A-Za-z0-9_:.-]{0,80}"
MAX_EPICS = 200
NEVER = {"why": "this project was not scanned yet, so its own epics are not read",
         "how": "Scan this project (its Overview's status card): Rihma reads its own lists and epics where they are"}


def _slug(text: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:60]


def code_of(raw: dict[str, Any]) -> str:
    """An own epic's code: its own id when it is a plain id, else its title as a slug."""
    own = str(raw.get("id") or "").strip()
    return own if PLAIN.match(own) else _slug(own or raw.get("title"))


def _items(doc: dict[str, Any]) -> list[dict[str, Any]]:
    return [c for c in doc.get("cards") or [] if isinstance(c, dict) and _d(c.get("source")).get("kind") == "own"
            and not c.get("old")]


def _item_row(c: dict[str, Any]) -> dict[str, Any]:
    src = _d(c.get("source"))
    return {"id": c.get("id"), "code": c.get("code") or "", "title": c.get("title") or "", "status": c.get("status"),
            "column": c.get("column"), "owner": c.get("owner") or "", "epic": c.get("epic") or "",
            "path": src.get("path"), "line": src.get("line"), "root": src.get("root")}


def _names(raw: dict[str, Any], code: str) -> set[str]:
    return {str(x).strip().lower() for x in (raw.get("id"), raw.get("title"), code) if str(x or "").strip()}


def _declared(doc: dict[str, Any]) -> list[dict[str, Any]]:
    out, seen = [], set()
    for raw in (_d(doc.get("structure")).get("epics") or [])[:MAX_EPICS]:
        if not isinstance(raw, dict):
            continue
        code = code_of(raw)
        if code and code not in seen:
            seen.add(code)
            out.append({"code": code, "title": str(raw.get("title") or raw.get("id") or code), "owner": raw.get(
                "owner") or "", "stage": raw.get("stage") or "", "path": raw.get("path"), "line": raw.get("line"),
                "root": raw.get("root"), "names": _names(raw, code), "named_only": False})
    return out


def own(project: Any) -> dict[str, Any]:
    """The project's own epics with their items, and its own items under no epic, from the newest scan."""
    from kernel import project_scan

    doc = project_scan.latest(project)
    if doc is None:
        return {"scanned": False, "epics": [], "loose": [], **NEVER}
    epics = _declared(doc)
    items = [_item_row(c) for c in _items(doc)]
    for it in items:
        name = it["epic"].strip().lower()
        if not name:
            continue
        found = next((e for e in epics if name in e["names"]), None)
        if found is None:       # an item names an epic its files never declare: the epic is said by its items
            code = code_of({"id": it["epic"]})
            found = {"code": code, "title": it["epic"], "owner": "", "stage": "", "path": it["path"], "line": None,
                     "root": it["root"], "names": {name, code}, "named_only": True}
            epics.append(found)
        found.setdefault("items", []).append(it)
    out = [{k: v for k, v in e.items() if k != "names"} | {"items": e.get("items", [])} for e in epics]
    return {"scanned": True, "scan": doc.get("id"), "epics": out, "loose": [i for i in items if not i["epic"]]}


# -- the hierarchy --------------------------------------------------------------------------------------------

def links(project: Any) -> dict[str, str]:
    """Each own epic's code and the canon epic it is linked to (or brought in as)."""
    return {str(o.get("code")): e["id"] for e in kepics.epics(project) for o in e.get("own") or []
            if isinstance(o, dict) and o.get("code")}


def _commits_of(code: str, named: set[str], commits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The commits whose subject names the item's own code, or one of the tasks it names."""
    mark = re.compile(rf"(?<![\w-]){re.escape(code.upper())}(?![\w-])") if code else None
    return [c for c in commits if (mark and mark.search(c["subject"].upper())) or set(c["tasks"]) & named]


def _resolve(it: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    """An own item's requirements, tasks and commits, read from its code and words."""
    text = f"{it['code']} {it['title']}"
    reqs = sorted({r for r in REQ.findall(text) if r in ctx["reqs"]})
    named = {t for t in TASK.findall(text) if t in ctx["tasks"]}
    tasks = sorted(named | {row["id"] for r in reqs for row in ctx["rows"].get(r, [])})
    commits = _commits_of(it["code"] or "", named, ctx["commits"])
    return it | {"requirements": reqs, "tasks": [ctx["by_task"][t] for t in tasks if t in ctx["by_task"]]
                 or [{"id": t} for t in tasks],
                 "commits": [{k: c[k] for k in ("short", "author", "at", "subject", "on_main")} for c in commits[:8]],
                 "commits_total": len(commits)}


def _context(project: Any, tree: dict[str, Any], rows: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    from kernel.devboard import commits

    contract = _d(project.read("contract.json", None))
    found = commits(project)
    return {"reqs": set(tree.get("requirements") or []), "rows": rows,
            "tasks": {t["id"] for t in contract.get("tasks") or [] if isinstance(t, dict) and t.get("id")},
            "by_task": {r["id"]: r for rs in rows.values() for r in rs}, "commits": found.get("items") or []}


def _node(e: dict[str, Any], ctx: dict[str, Any], linked: dict[str, str], tree: dict[str, Any]) -> dict[str, Any]:
    items = [_resolve(it, ctx) for it in e["items"]]
    reqs = sorted({r for it in items for r in it["requirements"]})
    by_req = {r["id"]: r for x in tree["epics"] for r in x.get("requirements") or []}
    by_req.update({r["id"]: r for r in tree.get("unlinked") or []})
    done = sum(1 for it in items if it.get("column") == "done")
    return {"id": f"own:{e['code']}", "source": "own", "code": e["code"], "title": e["title"], "owner": e["owner"],
            "stage": e["stage"], "file": e["path"], "line": e["line"], "root": e["root"],
            "named_only": e["named_only"], "linked_to": linked.get(e["code"]), "items": items,
            "requirements": [by_req[r] for r in reqs if r in by_req], "counts": {"items": len(items), "done": done},
            "qualified": None, "missing": [], "questions": [], "state": e["stage"] or "own"}


def _level(project: Any) -> dict[str, Any]:
    from kernel import structure_policy as sp

    r = sp.row(project.factory, project, "epic_links")
    return {"level": r["level"], "scope": r["scope"], "label": r["label"], "found": len(findings(project))}


def merged(project: Any, tree: dict[str, Any], rows: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    """``tree`` with the project's own epics added as ``source="own"`` nodes, and the epic_links level."""
    found = own(project)
    linked = links(project)
    from kernel import epics_accept

    every = epics_accept.evidence_rows(project)
    for e in tree["epics"]:          # each canon epic with its criteria counted, for its Accept (FR-S2-AC-6)
        c = epics_accept.criteria(project, e, every)
        e.update(source="canon", criteria={k: c[k] for k in ("counts", "total", "gaps", "measured")})
    if found["epics"]:
        ctx = _context(project, tree, rows if rows is not None else kepics._task_rows(project))
        tree["epics"] += [_node(e, ctx, linked, tree) for e in found["epics"]]
    tree["own"] = {"scanned": found["scanned"], "count": len(found["epics"]),
                   "loose": [{k: i[k] for k in ("id", "code", "title", "path", "line", "column")}
                             for i in found["loose"][:100]],
                   **({} if found["scanned"] else {"why": NEVER["why"], "how": NEVER["how"]})}
    tree["epic_links"] = _level(project)
    return tree


# -- linking an own epic ---------------------------------------------------------------------------------------

def _signed(person: str, persona: str) -> None:
    from kernel.people import is_person

    if not is_person(person):
        raise kepics.EpicRefused(f"{person!r} is not a person: a person links an own epic, an agent proposes it")
    if persona not in kepics.DECIDERS:
        raise kepics.EpicRefused("an epic is the customer's wish: a business owner or a product owner links it")


def _source(e: dict[str, Any]) -> dict[str, Any]:
    where = f"{e['path']}:{e['line']}" if e.get("path") and e.get("line") else str(e.get("path") or "its items")
    return {"code": e["code"], "title": e["title"], "path": e.get("path"), "line": e.get("line"), "root": e.get("root"),
            "said": where}


def _own_requirements(project: Any, e: dict[str, Any]) -> list[str]:
    known = {r["id"] for r in kepics._requirements(project)}
    return sorted({r for it in e["items"] for r in REQ.findall(f"{it['code']} {it['title']}") if r in known})


def _bring_in(project: Any, e: dict[str, Any], src: dict[str, Any], person: str, persona: str) -> dict[str, Any]:
    """A new canon epic carrying the own epic's source; the own epic leaves the epic it was linked to only once the new
    one is written (a refused ``add`` changes nothing)."""
    from kernel.people import is_person

    owner = e["owner"] if is_person(e["owner"]) else ""
    made = kepics.add(project, title=e["title"][:200], owner=owner, requirements=_own_requirements(project, e),
                      person=person, persona=persona)
    return _move(project, src, made["id"], brought_in=True)


def _move(project: Any, src: dict[str, Any], eid: str, *, brought_in: bool = False) -> dict[str, Any]:
    """In one write: the own epic ``src["code"]`` leaves every epic it was linked to and joins ``eid``. An epic that
    is not there is refused before anything is written, so the link there was stays."""
    code = src["code"]
    with updating_json(project.path(kepics.FILE), []) as items:
        target = next((x for x in items if isinstance(x, dict) and x.get("id") == eid), None)
        if target is None:
            raise ValueError(f"no epic {eid} in this project")
        for x in items:
            if isinstance(x, dict) and x.get("own"):
                x["own"] = [o for o in x["own"] if isinstance(o, dict) and o.get("code") != code]
        target["own"] = (target.get("own") or []) + [src]
        if brought_in:
            target["source"] = {"kind": "own", **src}
        return dict(target)


def link_own(project: Any, code: str, eid: str | None, *, person: str, persona: str) -> dict[str, Any]:
    """Link the own epic ``code`` to the canon epic ``eid``, or bring it in as a canon epic (``eid`` None)."""
    _signed(person, persona)
    e = next((x for x in own(project)["epics"] if x["code"].lower() == str(code).lower()), None)
    if e is None:
        raise ValueError(f"no own epic {code} in this project's newest scan: scan it again if it is new")
    code = e["code"]
    was = links(project).get(code)
    if was and was == eid:
        raise ValueError(f"{code} is already linked to {eid}")
    src = _source(e)
    out = _bring_in(project, e, src, person, persona) if eid is None else _move(project, src, eid)
    project.log("epic_linked", {"id": out["id"], "own": code, "source": src["said"], "brought_in": eid is None,
                                **({"was": was} if was else {}), "person": person, "persona": persona})
    return {"epic": out, "own": code, "source": src, "brought_in": eid is None}


# -- the epic_links convention ---------------------------------------------------------------------------------

def _merged_tasks(project: Any) -> list[str]:
    states = _d(project.read("tasks.json", {}))
    return sorted(t for t, s in states.items() if _d(s).get("status") == "merged")


def findings(project: Any) -> list[dict[str, Any]]:
    """What the epic_links convention finds open: work under no epic, merged work under an epic not accepted."""
    found = kepics.epics(project)
    held = {r for e in found for r in e.get("requirements") or []}
    out = [{"source": "epics", "id": r["id"], "title": f"{r['id']} is under no epic", "group": "epics"}
           for r in kepics._requirements(project) if r["id"] not in held]
    linked = links(project)
    mine = own(project)
    out += [{"source": "epics", "id": i["id"], "title": f"{i['code'] or i['title'][:60]} (own item) is under no epic",
             "group": "epics"} for i in mine["loose"] if i.get("column") != "done"][:200]
    out += [{"source": "epics", "id": f"own:{e['code']}", "title": f"own epic {e['code']} is linked to no epic here",
             "group": "epics"} for e in mine["epics"] if e["code"] not in linked and found]
    return out + _merged_open(project, found)


def _merged_open(project: Any, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merged tasks under an epic not accepted yet."""
    state = {e["id"]: e.get("state") for e in found}
    above = kepics.epics_of_tasks(project)
    return [{"source": "epics", "id": f"{tid}:{eid}", "group": "epics",
             "title": f"{tid} is merged under {eid}, which is not accepted yet"}
            for tid in _merged_tasks(project) for eid in above.get(tid, []) if state.get(eid) != "accepted"]


OPS = {"link_own_epic": ("Link a project's own epic, or bring it in", "POST",
                         "/api/projects/{pid}/epics/own/{code}/link", ("code",), ("epic",), "epic_own_link")}

__all__ = ["CODE", "OPS", "code_of", "findings", "link_own", "links", "merged", "own"]

