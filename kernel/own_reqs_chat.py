"""Ask Rihma about a project's own requirements against its contract, and bring them in (FR-SRC1-AC-11, M-249).

"Compare its own requirements with the contract", "how many of its requirements are in the contract?", "import its
own requirements": the answer reads the comparison (kernel/own_vs_contract.py), says the funnel and the top
requirements not in the contract with why, and proposes ``import_own_requirements`` (signed, accepted once through
the alignment). With no requirements source mapped it says not measured and where to map one. "Where did C-0012
come from?" is answered from the change's own record (kernel/change_origin.py).
"""

from __future__ import annotations

import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "import_own_requirements": ("Import its own requirements into the contract", "POST",
                                "/api/projects/{pid}/own-requirements/import", (), ("refs",), "own_reqs_import"),
}
OWN = re.compile(r"\bown requirements?\b.{0,30}\b(?:vs\.?|versus|against|with|and) (?:the |its )?contract\b"
                 r"|\bhow many of (?:its|the project'?s|our) (?:own )?requirements\b.{0,30}\bcontract\b"
                 r"|\bimport (?:its|the project'?s|our|the) (?:own )?requirements\b"
                 r"|\bcompare (?:its|the project'?s|our) (?:own )?requirements\b", re.I)
SHOWN = 4


def asks(question: str) -> bool:
    return bool(OWN.search(str(question or "")))


def _shaped(text: str, nav: dict[str, Any], propose: list[Any], sources: list[str] | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": nav, "propose": propose, "dropped": [], "sources": sources or [],
            "by": "rule", "matches": ["own_reqs", "own_reqs_import"]}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import change_origin

    said = change_origin.answer(factory, question, project, persona)
    if said is not None or not asks(question):
        return said
    if project is None or project.pid.startswith("_"):
        return _shaped("Open a project first: its own requirements are compared with its own contract.",
                       {"route": "#/projects", "control": "own_reqs"}, [])
    from kernel import assistant_ops, own_vs_contract

    c = own_vs_contract.compare(project)
    nav = {"route": f"#/p/{project.pid}/align", "control": "own_reqs"}
    if not c["measured"]:
        return _shaped(f"Not measured: {c['why']}.", {"route": f"#/p/{project.pid}/align", "control": "sources_map"},
                       [])
    rows = [f"{r['ref']} {r['title']} ({r['path']}:{r['line']}): {r['why']}" for r in c["not_in"][:SHOWN]]
    text = c["line"] + (" Not in the contract: " + "; ".join(rows) + "." if rows else " Every one is in the contract.")
    propose = []
    if c["importable"]:
        p = assistant_ops.proposal(factory, "import_own_requirements", {}, persona=persona, project=project,
                                   summary=f"Import {c['importable']} of its own requirement(s) into the contract")
        if p:
            propose.append(p)
            text += f" Confirm below to import {c['importable']}; one a person rejected stays rejected."
        else:
            text += " Importing them is a developer's or product owner's act, signed."
    return _shaped(text, nav, propose, [r["ref"] for r in c["not_in"][:SHOWN]])


__all__ = ["OPS", "answer", "asks"]
