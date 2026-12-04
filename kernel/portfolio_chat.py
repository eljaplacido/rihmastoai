"""Ask Rihma about the portfolio (FR-PFL1), by rule and without a model.

"Which project needs attention first?", "show the portfolio", "which projects are stale?", "how fresh is what I
know?": the answer is Home's portfolio matrix (kernel/portfolio.py ``rows``), worst first, each project with why
(failing, stale and how, never scanned, gaps), its open work and its last week's activity, and the next step from
it: scan the projects the scan fix would scan with one signature (``apply_fixes`` with ``status.scan``), and each
one stale because a person acted after its scan on its own (``scan_project``), which the person confirms; and Take
me there opens Home's portfolio widget.
"""

from __future__ import annotations

import re
from typing import Any

ASKS = re.compile(
    r"\bwhich\s+projects?\s+(?:needs?|should\s+get|wants?)\s+(?:my\s+)?attention\b|\bwhat\s+needs\s+attention\s+first\b"
    r"|\b(?:show|open)\s+(?:me\s+)?(?:the\s+|my\s+)?portfolio\b|\bportfolio\s+(?:matrix|view|widget)\b"
    r"|\bwhich\s+projects?\s+(?:is|are)\s+stale\b|\bstale\s+projects\b"
    r"|\bhow\s+fresh\s+is\s+what\s+i\s+know\b|\bwhich\s+projects?\s+(?:is|are)\s+(?:never\s+scanned|not\s+scanned)\b",
    re.IGNORECASE)
STALE = re.compile(r"\bstale\b|\bnever\s+scanned\b|\bnot\s+scanned\b|\bfresh\b", re.IGNORECASE)
CONTROL = "portfolio_widget"
SHOWN = 8
SHOWN_ACTED = 3


def why(row: dict[str, Any]) -> str:
    """Why a row stands where it does, in a few words."""
    s, parts = row["scanned"], []
    if row["worst"] == "failing":
        failing = [k for k, c in (row.get("status") or {}).items() if c.get("state") == "failing"]
        parts.append("failing" + (f" ({', '.join(failing[:3])})" if failing else ""))
    if s.get("never"):
        parts.append("never scanned")
    elif s.get("no_folder"):
        parts.append("no folder here to scan")
    elif s.get("stale"):
        parts.append(f"stale: {s['why']}")
    if row["worst"] in ("look", "not_measured", "gap"):
        parts.append({"look": "needs a look", "not_measured": "not measured", "gap": "missing something"}[row["worst"]])
    work = "open work not measured" if row.get("open_work") is None else f"{row['open_work']} open card(s)"
    act = row.get("activity")
    moved = "activity not measured" if act is None else f"{act['recent']} {act['unit']} in 7 days"
    return "; ".join(parts or ["nothing to look at"]) + f"; {work}; {moved}"


def _proposal(factory: Any, persona: str, pids: list[str], acted: list[str]) -> list[dict[str, Any]]:
    from kernel import assistant_ops, status_chat

    out = []
    if pids:
        found = assistant_ops.proposal(factory, "apply_fixes", {"fixes": ["status.scan"], "projects": pids},
                                       persona=persona, summary=f"Scan the {len(pids)} stale project(s)")
        out += [found | {"why": "Read their folders and agents again, so the picture is fresh"}] if found else []
    for pid in acted[:SHOWN_ACTED]:
        project = factory.project(pid)
        one = status_chat.scan_proposal(factory, project, persona) if project is not None else None
        out += [one | {"why": "A person acted on it after its scan: read it again"}] if one else []
    return out


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The portfolio worst first, with why and the next step; None when the words ask something else."""
    if not ASKS.search(question or ""):
        return None
    from kernel import portfolio

    doc = portfolio.rows(factory, persona)
    stale_only = bool(STALE.search(question))
    found = [r for r in doc["rows"] if not stale_only or r["scanned"]["stale"] or r["scanned"]["never"]]
    scan, acted = doc["scan"]["projects"], doc["scan"].get("acted") or []
    steps = [{"text": f"{r['title']}: {why(r)}", "navigate": {"route": r["href"], "control": "project_scan"},
              "label": r["title"], "do": r["project"]} for r in found[:3]]
    return {"answer": "\n".join(_lines(doc["line"], found, scan, stale_only, acted)),
            "navigate": {"route": "#/home", "control": CONTROL}, "steps": steps,
            "propose": _proposal(factory, persona, scan, acted), "dropped": [], "sources": [], "by": "rule",
            "matches": ["portfolio"], "portfolio": {"rows": [r["project"] for r in found], "scan": scan,
                                                     "acted": acted}}


def _lines(head: str, found: list[dict[str, Any]], scan: list[str], stale_only: bool,
           acted: list[str]) -> list[str]:
    """The answer's lines: the portfolio in one sentence, its rows worst first with why, and the next step."""
    from kernel.portfolio import STALE_DAYS

    lines = [head]
    if not found and stale_only:
        lines.append("No project is stale or never scanned: every picture is fresh.")
    lines += [f"{n}. {r['title']}: {why(r)}" for n, r in enumerate(found[:SHOWN], 1)]
    if len(found) > SHOWN:
        lines.append(f"And {len(found) - SHOWN} more on Home's portfolio.")
    titles = {r["project"]: r["title"] for r in found}
    also = ", ".join(titles.get(pid, pid) for pid in acted[:SHOWN_ACTED])
    if scan:
        lines.append(f"Next: scan the {len(scan)} project(s) never scanned or over {STALE_DAYS} days old, "
                     "with one signature" + (f"; and {also}, which a person acted on after its scan, each on its "
                                             "own." if acted else "."))
    elif acted:
        lines.append(f"Next: scan {also}, which a person acted on after its scan, each on its own.")
    elif found:
        lines.append(f"Next: open {found[0]['title']} ({found[0]['href']}).")
    return lines


__all__ = ["ASKS", "answer", "why"]
