"""Ask Rihma whether an adopted project's code is up to date, by rule from its records (FR-RPJ1; guide, don't describe).

"Is it up to date?", "are there new commits on the GPU machine?", "pull the new commits from it": the answer says
where its code was last read from and when (kernel/adopt_origin.py: fetched from its origin, only a local copy, or
the origin did not answer), the last look upstream with its new commits, and proposes the signed sync
(``sync_upstream``: a read-only fetch into Rihmasto's own copy; the person's folders are never moved, and main takes
in only an upstream change a person accepted). A local clone behind its fetched origin is named, with how far behind
(kernel/origin_ahead.py). A read is never called fresh: it says when it happened. Anything else returns None.
"""

from __future__ import annotations

import re
from typing import Any

# "Is it behind?" asks about its code alone or against where the code lives; "is it behind schedule?" is not this.
_FRESH = r"(up to date|current|behind|stale|in sync)"
_WHERE = (r"\s*[?.!]*\s*$|\s+((with|on|from|against|to) )?(its |the )?"
          r"(upstream|origin|remote|repo|repository|github|\w+ machine)")
ASKS = re.compile(
    rf"\b(is (the|its) code {_FRESH}|is (it|this) {_FRESH}(?={_WHERE})|(are|is) there (any )?new commits?|"
    r"new commits? (on|from|at)|(pull|fetch|get|sync|bring)( in)? (the )?(new|latest) commits?|"
    r"(latest|newest) commits? (on|from)|onko (se )?ajan tasalla|uusia committeja)\b", re.I)


def _looked(project: Any) -> str:
    sync = (project.read("adopted.json") or {}).get("last_sync") or {}
    if not sync.get("at"):
        return "Its upstream was not looked at since it was brought in."
    when = str(sync["at"])[:16].replace("T", " ")
    if sync.get("origin") is False:     # never a count the origin did not give (sweep SW-adopt-data-2)
        local = sync.get("new_commits") or 0
        return (f"Last look upstream {when} UTC: not measured, its origin did not answer, so only the local copy was "
                "read" + (f" ({local} new commit(s) there)." if local else "."))
    return f"Last look upstream {when} UTC: {sync.get('new_commits', 0)} new commit(s) since it was brought in."


def _next(factory: Any, here: Any, persona: str, origin: dict[str, Any] | None) -> tuple[str, str, str, list[Any]]:
    """The next step, by state: test an origin that did not answer, decide the open upstream card, else Sync."""
    from kernel import assistant_ops, upstream_cards

    title = here.meta.get("title") or here.pid
    sync_op = assistant_ops.proposal(factory, "sync_upstream", {"project": here.pid}, persona=persona, project=here,
                                     summary=f"Sync {title}'s code from where it lives")
    cards = upstream_cards.open_cards(here)
    if origin and origin["state"] == "unreachable":
        return (" Next step: test the connection (Settings, Test connection), then Sync again; until it answers only "
                "the local copy is read.", "#/settings", "reach_test", [sync_op])
    if cards:
        route = f"#/p/{here.pid}/inbox/{cards[-1]['id']}"
        return (f" Next step: decide {cards[-1]['id']} in the Inbox.", route, "decide",
                [{"action": "open", "args": {"route": route}, "why": "Take me there", "project": here.pid}])
    return (" Next step: confirm Sync below: it fetches the code read-only into Rihmasto's copy (your folders are "
            "never changed; main takes in only an upstream change a person accepted); a change card opens only when "
            "the code moved since the last look.",
            f"#/p/{here.pid}/context?source=repository", "data_sync", [sync_op])


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The answer when the question asks whether the open (or named) adopted project's code is up to date."""
    if not ASKS.search(str(question or "")):
        return None
    from kernel import adopt, origin_ahead, upstream_cards
    from kernel.assistant_howto import named_project

    here = named_project(factory, question, project.pid if project is not None else None) or project
    if here is None or here.pid.startswith("_") or not adopt.is_adopted(here):
        return None
    title = here.meta.get("title") or here.pid
    origin = __import__("kernel.machine_fetch", fromlist=["x"]).origin_said(here)   # a copy on a machine too
    step, route, control, propose = _next(factory, here, persona, origin)
    behind = origin_ahead.ahead(here) if origin else None         # the person's clone behind its origin: said
    text = (f"{title}: " + (f"{origin['line']} " if origin else "") + _looked(here) + upstream_cards.said(here)
            + (f" {behind['line']}" if behind else "") + step)
    route_back = {"action": "open", "args": {"route": route}, "why": "Take me there", "project": here.pid}
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": [p for p in propose if p] or [route_back],
            "dropped": [], "sources": [], "by": "rule", "matches": [control]}


__all__ = ["ASKS", "answer"]
