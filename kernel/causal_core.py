"""The causal layer's core (FR-CAU1): a paired effect with its interval, and a decision ladder that reads it.

Standard library only, pure functions, the same inputs give the same answer.

- ``paired_effect(before, after)``: the same units measured twice (each criterion's failure rate under the release
  before and the one after, each project's gate failure rate before and after a lesson): the mean difference
  ``after - before`` with a 95 % t interval. Fewer than ``MIN_PAIRS`` pairs is **not measured**: no effect is
  claimed from too little, and never a zero.
- ``ladder(effect, risk, better=...)``: what the effect lets a person do, one rung of four:

  - **act**: the interval lies wholly on the good side and the risk is low;
  - **act with approval**: the same, at high risk (production, a regulated posture): a person approves first;
  - **experiment**: the interval holds zero: a trial sized to see the observed effect (``trial_size``) decides;
  - **refuse**: the interval lies wholly on the bad side.

  Not measured is its own rung: **measure first**, saying how many pairs are missing.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from typing import Any

MIN_PAIRS = 3
NOT_MEASURED = "not measured"
# Two-sided 95 % critical values of Student's t by degrees of freedom; above 30 the normal's 1.96.
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
       11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
       21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042}
Z95, Z80 = 1.96, 0.8416     # a two-sided 5 % test with 80 % power, for sizing a trial
RUNGS = ("act", "act with approval", "experiment", "refuse", "measure first")


def t95(df: int) -> float:
    return T95.get(df, Z95) if df >= 1 else math.inf


def paired_effect(before: Sequence[float | None], after: Sequence[float | None]) -> dict[str, Any]:
    """The mean of ``after - before`` over the pairs both sides measured, with its 95 % t interval."""
    if len(before) != len(after):
        raise ValueError("a paired effect needs the same units before and after")
    diffs = [float(a) - float(b) for b, a in zip(before, after, strict=True) if b is not None and a is not None]
    n = len(diffs)
    if n < MIN_PAIRS:
        return {"measured": False, "n": n, "effect": None, "interval": None, "sd": None,
                "why": f"{NOT_MEASURED}: {n} pair(s) measured on both sides, {MIN_PAIRS} needed"}
    mean = statistics.fmean(diffs)
    sd = statistics.stdev(diffs)
    half = t95(n - 1) * sd / math.sqrt(n)
    return {"measured": True, "n": n, "effect": round(mean, 6), "sd": round(sd, 6),
            "interval": [round(mean - half, 6), round(mean + half, 6)],
            "why": f"mean difference {mean:+.4g} over {n} pairs, "
                   f"95 % interval [{mean - half:+.4g}, {mean + half:+.4g}]"}


def trial_size(sd: float | None, effect: float | None, *, floor: int = MIN_PAIRS) -> int | None:
    """Pairs a trial needs to see ``effect`` with a 5 % two-sided test at 80 % power; None when it cannot be sized."""
    if sd is None or effect is None or effect == 0:
        return None
    if sd == 0:
        return floor
    return max(floor, math.ceil(((Z95 + Z80) * sd / abs(effect)) ** 2))


def ladder(effect: dict[str, Any], risk: str = "low", *, better: str = "lower") -> dict[str, Any]:
    """The rung of the decision ladder the paired effect reaches (see the module's docstring). ``better`` says which
    direction is good: "lower" for a failure rate, "higher" for a pass rate."""
    if better not in ("lower", "higher"):
        raise ValueError("better is 'lower' or 'higher'")
    if not effect.get("measured"):
        return {"rung": "measure first", "why": effect.get("why") or NOT_MEASURED,
                "trial": {"pairs": MIN_PAIRS, "have": effect.get("n", 0)}}
    lo, hi = effect["interval"]
    good = hi < 0 if better == "lower" else lo > 0
    bad = lo > 0 if better == "lower" else hi < 0
    if good:
        rung = "act" if risk == "low" else "act with approval"
        why = f"the whole interval [{lo:+.4g}, {hi:+.4g}] is on the good side ({better} is better)"
        if rung == "act with approval":
            why += f"; at {risk} risk a person approves first"
        return {"rung": rung, "why": why, "trial": None}
    if bad:
        return {"rung": "refuse", "why": f"the whole interval [{lo:+.4g}, {hi:+.4g}] is on the bad side", "trial": None}
    pairs = trial_size(effect.get("sd"), effect.get("effect"))
    sized = f"a trial of {pairs} pairs would see an effect of {effect['effect']:+.4g}" if pairs else \
        "no effect was seen at all: a trial cannot be sized from it"
    return {"rung": "experiment", "why": f"the interval [{lo:+.4g}, {hi:+.4g}] holds zero: {sized}",
            "trial": {"pairs": pairs, "have": effect["n"]}}


def risk_of(project: Any) -> str:
    """High for a project in production or under a regulated posture, else low."""
    meta = getattr(project, "meta", {}) or {}
    posture = str((meta.get("posture") or {}).get("name") or "")
    return "high" if meta.get("maturity") == "production" or posture == "regulated" else "low"
