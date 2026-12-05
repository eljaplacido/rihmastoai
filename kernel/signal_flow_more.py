"""The Square's flow, said honestly (FR-SIG1-AC-4): who was told and how, what was fixed but not said back, what was
fixed outside Rihmasto, and how long fixing took.

``told(r)`` says whether the person who reported a signal can see what became of it, and on what basis:

- ``marked``: a person marked the reporter told, or the reporter gave their own verdict on their Try it report
  (kernel/signal_marks.py);
- ``tryit``: a Try it report (or a website chat's card) decided: the reporter sees it where they reported it;
- ``loop_live``: a report about Rihmasto fixed and running here (kernel/feedback_loop.py ``live``): said back on Your
  feedback; one fixed and not running yet is not told;
- ``tracker_closed``: an issue closed or fixed on its tracker (GitHub notifies whoever opened it);
- ``held_decided``: a need a person logged on the Square whose change was decided.

``extras`` adds to the flow: how many were told by each basis, how many are fixed but not told yet, how many were
fixed by their source's own record with no Rihmasto change covering them, and the median days from arrived to fixed
over the records that say both dates (None when none do: said "not measured", never 0).
"""

from __future__ import annotations

import datetime as dt
import statistics
from collections import Counter
from typing import Any

BASIS = {"marked": "marked told", "tryit": "on Try it", "loop_live": "live in Rihmasto",
         "tracker_closed": "closed on their tracker", "held_decided": "decided on the Square"}
DONE = ("fixed", "closed")


def told(r: dict[str, Any]) -> str | None:
    """The basis on which the reporter was told, or None."""
    from kernel.signal_marks import own_verdict

    status = r.get("status")
    if r.get("told") or own_verdict(r):
        return "marked"
    if r.get("source") == "tryit" and status not in (None, "open"):
        return "tryit"
    if r.get("family") == "rihmasto":
        return "loop_live" if status == "fixed" and r.get("live") else None
    if r.get("kind") == "issue" and status in DONE:
        return "tracker_closed"
    if r.get("source") == "held" and status == "fixed" and r.get("who"):
        return "held_decided"
    return None


def _day(at: Any) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(at or "")[:10])
    except ValueError:
        return None


def median_days(recs: list[dict[str, Any]]) -> float | None:
    """Days from arrived to fixed, the median over the records that say both; None when none does."""
    days = []
    for r in recs:
        a, f = _day(r.get("at")), _day(r.get("fixed_at"))
        if a and f and f >= a:
            days.append((f - a).days)
    return float(statistics.median(days)) if days else None


def extras(recs: list[dict[str, Any]], changed: set[str]) -> dict[str, Any]:
    """The flow's honest additions (see the module's docstring); ``changed``: the refs a Rihmasto change covers."""
    by = Counter(b for b in (told(r) for r in recs) if b)
    done = [r for r in recs if r.get("status") in DONE]
    outside = [r for r in done if r["ref"] not in changed and r.get("source") not in ("tryit", "held")
               and r.get("family") != "rihmasto"]
    return {"told_by": dict(by), "fixed_not_told": sum(1 for r in done if not told(r)),
            "fixed_outside": len(outside), "median_days_to_fixed": median_days(done)}


def basis_said(by: dict[str, int]) -> str:
    """'3 on Try it, 2 live in Rihmasto, 1 closed on their tracker', or how none was."""
    parts = [f"{n} {BASIS[k]}" for k, n in sorted(by.items(), key=lambda kv: -kv[1])]
    return ", ".join(parts) if parts else "nobody was told yet by any record Rihmasto reads"


def keep(r: dict[str, Any], state: str | None) -> bool:
    """The stream's state filters ``told`` and ``untold`` (fixed, not said back yet)."""
    if state == "told":
        return told(r) is not None
    if state == "untold":
        return r.get("status") in DONE and told(r) is None
    return True


__all__ = ["BASIS", "basis_said", "extras", "keep", "median_days", "told"]
