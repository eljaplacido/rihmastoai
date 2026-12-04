"""The ledger's activity for its chart (FR-VIZ3-AC-2): the project's records per day by kind, and its decisions per
accountable person, with the chain's verdict kept on top.

The Ledger view's payload has counts and the decisions, not each record's day and kind; this helper reads them from
the ledger itself so the chart (cockpit/static/runviz.js ``ledgerActivity``) draws columns per day stacked by kind of
record and lanes of decisions per person. Kinds beyond the busiest ``TOP`` are counted as "other". A record with no
time is counted apart (``undated``), never put on a day it did not happen. Reading only.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from typing import Any

TOP = 6
DAYS = 30


def _per_day(records: list[dict[str, Any]]) -> tuple[Counter[str], dict[str, Counter[str]], int]:
    """Every kind's count, each day's counts by kind, and how many records have no time."""
    kinds: Counter[str] = Counter()
    by_day: dict[str, Counter[str]] = {}
    undated = 0
    for r in records:
        ev = r.get("event") or {}
        at = str(ev.get("at") or "")
        day = at[:10]
        try:
            if len(day) < 10:
                raise ValueError("short")
            day = dt.date.fromisoformat(day).isoformat()
        except ValueError:
            undated += 1
            continue
        kinds[str(ev.get("kind"))] += 1
        by_day.setdefault(day, Counter())[str(ev.get("kind"))] += 1
    return kinds, by_day, undated


def _day(d: str, c: Counter[str], top: list[str]) -> dict[str, Any]:
    kept = {k: c[k] for k in top if c.get(k)}
    other = sum(n for k, n in c.items() if k not in top)
    return {"day": d, "kinds": kept | ({"other": other} if other else {}), "total": sum(c.values())}


def _decisions(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in records:
        ev = r.get("event") or {}
        if ev.get("kind") == "decision":
            p = ev.get("payload") or {}
            out.append({"seq": r.get("seq"), "at": ev.get("at"), "person": p.get("person"),
                        "persona": p.get("persona"), "verdict": p.get("verdict"), "card": p.get("card")})
    return out[-200:]


def activity(project: Any, days: int = DAYS) -> dict[str, Any]:
    """The ledger's records per day by kind (the last ``days``), its decisions and the chain's verdict."""
    led = project.ledger()
    records = [r for r in led.records() if isinstance(r, dict)]
    check = led.verify()
    today = project.factory.clock.now().date()
    kinds, by_day, undated = _per_day(records)
    top = [k for k, _ in kinds.most_common(TOP)]
    window = sorted(d for d in by_day if (today - dt.date.fromisoformat(d)).days < days)
    return {"project": project.pid, "records": len(records), "intact": bool(check.intact),
            "broken_seq": getattr(check, "broken_seq", None), "kinds": top + (["other"] if len(kinds) > TOP else []),
            "days": [_day(d, by_day[d], top) for d in window], "window_days": days, "undated": undated,
            "decisions": _decisions(records)}
