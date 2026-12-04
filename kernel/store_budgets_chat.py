"""Ask Rihma about store budgets (FR-DAT2-AC-4..6), by rule from kernel/store_budgets.py: guide, don't describe.

- "how big are the stores against their budget?", "is any project over its store budget?": each store and project
  against its budget, worst first, said platform-wide or this project only; when the worst is over and some of it can
  go safely, the clean-up is proposed (``propose_cleanup``, IT's or operations');
- "set the jobs budget to 500 MB", "set the budget for every project to 2 GB", "set Shop's store budget to 1 GB":
  ``set_store_budget`` proposed with its scope said, signed on Confirm by IT or operations.

Anything else returns None.
"""

from __future__ import annotations

import re
from typing import Any

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "set_store_budget": ("Set a store budget", "PUT", "/api/data/budgets", ("bytes",), ("bytes", "store", "project"),
                         "store_budget_set"),
}
ASK = re.compile(r"\b(budgets?\b.{0,40}\b(stores?|disk|projects?)|stores?\b.{0,40}\bbudgets?|over (its|their|the) "
                 r"(store |disk )?budget|against (its|their|the) budget|tallennusbudjet\w*)", re.I)
SET = re.compile(r"\b(set|change|raise|lower|make|aseta)\b.{0,60}\bbudget\b", re.I)
EVERY = re.compile(r"\b(every|each|all) projects?\b|\bper project\b|\bkaikille projekteille\b", re.I)
THIS_PROJECT = re.compile(r"\b(this|the|my|our) project(?:'s)?\b|\btämän projektin\b", re.I)


def _out(text: str, control: str, propose: list[Any], pid: str | None = None) -> dict[str, Any]:
    route = "#/data"
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": [control]}


def _store(question: str) -> str | None:
    from kernel.data_stores import STORE_INFO

    low = question.lower()
    for key, (label, _) in STORE_INFO.items():
        name = key.strip("_").split(".")[0]
        if re.search(rf"\b{re.escape(name)}\b", low) or label.lower() in low:
            return key
    return None


def _who_may(prop: dict[str, Any] | None, persona: str) -> str:
    if prop is not None:
        return " Confirm below: it is signed with your name."
    return (f" That is for the IT or operations persona, not {persona.replace('_', ' ')}: switch persona in the person "
            "chip, or ask one of them.")


def set_answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops
    from kernel.assistant_howto import named_project
    from kernel.data_stores import kb
    from kernel.store_budgets import parse_size

    size = parse_size(question)
    if not size:
        return _out("Say a positive size, for example: set the jobs budget to 500 MB, or set the budget for every "
                    "project to 2 GB.", "store_budget_set", [])
    named = named_project(factory, question, None)
    args: dict[str, Any] = {"bytes": size}
    if EVERY.search(question):
        args["store"], what = "projects_each", "every project (platform-wide)"
    elif named is not None:
        args["project"], what = named.pid, f"{named.meta.get('title') or named.pid} (this project only)"
    else:
        store = _store(question)
        here = project if project is not None and not project.pid.startswith("_") else None
        if store is None and here is not None and THIS_PROJECT.search(question):
            args["project"], what = here.pid, f"{here.meta.get('title') or here.pid} (this project only)"
        elif store is None:
            return _out("Which store? Name one (job logs, snapshots, exports, projects) or say every project.",
                        "store_budget_set", [])
        else:
            args["store"], what = store, f"{store} (platform-wide)"
    prop = assistant_ops.proposal(factory, "set_store_budget", args, persona=persona,
                                  summary=f"Set the budget for {what} to {kb(size)}")
    return _out(f"The budget for {what} would be {kb(size)}." + _who_may(prop, persona), "store_budget_set",
                [prop] if prop else [])


def against_answer(factory: Any, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops, store_budgets

    d = store_budgets.against(factory)
    shown = "; ".join(r["said"] for r in d["rows"] if r["budget"])[:600]
    text = d["tells"] + (f" ({shown})" if shown and d["counts"]["over"] + d["counts"]["near"] else "") + " " + d["do"]
    worst = d.get("worst") or {}
    if worst.get("cleanable"):
        prop = assistant_ops.proposal(factory, "propose_cleanup", {}, persona=persona,
                                      summary=f"Propose a clean-up of what can go from {worst['label']}")
        prop = prop | {"project": None, "scope": "platform"} if prop else None
        return _out(text + _who_may(prop, persona), "store_budgets", [prop] if prop else [])
    return _out(text, "store_budgets", [])


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = str(question or "")
    if SET.search(q) and re.search(r"\b(store|disk|jobs?|snapshots?|exports?|projects?|logs?)\b", q, re.I):
        return set_answer(factory, q, project, persona)
    if ASK.search(q):
        return against_answer(factory, persona)
    return None


__all__ = ["OPS", "against_answer", "answer", "set_answer"]
