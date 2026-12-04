"""Ask Rihma how much feedback arrives each week and whether it grows (FR-SGA1), from the Square's own weekly volume
(kernel/signal_view.py ``volume``), by rule.

"How much feedback arrives each week?", "is feedback growing?", "signals per week on Lakeside Village": this week's
count by where it came from, the last four weeks, the trend (this week against the average of the four before:
growing, steady or fading), how many of this week's are still open, and the undated said apart. With nothing
collected it never says 0: it says nothing is collected yet and proposes collecting what Rihma found
(``connect_signal_source``). Take me there opens the Square filtered to this week.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.data_chat import _here, _out

VOLUME = re.compile(
    r"\bhow (much|many) (feedback|signals|reports)( do we get| do i get| (arrive|arrives|come|comes|per week|a week|"
    r"each week|every week|this week))|\bis (the )?(feedback|signal volume|number of (reports|signals)) (growing|"
    r"fading|rising|dropping|falling|going up|going down)|\b(signals|feedback|reports) per week\b|"
    r"\bweekly (volume|signals|feedback)\b|\bpaljonko palautetta\b", re.I)
TREND_UP, TREND_DOWN = 1.25, 0.75


def trend(this: int, before: list[int]) -> str:
    """This week against the average of the weeks before it."""
    avg = sum(before) / len(before) if before else 0.0
    if avg == 0:
        return "growing" if this else "steady"
    return "growing" if this > avg * TREND_UP else "fading" if this < avg * TREND_DOWN else "steady"


def _week(v: dict[str, Any], i: int) -> int:
    return sum(row[i] for row in v["series"].values())


def _said(v: dict[str, Any], title: str) -> str:
    n = len(v["weeks"])
    this, before = _week(v, n - 1), [_week(v, i) for i in range(max(0, n - 5), n - 1)]
    labels = {f["key"]: f["label"] for f in v["families"]}
    by = ", ".join(f"{labels.get(k, k)} {row[-1]}" for k, row in v["series"].items() if row[-1])
    last4 = ", ".join(f"{v['weeks'][i][5:]}: {_week(v, i)}" for i in range(max(0, n - 4), n))
    avg = sum(before) / len(before) if before else 0.0
    out = (f"This week on {title} (from {v['weeks'][-1]}): {this} signal{'s' if this != 1 else ''}"
           + (f" ({by})" if by else "") + f", {v['open'][-1]} of them still open. The last four weeks: {last4}. "
           f"It is {trend(this, before)}: this week against {avg:.1f} a week in the four before.")
    if v["undated"]:
        out += f" {v['undated']} more have no date, so they are counted apart, not in any week."
    return out


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """How much arrives per week and the trend, or None when the question is not about it."""
    from kernel import signal_view as sv

    if not VOLUME.search(str(question or "")):
        return None
    here = _here(factory, project, question)
    pid = here.pid if here is not None else None
    sq = sv.square(factory, pid)
    v = sq["volume"]
    title = str(here.meta.get("title") or here.pid) if here is not None else "your projects"
    if not v["families"] and not v["undated"]:
        return _nothing(factory, sq, here, title, persona)
    week = v["weeks"][-1]
    route = f"#/square?project={pid}&week={week}" if pid else f"#/square?week={week}"
    return _out(_said(v, title), route, "square_volume", [], pid)


def _nothing(factory: Any, sq: dict[str, Any], here: Any, title: str, persona: str) -> dict[str, Any]:
    """Nothing collected: never a zero, the places Rihma found proposed instead."""
    from kernel.signals_chat import _connects

    found = sq["proposals"]
    propose = _connects(factory, found, persona, here)
    pid = here.pid if here is not None else None
    said = (f"Nothing is collected yet on {title}, so how much arrives is not measured. "
            + (f"Rihma found {len(found)} place{'s' if len(found) != 1 else ''} where its users talk: confirm below "
               "and I collect them every morning." if found else "Ask \"where do my users tell me things?\" and I "
               "look for where they talk."))
    return _out(said, f"#/square?project={pid}" if pid else "#/square", "square_volume" if not propose
                else "signal_collect", propose, pid)


__all__ = ["VOLUME", "answer", "trend"]
