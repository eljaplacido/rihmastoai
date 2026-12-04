"""Ask Rihma on a tab's own now vs should (FR-TAB1): "how do the questions stand against what they should be?", "is
the spec where it should be?", "are the tasks on target?".

It reads the same reader as the tab's strip (kernel/tab_compare.py) and answers with each column, the target and
where it is set, and the worst cell's next step as Take me there (its records, or its fix). By rule.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import tab_compare

WORDS = {"questions": "questions", "question": "questions", "assumptions": "assumptions", "assumption": "assumptions",
         "spec": "spec", "contract": "spec", "criteria": "spec", "tasks": "tasks", "task": "tasks", "inbox": "inbox",
         "changes": "changes", "change proposals": "changes", "alignment": "align", "drift": "align",
         "track": "track", "swarm": "swarm", "knowledge graph": "graph", "graph": "graph"}
TAB = re.compile(r"\b(" + "|".join(sorted(map(re.escape, WORDS), key=len, reverse=True)) + r")\b", re.IGNORECASE)
SHOULD = re.compile(r"\b(?:where (?:it|they) should be|against what (?:it|they) should be|against (?:the|its) "
                    r"targets?|on target|now vs should|now versus should)\b", re.IGNORECASE)


def view_of(question: str) -> str | None:
    q = question or ""
    if not SHOULD.search(q):
        return None
    m = TAB.search(q)
    return WORDS[m.group(1).lower()] if m else None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel.learn import FACTORY_PID

    view = view_of(question)
    if view is None or project is None or project.pid == FACTORY_PID:
        return None
    got = tab_compare.compare(project, view)
    if not got.get("applies"):
        return None
    cells = got["rows"][0]["cells"]
    parts = [f"{c['label']}: {cells[c['key']]['label']} ({cells[c['key']]['why']})" for c in got["columns"]]
    target = got["target"]
    bad = tab_compare.worst_cell(got)
    if bad:
        cell, col = bad
        step = (f" Next: {col['label']} is {cell['state'].replace('_', ' ')}; open its records"
                + (f" or apply the fix {cell['fix']}" if cell.get("fix") else "") + ".")
        nav = {"route": cell.get("evidence_href") or f"#/p/{project.pid}/{view}", "control": "tab_compare"}
    else:
        step, nav = " Nothing to act on: it is where it should be.", {"route": f"#/p/{project.pid}/{view}",
                                                                       "control": "tab_compare"}
    text = (f"{got['label']} now against what it should be: " + "; ".join(parts)
            + f". Target: {target['said']} ({target['source']})." + step)
    return {"answer": text, "navigate": nav, "propose": [], "dropped": [], "sources": [], "by": "rule",
            "matches": ["tab_compare"], "tab_compare": got}
