"""Store budgets (FR-DAT2-AC-4..6): how big each store of the home and each project's folder may grow, against how
big it is now.

A budget is kept either **platform-wide**, in the home's ``_data/budgets.json`` ({"stores": {name: bytes},
"project_default": bytes}), or for **this project only**, in the project's own ``budgets.json`` ({"bytes": n});
every row says which (owner rule: platform-wide vs per project, shown for every setting). A project's own budget
wins over the platform's default for projects.

``against(factory)`` reads each store (kernel/data_stores.py ``stores``) and each project's folder with its size and
budget: ``ok``, ``near`` (80% or more), ``over``, or ``no_budget`` (said "no budget set", never as a failure). The
largest store over its budget names what of it can be cleaned (data_stores ``candidates``).

``set_budget`` is signed by IT or operations (data_stores ``CLEANERS``), refuses a size that is not positive, and is
recorded as ``store_budget_set`` in Rihmasto's own ledger (platform-wide) or the project's (this project only).
Reading writes nothing.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

FILE = "_data/budgets.json"
NEAR = 0.8
UNITS = {"b": 1, "kb": 1 << 10, "mb": 1 << 20, "gb": 1 << 30, "tb": 1 << 40}
SIZE = re.compile(r"(?<![-\d.,])(\d+(?:[.,]\d+)?)\s*(tb|gb|mb|kb|b)\b", re.I)
MAX_BYTES = 1 << 50


def parse_size(text: str) -> int | None:
    """``500 MB``, ``2GB``, ``1.5 gb`` as bytes; None when the words name no size or a negative size."""
    s = str(text or "")
    m = SIZE.search(s)
    if not m:
        return None
    return int(float(m.group(1).replace(",", ".")) * UNITS[m.group(2).lower()])


def _home_file(factory: Any) -> Path:
    return Path(factory.home) / FILE


def platform(factory: Any) -> dict[str, Any]:
    from kernel.store import read_json

    path = _home_file(factory)
    doc = read_json(path) if path.exists() else {}
    doc = doc if isinstance(doc, dict) else {}
    stores = doc.get("stores")
    stores = stores if isinstance(stores, dict) else {}
    return {"stores": {str(k): int(v) for k, v in stores.items() if isinstance(v, int) and v > 0},
            "project_default": doc.get("project_default") if isinstance(doc.get("project_default"), int) else None}


def of_project(project: Any) -> int | None:
    doc = project.read("budgets.json", None)
    n = doc.get("bytes") if isinstance(doc, dict) else None
    return n if isinstance(n, int) and n > 0 else None


def _state(size: int, budget: int | None) -> str:
    if not budget:
        return "no_budget"
    return "over" if size > budget else "near" if size >= NEAR * budget else "ok"


def _said(label: str, size: int, budget: int | None, scope: str | None) -> str:
    from kernel.data_stores import kb

    if not budget:
        return f"{label}: {kb(size)}, no budget set"
    share = round(size / budget * 100)
    where = "platform-wide" if scope == "platform" else "this project only"
    return f"{label}: {kb(size)} of {kb(budget)} ({share}%, {where})"


def _row(kind: str, key: str, label: str, size: int, budget: int | None, scope: str | None, **more: Any
         ) -> dict[str, Any]:
    return {"kind": kind, "key": key, "label": label, "bytes": size, "budget": budget, "scope": scope,
            "state": _state(size, budget), "share": round(size / budget, 3) if budget else None,
            "said": _said(label, size, budget, scope), **more}


def against(factory: Any) -> dict[str, Any]:
    """Every store of the home and every project's folder against its budget, the worst first, with what it says."""
    from kernel import data_stores

    plat = platform(factory)
    rows = [_row("store", r["store"], r["label"], r["bytes"], plat["stores"].get(r["store"]),
                 "platform" if r["store"] in plat["stores"] else None, href=f"#/data?store={r['store']}")
            for r in data_stores.stores(factory, outside=False)]
    for p in factory.projects():
        if p.pid.startswith("_"):
            continue
        own = of_project(p)
        budget, scope = (own, "project") if own else (plat["project_default"], "platform" if
                                                     plat["project_default"] else None)
        size = data_stores._sized(Path(factory.projects_dir) / p.pid)[0]
        rows.append(_row("project", p.pid, p.meta.get("title") or p.pid, size, budget, scope,
                         href=f"#/p/{p.pid}/context"))
    rank = {"over": 0, "near": 1, "ok": 2, "no_budget": 3}
    rows.sort(key=lambda r: (rank[r["state"]], -(r["share"] or 0), -r["bytes"]))
    return {"rows": rows, "platform": plat, "setters": list(data_stores.CLEANERS),
            "counts": {s: sum(1 for r in rows if r["state"] == s) for s in rank}, **explain(factory, rows)}


def explain(factory: Any, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What the budgets tell and what to do, from their own numbers."""
    over = [r for r in rows if r["state"] == "over"]
    near = [r for r in rows if r["state"] == "near"]
    set_ = [r for r in rows if r["budget"]]
    if not set_:
        return {"tells": "No store or project has a budget set: sizes are shown, nothing is judged against a limit.",
                "do": "Set a budget for a store or for every project (IT or operations).", "worst": None}
    tells = (f"{len(set_)} of {len(rows)} stores and projects have a budget: {len(over)} over, {len(near)} near it"
             + (f"; the worst is {over[0]['said']}" if over else "") + ".")
    if not over:
        return {"tells": tells, "do": "Nothing is over its budget: no action needed." if not near else
                "Something is near its budget: look at what it holds before it is over.", "worst": None}
    do, can = _over(factory, over[0])
    return {"tells": tells, "do": do, "worst": over[0] | {"cleanable": can}}


def _over(factory: Any, worst: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """What to do about the worst over its budget, and what of it can go safely by rule."""
    from kernel import data_stores

    can = [c for c in data_stores.candidates(factory) if worst["kind"] == "store" and
           c["path"].split("/", 1)[0] == worst["key"]]
    if can:
        return (f"{worst['label']} is over its budget: {data_stores._n(len(can), 'item')} of it can go safely "
                f"({data_stores.kb(sum(c['bytes'] for c in can))}): propose a clean-up."), can
    return (f"{worst['label']} is over its budget and nothing of it can go safely by rule: open it to see what it "
            "holds, or raise its budget."), can


def _valid_store(factory: Any, store: str) -> bool:
    """Strict store-name check: STORE_INFO keys or immediate children of home, never paths or traversal."""
    from kernel.data_stores import STORE_INFO

    if not store or store in (".", "..") or "/" in store or "\\" in store or ":" in store or ".." in store:
        return False
    p = Path(store)
    if p.is_absolute() or p.parts != (store,):
        return False
    if store in STORE_INFO:
        return True
    home = Path(factory.home)
    return home.is_dir() and store in {c.name for c in home.iterdir()}


def set_budget(factory: Any, *, size: int, person: str, persona: str, store: str | None = None,
               project: str | None = None) -> dict[str, Any]:
    """Set a budget, signed by IT or operations: a store's or every project's (platform-wide), or one project's own
    (``project``). Recorded as store_budget_set in the ledger of where it is kept."""
    from kernel.canon import DecisionRefused
    from kernel.data_stores import CLEANERS, STORE_INFO, kb
    from kernel.learn import factory_project
    from kernel.people import PERSONAS, is_person
    from kernel.store import write_json

    if not is_person(person):
        raise DecisionRefused(f"refused: {person!r} is not a person; a budget is set by a named person")
    if persona not in PERSONAS or persona not in CLEANERS:
        raise DecisionRefused(f"refused: a store budget is for the {' or '.join(CLEANERS)} persona, not {persona}")
    if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= MAX_BYTES:
        raise ValueError("a budget is a positive size, such as 500 MB")
    if project:
        target = factory.project(project)
        target.write("budgets.json", {"bytes": size, "by": person, "at": factory.clock.stamp()})
        scope, what = "project", f"{target.meta.get('title') or project} (this project only)"
    else:
        if store is not None and store != "projects_each" and not _valid_store(factory, store):
            raise ValueError(f"no store {store!r} in this home")
        doc = platform(factory)
        if store in (None, "projects_each"):
            doc["project_default"] = size
            what = "every project (platform-wide)"
        else:
            doc["stores"][store] = size
            what = f"{STORE_INFO.get(store, (store, ''))[0]} (platform-wide)"
        path = _home_file(factory)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, doc)
        scope, target = "platform", factory_project(factory)
    target.log("store_budget_set", {"store": store, "project": project, "bytes": size, "scope": scope,
                                    "person": person, "persona": persona})
    return {"said": f"The budget for {what} is {kb(size)}.", "scope": scope, "bytes": size, "store": store,
            "project": project}


__all__ = ["against", "of_project", "parse_size", "platform", "set_budget"]
