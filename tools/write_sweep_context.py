"""The write sweep's resolvers (tools/write_sweep.py, FR-SWP1) for knowledge given to the agents, compression findings
filed and a project's own requirements imported (FR-CTX1-AC-9, FR-CTX1-AC-10, FR-SRC1-AC-11). Each reads the record
its operation acts on the way its own view or Ask Rihma answer reads it, and returns the project and the arguments;
with none it raises NotPressed("nothing").
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_args import NotPressed, main_project
from write_sweep_records import _any

Found = tuple[Any, dict[str, Any]]
REASON = "the write sweep"


def knowledge_to_give(f: Any) -> Found:
    p = main_project(f)
    if p is None:
        raise NotPressed("nothing", "no project of the home fits it")
    return p, {"term": "loan desk", "text": "The loan desk is where drills and laptops are signed out.",
               "surfaces": ["handoff", "mcp"], "reason": REASON}


def knowledge_given(f: Any) -> Found:
    from kernel import context_knowledge

    def read(p: Any) -> dict[str, Any] | None:
        rows = context_knowledge.notes(p)
        return {"note": rows[0]["id"], "reason": REASON} if rows else None
    return _any(f, read, "a note given to a project's agents")


def finding_to_file(f: Any) -> Found:
    from kernel import context_audit, context_findings

    kept = context_findings.filed(f)
    rows = [g for g in context_findings.groups(context_audit.audit(f, commands=False)) if g["id"] not in kept]
    if not rows:
        raise NotPressed("nothing", "a compression finding not filed yet")
    return None, {"group": rows[0]["id"]}


def own_requirements(f: Any) -> Found:
    from kernel import own_vs_contract

    def read(p: Any) -> dict[str, Any] | None:
        got = own_vs_contract.compare(p)
        return {"refs": [r["ref"] for r in got["not_in"]][:50]} if got.get("measured") and got["importable"] else None
    return _any(f, read, "a project whose own requirements source is mapped, with requirements not in its contract")


CONTEXT: dict[str, Callable[[Any], Found]] = {
    "add_context_knowledge": knowledge_to_give, "retire_context_knowledge": knowledge_given,
    "file_context_finding": finding_to_file, "import_own_requirements": own_requirements,
}
