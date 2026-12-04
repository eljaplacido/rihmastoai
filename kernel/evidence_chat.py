"""Ask Rihma on what proves a control (FR-BIZ1-AC-12): "what proves ai-act art14?", "why is art15 partial?", "which
controls are not evidenced?".

By rule from the same drill as the Evidence view's control drawer (kernel/evidence_controls.py): the control's status
(evidenced, partial or not, never "compliant"), the records behind it and what is missing, with the one step that
raises it as Take me there, else the project's Evidence view.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import evidence_controls

CONTROL = re.compile(r"\b(ai[- ]?act|gdpr|nis2)?[\s:-]*art(?:icle)?\.?\s*(\d{1,3})\b", re.IGNORECASE)
PROVES = re.compile(r"\b(?:what proves|what evidences|why is|why's|evidence for|proof of|how is)\b", re.IGNORECASE)
WHICH = re.compile(r"\bwhich controls? (?:are|is) (?:not|un)\s*evidenced\b|\bcontrols? not evidenced\b|"
                   r"\bwhat (?:is|isn't|is not) evidenced\b", re.IGNORECASE)
FAMILY = {"30": "gdpr", "21": "nis2"}


def _control(question: str) -> str | None:
    m = CONTROL.search(question or "")
    if not m:
        return None
    family = (m.group(1) or FAMILY.get(m.group(2)) or "ai-act").lower().replace(" ", "-")
    family = "ai-act" if family.startswith("ai") else family
    return f"{family}:art{m.group(2)}"


def _out(text: str, nav: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"answer": text, "navigate": nav, "propose": [], "dropped": [], "sources": [], "by": "rule",
            "matches": ["evidence_control"], **more}


def _which(project: Any, here: dict[str, Any]) -> dict[str, Any]:
    """Which controls are not evidenced, by name, and which are."""
    rows = evidence_controls.controls(project)
    off = [c for c in rows if c["status"] != "evidenced"]
    if not off:
        return _out("Every control the factory can evidence is evidenced here. A reviewer still judges conformity.",
                    here)
    shown = "; ".join(f"{c['control']} ({c['topic']}) {c['word']}" for c in off)
    done = ", ".join(c["control"] for c in rows if c["status"] == "evidenced") or "none"
    return _out(f"On this project's evidence: {shown}. Evidenced: {done}. Open a control on Evidence to see what "
                "proves it and the step that raises it.", here)


def _drilled(project: Any, wanted: str, here: dict[str, Any]) -> dict[str, Any]:
    """One control: what proves it, what is missing and the next step."""
    try:
        d = evidence_controls.drill(project, wanted)
    except LookupError as exc:
        return _out(f"{exc}. Open Evidence for the table.", here)
    proven = "; ".join(r["what"] for r in d["records"][:5]) or "no record yet"
    gaps = "; ".join(m["what"] for m in d["missing"]) or "nothing named"
    step = d["next"]
    text = (f"{d['control']} ({d['topic']}) is {d['word']} on this project: {d['by']}. What proves it: {proven}. "
            f"What is missing: {gaps}." + (f" Next: {step['label']}." if step else "") + " The factory never says "
            "compliant: a reviewer judges conformity.")
    nav = {"route": step["route"], "control": step["control"] or "evidence_control"} if step else here
    return _out(text, nav, evidence_control=d)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel.learn import FACTORY_PID

    if project is None or project.pid == FACTORY_PID:
        return None
    here = {"route": f"#/p/{project.pid}/evidence", "control": "evidence_control"}
    if WHICH.search(question or ""):
        return _which(project, here)
    wanted = _control(question)
    if wanted is None or not PROVES.search(question or ""):
        return None
    return _drilled(project, wanted, here)
