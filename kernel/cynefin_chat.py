"""Ask Rihma on what kind of problem a project is (FR-CYN1): "what kind of problem is this?", "is this complex or
complicated?", "which Cynefin domain", "confirm it as complex".

By rule from kernel/cynefin.py: the proposed domain with its reasons and posture, the last confirmation and the
shadow agreement measure (or "not measured" with how many confirmations it waits for). It offers the signed
confirmation (``confirm_cynefin``) with the proposal, or with the domain the words name; advice only, it never
routes, gates or blocks.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import cynefin

ASK = re.compile(r"\b(?:what kind of problem|cynefin|which (?:cynefin|problem) domain|"
                 r"complex or complicated|complicated or complex|"
                 r"is (?:this|it) (?:a )?(?:clear|complicated|complex|chaotic) (?:problem|one|project))\b", re.I)
SAYS_DIRECT = re.compile(
    r"\b(?:confirm|mark|call|set)\s+(?:it|this|the project|the problem)\s+(?:as\s+)?"
    r"(clear|complicated|complex|chaotic|disorder)\b", re.IGNORECASE)
SAYS = re.compile(r"\b(?:confirm|mark|call|set)\b.*?\b(clear|complicated|complex|chaotic|disorder)\b", re.I)

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "confirm_cynefin": ("Confirm what kind of problem it is (advice only)", "POST",
                        "/api/projects/{pid}/cynefin/confirm", ("domain",), ("domain", "note"), "cynefin_confirm"),
}


def asks(question: str) -> bool:
    q = question or ""
    return bool(ASK.search(q) or SAYS_DIRECT.search(q) or ("cynefin" in q.lower()))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel.assistant_ops import proposal
    from kernel.learn import FACTORY_PID

    q = question or ""
    direct = SAYS_DIRECT.search(q)
    said = direct or SAYS.search(q)
    if not (asks(q) or (said and "cynefin" in q.lower())):
        return None
    if project is None or project.pid == FACTORY_PID:
        return None
    v = cynefin.view(project)
    p, last, agree = v["proposed"], v["confirmed"], v["agreement"]
    chosen = said.group(1).lower() if said else p["domain"]
    text = (f"By rule it looks {p['domain']}: " + "; ".join(p["reasons"]) + f". Posture: {p['posture']}. "
            + (f"Last confirmed as {last['chosen']} by {last['person']} ({last['persona']}). " if last else
               "No person has confirmed it yet. ")
            + f"Shadow measure: {agree['why']}. Advice only: it never routes, gates or blocks work.")
    op = proposal(factory, "confirm_cynefin", {"domain": chosen, "note": "confirmed in Ask Rihma"}, persona=persona,
                  project=project) if persona in cynefin.CONFIRMERS else None
    return {"answer": text,
            "navigate": {"route": f"#/p/{project.pid}/overview",
                         "control": "cynefin_confirm" if op else "cynefin_card"},
            "propose": [op] if op else [], "dropped": [], "sources": [], "by": "rule", "matches": ["cynefin_card"],
            "cynefin": v}
