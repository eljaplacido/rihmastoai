"""Paired effects read from the records (FR-CAU1): did a release help, did a lesson's check help.

kernel/causal_core.py does the arithmetic; this reads the pairs, by rule, from what was measured:

- ``release_effect``: the units are the production probe's checks (``/health`` and each probe criterion); each unit's
  failure rate under the release before and under this one is a pair (kernel/operate.py writes ops/probes.jsonl).
  Lower is better.
- ``lesson_effect``: the units are the projects a recurring lesson was seen in; each project's gate failure rate
  before the lesson was kept and after it is a pair (kernel/learn.py attaches it to its default-check proposal).

A unit measured on one side only is left out; too few pairs is "not measured", never an effect of 0.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from kernel.causal_core import ladder, paired_effect, risk_of
from kernel.store import Factory, Project


def _rates(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Each probe unit's failure rate over the rounds: /health and every criterion that was measured."""
    seen: defaultdict[str, list[int]] = defaultdict(list)
    for r in rows:
        health = r.get("health") or {}
        if "ok" in health:
            seen["/health"].append(0 if health["ok"] else 1)
        for s in r.get("scenarios") or []:
            if s.get("criterion") and s.get("verdict") in ("passed", "failed"):
                seen[str(s["criterion"])].append(0 if s["verdict"] == "passed" else 1)
    return {unit: sum(v) / len(v) for unit, v in seen.items() if v}


def _by_release(project: Project) -> dict[int, list[dict[str, Any]]]:
    from kernel.maintain_stage import probes

    by_rel: defaultdict[int, list[dict[str, Any]]] = defaultdict(list)
    for r in probes(project):
        if isinstance(r.get("release"), int):
            by_rel[r["release"]].append(r)
    return dict(by_rel)


def _unmeasured(probed: list[int], after: int | None, by_rel: dict[int, Any]) -> str | None:
    """Why the effect of ``after`` cannot be read, or None when it can."""
    if not probed:
        return "no production probe has run"
    if after is None or after not in by_rel:
        return f"release {after} has no production probe round"
    if not any(n < after for n in probed):
        return f"no release before {after} was probed in production"
    return None


def release_effect(project: Project, release: int | None = None) -> dict[str, Any]:
    """The paired effect of ``release`` (the newest probed one by default) against the release probed before it."""
    by_rel = _by_release(project)
    probed = sorted(by_rel)
    after = release if release is not None else (probed[-1] if probed else None)
    why = _unmeasured(probed, after, by_rel)
    if why or after is None:
        effect = {"measured": False, "n": 0, "effect": None, "interval": None, "why": f"not measured: {why}"}
        return {"release": after, "before": None, "units": [], "effect": effect,
                "ladder": ladder(effect, risk_of(project))}
    before = [n for n in probed if n < after][-1]
    b, a = _rates(by_rel[before]), _rates(by_rel[after])
    units = sorted(set(b) | set(a))
    effect = paired_effect([b.get(u) for u in units], [a.get(u) for u in units])
    return {"release": after, "before": before, "units": [{"unit": u, "before": b.get(u), "after": a.get(u)}
                                                          for u in units],
            "effect": effect, "ladder": ladder(effect, risk_of(project), better="lower"), "metric": "failure rate"}


def _gate_rate(project: Project, since: str | None, until: str | None) -> float | None:
    def within(at: str) -> bool:
        return (since is None or at >= since) and (until is None or at < until)

    rows = [r for r in project.ledger().of_kind("gate") if within(str(r["event"].get("at")))]
    verdicts = [r["event"]["payload"].get("verdict") for r in rows]
    judged = [v for v in verdicts if v in ("passed", "failed")]
    return sum(v == "failed" for v in judged) / len(judged) if judged else None


def lesson_effect(factory: Factory, entry: dict[str, Any]) -> dict[str, Any]:
    """The paired effect, across the projects a lesson class was seen in, of keeping the lesson on their gate
    failure rate (before the lesson was kept vs after). Reads only."""
    from kernel.learn import lessons

    first: dict[str, str] = {}
    for item in lessons(factory):
        if item["class"] == entry.get("class") and item.get("at"):
            first[item["project"]] = min(first.get(item["project"], item["at"]), item["at"])
    before, after = [], []
    for pid in entry.get("projects") or []:
        at = first.get(pid)
        try:
            project = factory.project(pid)
        except KeyError:
            continue
        before.append(_gate_rate(project, None, at) if at else None)
        after.append(_gate_rate(project, at, None) if at else None)
    effect = paired_effect(before, after)
    return {"effect": effect, "ladder": ladder(effect, "high", better="lower"), "metric": "gate failure rate"}
