"""Ask Rihma about what a scan proposed (FR-OBD1-AC-3): "what did the scan propose?", "accept all scan proposals",
"not this: <title>".

The answer lists the latest scan's cards nobody accepted or dismissed yet, by source, with whether they already show
on the Board (the project's own records are its truth: the platform default, or the project's own setting). "Accept
all" proposes ``accept_scan_proposals``; "not this: <title>" finds the card by its code or the words of its title and
proposes ``dismiss_scan_proposal`` (several fit: they are listed). Never scanned, the scan is proposed. Nothing is
written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "accept_scan_proposals": ("Accept what the scan proposes", "POST", "/api/projects/{pid}/scan/proposals",
                              ("accept",), ("accept",), "scan_proposals"),
    "dismiss_scan_proposal": ("Dismiss a card the scan proposed", "POST", "/api/projects/{pid}/scan/proposals",
                              ("dismiss",), ("dismiss", "reason"), "scan_proposals_dismiss"),
    "restore_scan_proposal": ("Bring dismissed cards back as proposals", "POST",
                              "/api/projects/{pid}/scan/proposals/restore", (), ("ids", "sources"),
                              "scan_proposals_restore"),
}
WHAT = re.compile(r"\bwhat (?:did|does) (?:the|its|my) (?:last |latest )?scan propose\b|\bscan(?:'s)? proposals?\b|"
                  r"\bproposed by the scan\b", re.I)
ACCEPT_ALL = re.compile(r"\baccept (?:all|every)(?: of)?(?: the)? (?:scan(?:'s)? )?(?:proposals?|proposed cards?)\b",
                        re.I)
NOT_THIS = re.compile(r"^\s*not this\s*[:\-]\s*(?P<what>.+?)\s*[.!?]?\s*$", re.I)


def _out(text: str, pid: str, propose: list[Any], control: str = "scan_proposals") -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": f"#/p/{pid}/board", "control": control},
            "propose": [p for p in propose if p], "dropped": [], "sources": [], "by": "rule", "matches": [control]}


def _not_this(factory: Any, project: Any, persona: str, what: str, sheet: dict[str, Any]) -> dict[str, Any]:
    from kernel import assistant_ops
    from kernel.board_move_chat import candidates

    pool = [c for g in sheet["groups"] for c in g["cards"]]
    found = candidates(pool, what)
    if len(found) != 1:
        rows = "\n".join(f"- {c.get('code') or ''} {c['title']}" for c in found[:8])
        return _out(f"{len(found)} proposed cards fit \"{what}\"" + (f"; say which by its code:\n{rows}" if found else
                                                                     ". Say its code or the words of its title."),
                    project.pid, [], "scan_proposals_dismiss")
    c = found[0]
    p = assistant_ops.proposal(factory, "dismiss_scan_proposal", {"dismiss": [c["id"]], "reason": "not this"},
                               persona=persona, project=project, summary=f"Not this: {c['title'][:80]}")
    return _out(f"\"{c['title']}\" leaves the Board and stays off it on later scans (Restore brings it back). Confirm "
                "below.", project.pid, [p], "scan_proposals_dismiss")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The scan's proposals, accepted all, or one dismissed; None when not asked."""
    q = str(question or "")
    nt = NOT_THIS.match(q)
    if project is None or not (WHAT.search(q) or ACCEPT_ALL.search(q) or nt):
        return None
    from kernel import assistant_ops, scan_proposals
    from kernel.status_chat import scan_proposal

    sheet = scan_proposals.sheet(project)
    if not sheet["scanned"]:
        return _out(sheet["said"], project.pid, [scan_proposal(factory, project, persona)])
    if nt:
        return _not_this(factory, project, persona, nt.group("what").strip().strip("\"'“”"), sheet)
    if ACCEPT_ALL.search(q):
        p = assistant_ops.proposal(factory, "accept_scan_proposals", {"accept": "all"}, persona=persona,
                                   project=project, summary=f"Accept the {sheet['proposed']} card(s) the scan proposes")
        return _out(f"{sheet['said']} Accepting them keeps them on the Board whatever the setting. Confirm below.",
                    project.pid, [p] if sheet["proposed"] else [])
    rows = [f"- {g['said'] or g['source']} ({g['source']}): {g['count']} card(s), e.g. "
            + "; ".join(c["title"][:60] for c in g["cards"][:3]) for g in sheet["groups"][:8]]
    miss = [f"Missing: {m['what']}. How: {m['how']}." for m in sheet.get("missing") or []][:4]
    nxt = ("Next: Accept all, or \"not this: <title>\" for a card that is not the project's work; on the Board, the "
           "chip \"proposed by the scan\" opens the sheet.")
    return _out("\n".join([sheet["said"], *rows, *miss, nxt]), project.pid, [])


__all__ = ["OPS", "answer"]
