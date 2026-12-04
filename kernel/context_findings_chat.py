"""Ask Rihma about the compression findings, grouped, and files one as a change on Rihmasto (FR-CTX1-AC-10, M-216).

"What are the compression findings?", "what can be compressed?", "file the builder's order fix": the answer reads the
compression audit grouped by kind and pack (kernel/context_findings.py), across projects or for the open one, the
most found first, each with the code that builds the pack and the proposal; the top groups not filed yet are proposed
as ``file_context_finding``. A pack's code is Rihmasto's own, so the change lands on Rihmasto (platform-wide), never
on the adopted project. Nothing is written until a person confirms, signed.
"""

from __future__ import annotations

import re
from typing import Any

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "file_context_finding": ("File a compression finding as a change on Rihmasto", "POST",
                             "/api/context/findings/file", ("group",), ("group",), "context_findings_file"),
}
COMPRESS = re.compile(r"\bcompression (?:findings?|audit)\b|\bwhat (?:can|could|should) (?:be|we|i) compress"
                      r"|\bfile the\b.{0,40}\b(?:order|prompt|prefix|budget|compression)\b.{0,10}\bfix\b"
                      r"|\b(?:packs?|prompts?) (?:over|above) (?:the |its )?budget\b", re.I)
SHOWN = 3
ROUTE_PROJECT = "#/p/{pid}/context"


def asks(question: str) -> bool:
    return bool(COMPRESS.search(str(question or "")))


def _line(g: dict[str, Any]) -> str:
    filed = f", filed as {g['card']}" if g.get("card") else ""
    return (f"{g['count']} x {g['kind'].replace('_', ' ')} in the {g['where']} pack ({g['code']}) across "
            f"{len(g['projects'])} project{'s' if len(g['projects']) != 1 else ''}{filed}: {g['proposal']}")


def _proposals(factory: Any, top: list[dict[str, Any]], persona: str) -> list[Any]:
    from kernel import assistant_ops

    out = [assistant_ops.proposal(factory, "file_context_finding", {"group": g["id"]}, persona=persona,
                                  summary=f"File {g['count']} x {g['kind'].replace('_', ' ')} on the "
                                          f"{g['where']} pack as a change on Rihmasto")
           for g in top if not g.get("card")]
    return [p for p in out if p]


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The grouped findings with the top groups proposed as changes on Rihmasto; None when not asked."""
    if not asks(question):
        return None
    from kernel import context_audit, context_findings

    here = project if project is not None and not project.pid.startswith("_") else None
    doc = context_audit.audit(factory, here.pid if here is not None else None, commands=False)
    rows = context_findings.groups(doc, context_findings.filed(factory))
    where = here.meta.get("title") or here.pid if here is not None else "every project"
    route = ROUTE_PROJECT.format(pid=here.pid) if here is not None else "#/data"
    nav = {"route": route, "control": "context_findings_file"}
    if not rows:
        text = (f"No compression finding in {where}: every pack is within its budget, says each line once and puts "
                "what changes after what does not.")
        return _shaped(text, nav, [])
    top = rows[:SHOWN]
    propose = _proposals(factory, top, persona)
    tail = "; confirm one below." if propose else ": each is filed already."
    text = (f"{len(rows)} kind{'s' if len(rows) != 1 else ''} of compression finding in {where}, the most found "
            "first: " + "; ".join(_line(g) for g in top) + ". A pack is built by Rihmasto's own code, so a fix is "
            "filed as one change on Rihmasto for every project it is found in" + tail)
    return _shaped(text, nav, propose, [g["id"] for g in top])


def _shaped(text: str, nav: dict[str, Any], propose: list[Any], sources: list[str] | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": nav, "propose": propose, "dropped": [], "sources": sources or [],
            "by": "context", "matches": ["context", "context_findings_file"]}


__all__ = ["OPS", "answer", "asks"]
