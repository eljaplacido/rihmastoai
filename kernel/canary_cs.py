"""An anytime-valid confidence sequence for a canary (FR-CAU2): read at every look, in shadow first.

The canary (kernel/operate.py ``canary``) decides on one fixed sample: abort when the candidate's error rate is above
the current release's plus a tolerance. Looking again and again at a fixed-sample rule inflates its false alarms.
This sequence may be read at every look and stopped at any time, and still claims wrongly at most ``alpha`` of the
time over all looks together.

Each side's errors are bounded observations (0 or 1), so each mean has a two-sided normal-mixture boundary for
sub-Gaussian sums (variance proxy 1/4) that holds uniformly over time (Robbins; Howard, Ramdas, McAuliffe and
Sekhon, 2021): after ``n`` observations with ``v = n / 4``, ``|sum - n * mean| <= sqrt((v + rho) * ln((v + rho) /
(rho * a**2)))`` for all ``n`` at once with probability ``1 - a``. Each side takes ``alpha / 2``, so the interval for
the difference ``candidate - current`` is the two intervals' difference, valid at every look with ``1 - alpha``.
With no current release the candidate is held against zero, as the canary does.

The reading at a look is ``promote`` (the whole interval is at or below the tolerance), ``abort`` (the whole
interval is above it) or ``continue`` (not decided yet: more looks). In **shadow** (the default, platform-wide) the
reading is recorded beside the canary's own decision in the release record (``canary_sequence``) and changes
nothing; ``mode`` says so and where it is set: shadow is the platform default, and no project overrides it yet (a
per-project setting that lets the sequence decide is a later step, made only once its shadow readings agreed).
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

ALPHA = 0.05
RHO = 10.0          # the mixture's width: tightest around a few dozen observations a side
PLATFORM_DEFAULT = "shadow"


def half_width(n: int, alpha: float, rho: float = RHO) -> float:
    """The time-uniform half-width of a mean of ``n`` observations in [0, 1], at level ``alpha``."""
    if n <= 0:
        return math.inf
    v = n / 4.0
    return math.sqrt((v + rho) * math.log((v + rho) / (rho * alpha * alpha))) / n


def _side(errors: int, n: int, alpha: float) -> tuple[float, float, float]:
    mean = errors / n if n else 0.0
    w = half_width(n, alpha)
    return mean, max(0.0, mean - w), min(1.0, mean + w)


def reading(cand_errors: int, cand_n: int, cur_errors: int | None = None, cur_n: int | None = None, *,
            tolerance: float = 0.02, alpha: float = ALPHA) -> dict[str, Any]:
    """The sequence's reading at one look: the interval for ``candidate - current`` and promote, abort or continue."""
    if cand_n <= 0:
        return {"decision": "continue", "interval": None, "difference": None, "looks_n": 0, "alpha": alpha,
                "tolerance": tolerance, "why": "not measured: the candidate has no observation yet"}
    c, c_lo, c_hi = _side(cand_errors, cand_n, alpha / 2)
    if cur_n:
        b, b_lo, b_hi = _side(int(cur_errors or 0), cur_n, alpha / 2)
    else:
        b = b_lo = b_hi = 0.0       # no current release: held against zero
    lo, hi = c_lo - b_hi, c_hi - b_lo
    if hi <= tolerance:
        decision, why = "promote", f"the whole interval [{lo:+.4f}, {hi:+.4f}] is within the tolerance {tolerance}"
    elif lo > tolerance:
        decision, why = "abort", f"the whole interval [{lo:+.4f}, {hi:+.4f}] is above the tolerance {tolerance}"
    else:
        decision, why = "continue", f"the interval [{lo:+.4f}, {hi:+.4f}] holds the tolerance {tolerance}: more looks"
    return {"decision": decision, "interval": [round(lo, 4), round(hi, 4)], "difference": round(c - b, 4),
            "candidate_n": cand_n, "current_n": cur_n or 0, "alpha": alpha, "tolerance": tolerance, "why": why}


def sequence(looks: Iterable[tuple[int, int, int, int]], *, tolerance: float = 0.02,
             alpha: float = ALPHA) -> list[dict[str, Any]]:
    """The reading at every look of a stream: each look is (candidate errors, candidate n, current errors, current n)
    so far."""
    return [reading(ce, cn, be, bn, tolerance=tolerance, alpha=alpha) for ce, cn, be, bn in looks]


def mode(project: Any = None) -> dict[str, Any]:
    """Whether the sequence only reads (shadow) or decides, and where that is set: shadow, the platform's default."""
    return {"mode": PLATFORM_DEFAULT, "scope": "platform default", "decides": False}


def shadow(candidate: dict[str, Any], current: dict[str, Any], *, tolerance: float, decision: str,
           project: Any = None) -> dict[str, Any]:
    """The reading beside the canary's own ``decision`` (kernel/operate.py), from its two sides' samples and errors."""
    got = reading(int(candidate.get("errors") or 0), int(candidate.get("sample") or 0),
                  int(current.get("errors") or 0), int(current.get("sample") or 0), tolerance=tolerance)
    agrees = got["decision"] == decision or got["decision"] == "continue"
    return {**got, **mode(project), "decided": False, "canary_decision": decision, "agrees": agrees}
