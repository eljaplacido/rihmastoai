"""Ask Rihma where a project's risks are (M-012 A, FR-ITR1): "where are the risks?", "show the risk matrix", "what is
critical in security?". Answered by rule from the latest assessment's matrix (kernel/assess_matrix.py): the heaviest
severity x perspective cells, what was not measured, and the next step (press the cell, tick, file as changes).
"""

from __future__ import annotations

import re
from typing import Any

_ASKS = re.compile(r"\brisk matri(x|ces)\b|\bwhere are (the|my|its|our) risks\b|\bwhere is the risk\b|"
                   r"\bwhat is (critical|high|severe) in (the )?"
                   r"(security|compliance|maintenance|architecture|ci/?cd)\b|"
                   r"\briskimatriisi|\bmissä riskit\b", re.I)
_RAIL = re.compile(r"\bpipeline rail\b|\bdeploy rail\b|\bwhere is it stuck\b|\bhow far (is it )?from production\b|"
                   r"\bwhat blocks (the )?(deploy|release|production)\b", re.I)
_WORDS = {"cicd": ("ci/cd", "cicd", "ci", "pipeline", "release"), "maintenance": ("maintenance", "upkeep"),
          "security": ("security", "tietoturva"), "compliance": ("compliance", "vaatimustenmukaisuus"),
          "architecture": ("architecture", "operations", "arkkitehtuuri")}


def _perspective(q: str) -> str | None:
    low = q.lower()
    return next((p for p, words in _WORDS.items() if any(re.search(rf"\b{re.escape(w)}\b", low) for w in words)), None)


def answer(factory: Any, question: str, project: Any, persona: str, view: str | None = None) -> dict | None:
    q = str(question or "")
    if _RAIL.search(q):
        return _rail(project)
    if not _ASKS.search(q):
        return None
    if project is None:
        return _out("Which project? Open one and ask again: the risk matrix is per project, from its latest "
                    "assessment.", "#/projects")
    from kernel import assess, assess_cards, assess_matrix, structure_policy

    route = f"#/p/{project.pid}/assessment"
    if not assess.history(project):
        return _out(f"{project.meta.get('title') or project.pid} has not been assessed yet, so its risks are not "
                    "measured. Next step: press Assess now on the Assessment view, or say \"assess "
                    f"{project.pid}\".", route)
    try:
        assess.load(project)
    except LookupError as exc:
        return _out(f"The latest assessment cannot be read: {exc}. Re-assess to see the matrix.", route)
    seen = structure_policy.follow_assessment(factory, project, assess_cards.view(project))
    return _out(assess_matrix.said(seen["matrix"], _perspective(q)), route)


def _rail(project: Any) -> dict:
    """The pipeline rail in words (kernel/deploy_rail.py): each stop's state and the first one to look at."""
    if project is None:
        return _out("Which project? Open one and ask again: the pipeline rail is per project.", "#/projects",
                    "deploy_rail_stop")
    from kernel import deploy_rail

    stops = deploy_rail.rail(project)["stops"]
    lines = [f"- {s['label']}: {s['state'].replace('_', ' ')} ({s['said']})" for s in stops]
    first = next((s for s in stops if s["state"] in ("failing", "look")), None)
    nxt = (f"Next step: open {first['label']} ({first['href']}) and fix what it says." if first else
           "Nothing is failing or waiting on the rail; a stop not measured or not set up is not counted as fine.")
    return _out("The pipeline rail, from the records:\n" + "\n".join(lines) + "\n" + nxt,
                (first or stops[-1])["href"], "deploy_rail_stop")


def _out(text: str, route: str, control: str = "as_risk_cell") -> dict:
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": [{"action": "open", "args": {"route": route}, "why": "Take me there"}],
            "dropped": [], "sources": [], "by": "rule", "matches": [control]}


__all__ = ["answer"]
