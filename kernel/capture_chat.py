"""Ask Rihma what was captured of a project and what is missing, and do the next step (FR-CAP1-AC-4, M-085).

"What did you capture?", "what context is missing?", "capture the CI and channels": the answer reads the capture
checklist (kernel/capture_checklist.py) of the open project, says how many areas are captured, proposed, missing and
not measured, names the persona's own areas first with why, and proposes the next steps it can do as signed
operations: read the repository (``align_scan``), accept the proposed context items (``decide_alignment``), connect
the IDE (``ide_connect``). An area whose next step is a page says where (Take me there). Nothing is written until a
person confirms.
"""

from __future__ import annotations

import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {}   # the ops it proposes exist already
CAPTURE = re.compile(r"\bwhat (?:did|have) (?:you|rihma|rihmasto) captured?\b"
                     r"|\bdid (?:you|rihma|rihmasto) capture\b.{0,30}\b"
                     r"(?:ci|infra\w*|ide|channels?|context|everything)\b"
                     r"|\bcapture(?:d)? (?:checklist|everything|the (?:context|ci|channels?|infra\w*|ide))\b"
                     r"|\b(?:capture|context) (?:checklist|state)\b"
                     r"|\bwhat context is missing\b"
                     r"|\bwhat (?:else )?is missing (?:from|in) (?:what you captured|the (?:capture|context))\b"
                     r"|\bwhat context\b.{0,30}\b(?:missing|captured|have)\b", re.I)
SHOWN = 4


def asks(question: str) -> bool:
    return bool(CAPTURE.search(str(question or "")))


def _proposal(factory: Any, project: Any, persona: str, step: dict[str, Any]) -> dict[str, Any] | None:
    from kernel import assistant_ops

    if not step or not step.get("op"):
        return None
    return assistant_ops.proposal(factory, step["op"], dict(step.get("args") or {}), persona=persona,
                                  project=project, summary=step["label"])


def _proposals(factory: Any, project: Any, persona: str, todo: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first three distinct next steps that are operations, each proposed once."""
    propose: list[dict[str, Any]] = []
    seen: set[tuple[Any, str]] = set()
    for a in todo:
        step = a.get("next") or {}
        key = (step.get("op"), str(step.get("args")))
        if not step.get("op") or key in seen or len(propose) >= 3:
            continue
        got = _proposal(factory, project, persona, step)
        if got:
            seen.add(key)
            propose.append(got)
    return propose


def _summary(doc: dict[str, Any], todo: list[dict[str, Any]], propose: list[dict[str, Any]],
             step: dict[str, Any]) -> str:
    lines = [f"{a['label']}: {a['word']} ({a['said']})" for a in todo[:SHOWN]]
    text = doc["line"] + (" Next, for you first: " + "; ".join(lines) + "." if lines else " Every area is captured.")
    if propose:
        return text + " Confirm a step below."
    return text + (" Take me there for the next step." if step else "")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The checklist's state with its next steps proposed; None when not asked or no project is open."""
    if not asks(question):
        return None
    if project is None or project.pid.startswith("_"):
        return _shaped("Open a project first: the capture checklist is a project's, its areas are the platform's.",
                       {"route": "#/projects", "control": "capture_checklist"}, [])
    from kernel import capture_checklist

    doc = capture_checklist.checklist(factory, project, persona=persona)
    todo = [a for a in doc["areas"] if a["state"] != "captured"]
    propose = _proposals(factory, project, persona, todo)
    step = next((a["next"] for a in todo if a.get("next")), None) or {}
    nav = {"route": step.get("route") or f"#/p/{project.pid}/context",
           "control": step.get("control") or "capture_checklist"}
    return _shaped(_summary(doc, todo, propose, step), nav, propose, [a["id"] for a in todo[:SHOWN]])


def _shaped(text: str, nav: dict[str, Any], propose: list[Any], sources: list[str] | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": nav, "propose": propose, "dropped": [], "sources": sources or [],
            "by": "context", "matches": ["capture_checklist", "capture_next"]}


__all__ = ["OPS", "answer", "asks"]
