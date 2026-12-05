"""The yield scheduler, in shadow first: lane capacity proposed from verified progress per euro (FR-F1).

The lane pool has a fixed size (GF_LANES_SIZE, default 3; kernel/lanes.py) and a project's build runs one cell at a
time. Here each **lane** (project x role x model x work class) is read over a sliding window from the projects'
ledgers (kernel/agentops_runs.py: every run with the gate verdict its work fed, and its priced cost):

- ``verified``: runs whose work passed its gate; ``spent``: the priced cost of its runs (a local model costs 0, an
  unpriced run is counted apart and makes the euro side not measured);
- ``yield``: verified progress per euro (verified / spent), or per run for a lane that spent nothing;
- ``reliability``: per role, model and work class across projects, a Beta-Binomial belief (a uniform prior, +1 per
  gate passed, +1 per gate failed): its mean and a 90% interval; fewer trials than ``MIN_TRIALS`` reads not measured;
- ``proposed``: the lane's concurrent cells, grown additively (+1) when it is reliable and yields at least the
  median, shrunk multiplicatively (halved, at least 1) when it is unreliable or yields under half the median, else
  kept; a lane not measured keeps what is used. Bounded by the pool.

The **pool** follows the same AIMD from the pool in use (the fixed size, or in applied mode the last applied size):
+1 when more measured lanes would grow than shrink, halved (at least 1) when more would shrink, else kept; never more
than ``GF_LANES_MAX`` (default twice the fixed size). Its ``yield`` (the lanes' median) is the home's yield in a shared
quota's fair split (kernel/shared_quota.py).

**Shadow** (the default) only proposes: ``record`` puts ``capacity_proposed`` beside the size actually used in the
factory's ledger when the evidence (each lane's runs and proposal) or where applied is in force changed; nothing in
the lanes changes. **Applied** is IT's setting (platform-wide, or per project): ``pool_size(project)`` then records a
step when new verified progress came in, under IT's standing setting, and gives the lanes that project's cells take
the latest proposal; a project left in shadow keeps the fixed size. Setting the mode is signed and recorded
(``capacity_mode_set``). Reading writes nothing.
"""

from __future__ import annotations

import math
import os
from statistics import median
from typing import Any

FILE = "capacity.json"
MODES = ("shadow", "applied")
SETTERS = ("it",)
MIN_TRIALS = 5
RELIABLE, UNRELIABLE = 0.7, 0.4
WINDOW = "30d"
Z90 = 1.645


class CapacityRefused(ValueError):
    """A capacity setting the rules refuse: no person, a persona that may not, or an unknown mode."""


def fixed_size() -> int:
    try:
        return max(1, int(os.environ.get("GF_LANES_SIZE", "3")))
    except ValueError:
        return 3


def max_size() -> int:
    try:
        return max(1, int(os.environ.get("GF_LANES_MAX", str(2 * fixed_size()))))
    except ValueError:
        return 2 * fixed_size()


def _store(factory: Any, create: bool = False) -> Any:
    """The factory's own project holding the yield scheduler's mode."""
    from kernel.learn import factory_project

    return factory_project(factory, create=create) if factory is not None else None


def setting(factory: Any) -> dict[str, Any]:
    """The mode in force: the platform's and each project's own, with where each comes from."""
    store = _store(factory)
    doc = (store.read(FILE, {}) if store is not None else {}) or {}
    return {"mode": doc.get("mode") if doc.get("mode") in MODES else "shadow",
            "scope": "platform" if doc.get("mode") in MODES else "default",
            "projects": {k: v for k, v in (doc.get("projects") or {}).items() if v in MODES},
            "by": doc.get("by"), "at": doc.get("at")}


def mode_for(factory: Any, pid: str | None) -> tuple[str, str]:
    """(mode, scope) for a project: its own setting, else the platform's, else shadow."""
    s = setting(factory)
    if pid and pid in s["projects"]:
        return s["projects"][pid], "project"
    return s["mode"], s["scope"]


def _work_class(payload: dict[str, Any]) -> str:
    role = str(payload.get("role") or "builder")
    return str(payload.get("work_class") or {"builder": "build", "verifier": "verify"}.get(role, "analyse"))


def _lanes(factory: Any, window: str) -> dict[tuple[str, str, str, str], dict[str, Any]]:
    from kernel import agentops_runs
    from kernel.insights.base import Scope

    scope = Scope(factory, window=window)
    fed = agentops_runs.gates(scope)
    out: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for p, _, pl, rec, _ in agentops_runs.events(scope):
        if agentops_runs.stand_in(pl):
            continue
        key = (p.pid, str(pl.get("role") or "builder"), str(pl.get("model") or "unknown"), _work_class(pl))
        lane = out.setdefault(key, {"runs": 0, "verified": 0, "failed": 0, "spent": 0.0, "unpriced": 0,
                                    "title": str(p.meta.get("title") or p.pid)})
        lane["runs"] += 1
        verdict = fed.get((p.pid, int(rec.get("seq") or 0)))
        lane["verified"] += verdict == "passed"
        lane["failed"] += verdict == "failed"
        raw = pl.get("cost")
        cost: dict[str, Any] = raw if isinstance(raw, dict) else {}
        if cost.get("measured") and isinstance(cost.get("amount"), (int, float)):
            lane["spent"] += float(cost["amount"])
        else:
            lane["unpriced"] += 1
    return out


def belief(passed: int, failed: int) -> dict[str, Any]:
    """A Beta(1 + passed, 1 + failed) belief: its mean and a 90% interval; not measured under MIN_TRIALS."""
    n = passed + failed
    if n < MIN_TRIALS:
        return {"measured": False, "trials": n, "why": f"{n} of {MIN_TRIALS} gated runs needed to judge"}
    a, b = 1 + passed, 1 + failed
    mean = a / (a + b)
    sd = math.sqrt(a * b / ((a + b) ** 2 * (a + b + 1)))
    return {"measured": True, "trials": n, "mean": round(mean, 3), "low": round(max(0.0, mean - Z90 * sd), 3),
            "high": round(min(1.0, mean + Z90 * sd), 3)}


def _yield(lane: dict[str, Any]) -> float | None:
    if lane["unpriced"] or not lane["runs"]:
        return None
    return lane["verified"] / lane["spent"] if lane["spent"] > 0 else lane["verified"] / lane["runs"]


def _propose(used: int, rel: dict[str, Any], y: float | None, mid: float | None) -> tuple[int, str]:
    """AIMD: +1 when reliable and at or over the median yield, halved when unreliable or under half of it."""
    if not rel["measured"]:
        return used, f"not measured: {rel['why']}"
    if rel["mean"] < UNRELIABLE or (y is not None and mid and y < mid / 2):
        return max(1, used // 2), "shrink: unreliable or under half the median yield"
    if rel["mean"] >= RELIABLE and (y is None or mid is None or y >= mid):
        why = "grow: reliable (cost not priced)" if y is None else "grow: reliable, yield at or over the median"
        return min(max_size(), used + 1), why
    return used, "keep: neither clearly better nor worse"


def _medians(lanes: dict[tuple[str, str, str, str], dict[str, Any]]) -> tuple[float | None, float | None]:
    """Separate medians for priced lanes (verified/euro) and free/local lanes (verified/run)."""
    priced = [y for lane in lanes.values() if lane["spent"] > 0 and (y := _yield(lane)) is not None]
    free = [y for lane in lanes.values() if lane["spent"] == 0 and (y := _yield(lane)) is not None]
    return (median(priced) if priced else None, median(free) if free else None)


def read(factory: Any, window: str = WINDOW) -> dict[str, Any]:
    """Every lane's yield and reliability, and its proposed cells beside what is used."""
    lanes = _lanes(factory, window)
    beliefs: dict[tuple[str, str, str], dict[str, int]] = {}
    for (_, role, model, wc), lane in lanes.items():
        t = beliefs.setdefault((role, model, wc), {"passed": 0, "failed": 0})
        t["passed"] += lane["verified"]
        t["failed"] += lane["failed"]
    rel = {k: belief(v["passed"], v["failed"]) | {"role": k[0], "model": k[1], "work_class": k[2]}
           for k, v in beliefs.items()}
    priced_mid, free_mid = _medians(lanes)
    pool_mid = priced_mid if priced_mid is not None else free_mid
    rows = []
    for (pid, role, model, wc), lane in sorted(lanes.items()):
        y = _yield(lane)
        cells, why = _propose(1, rel[(role, model, wc)], y, priced_mid if lane["spent"] > 0 else free_mid)
        mode, scope = mode_for(factory, pid)
        rows.append({"key": f"{pid}/{role}/{model}/{wc}", "project": pid, "title": lane["title"], "role": role,
                     "model": model, "work_class": wc, "runs": lane["runs"], "verified": lane["verified"],
                     "failed": lane["failed"], "spent": round(lane["spent"], 4), "unpriced": lane["unpriced"],
                     "yield": None if y is None else round(y, 3), "used": 1, "proposed": cells, "why": why,
                     "mode": mode, "scope": scope, "reliability": rel[(role, model, wc)]})
    s = setting(factory)
    current = _in_use(factory, s)
    pool = {"fixed": fixed_size(), "max": max_size(), "current": current, "proposed": _pool(rows, current),
            "yield": None if pool_mid is None else round(pool_mid, 4)}
    return {"window": window, "setting": s, "pool": pool,
            "lanes": rows, "reliability": sorted(rel.values(), key=lambda r: (-(r.get("mean") or -1), r["role"])),
            "line": line(rows), "last": last_recorded(factory), "measured_at": factory.clock.stamp()}


def _applied(s: dict[str, Any]) -> list[str]:
    """Where applied is in force: ``*`` platform-wide, else the projects set to it."""
    return ["*"] if s["mode"] == "applied" else sorted(p for p, m in s["projects"].items() if m == "applied")


def _in_use(factory: Any, s: dict[str, Any]) -> int:
    """The pool in use: the last applied proposal while applied is in force anywhere, else the fixed size."""
    last = last_recorded(factory) or {}
    if not _applied(s) or not last.get("applied"):
        return fixed_size()
    return max(1, min(max_size(), int((last.get("pool") or {}).get("proposed") or fixed_size())))


def _verdicts(rows: list[dict[str, Any]]) -> tuple[int, int]:
    """(lanes that would grow, lanes that would shrink), by the AIMD's verdict: a lane on one cell that would shrink
    stays on one, yet it counts against the pool."""
    return (sum(1 for r in rows if r["why"].startswith("grow")), sum(1 for r in rows if r["why"].startswith("shrink")))


def _pool(rows: list[dict[str, Any]], current: int) -> int:
    """AIMD on the pool in use: +1 when more measured lanes would grow than shrink, halved when more would shrink."""
    grow, shrink = _verdicts(rows)
    step = current + 1 if grow > shrink else max(1, current // 2) if shrink > grow else current
    return max(1, min(max_size(), step))


def line(rows: list[dict[str, Any]]) -> str:
    from kernel.work_structures import plural

    if not rows:
        return "Not measured: no agent run through Rihmasto's lanes in 30 days, so no lane has a yield yet."
    grow, shrink = _verdicts(rows)
    nm = sum(1 for r in rows if not r["reliability"]["measured"])
    return (f"{plural(len(rows), 'lane')}: {grow} would grow, {shrink} would shrink, {nm} not measured yet; "
            "each build runs one cell at a time.")


def last_recorded(factory: Any) -> dict[str, Any] | None:
    store = _store(factory)
    recs = store.ledger().of_kind("capacity_proposed") if store is not None else []
    return dict(recs[-1]["event"]["payload"], at=recs[-1]["event"].get("at")) if recs else None


def record(factory: Any, *, person: str, persona: str, why: str = "recorded") -> dict[str, Any] | None:
    """Put the proposal beside the size used in the factory's ledger (``capacity_proposed``), when the evidence (each
    lane's runs and proposal) or where applied is in force changed: one AIMD step per new evidence."""
    got = read(factory)
    lanes = {r["key"]: {"used": r["used"], "proposed": r["proposed"], "runs": r["runs"]} for r in got["lanes"]}
    last = got["last"] or {}
    applied = _applied(got["setting"])
    if last and last.get("lanes") == lanes and (last.get("applied") or []) == applied:
        return None
    payload = {"lanes": lanes, "pool": got["pool"], "mode": got["setting"]["mode"], "applied": applied, "why": why,
               "person": person, "persona": persona}
    _store(factory, create=True).log("capacity_proposed", payload)
    return payload


def set_mode(factory: Any, mode: str, *, person: str, persona: str, project: str | None = None) -> dict[str, Any]:
    """IT sets shadow or applied, platform-wide or for one project; signed, recorded with the proposal of now."""
    from kernel import teams
    from kernel.people import is_person

    if not is_person(person):
        raise CapacityRefused(f"{person!r} is not a person: a capacity setting is signed by a named person")
    if persona not in SETTERS and not teams.is_solo(factory):
        raise CapacityRefused(f"capacity is set by IT, not {persona}: switch persona, or ask IT")
    if mode not in MODES:
        raise CapacityRefused(f"the mode is one of {', '.join(MODES)}")
    if project and not (factory.projects_dir / project / "project.json").exists():
        raise CapacityRefused(f"no project {project}")
    store = _store(factory, create=True)
    doc = store.read(FILE, {}) or {}
    if project:
        doc.setdefault("projects", {})[project] = mode
    else:
        doc["mode"] = mode
    doc.update(by=person, at=factory.clock.stamp())
    store.write(FILE, doc)
    store.log("capacity_mode_set", {"mode": mode, "project": project, "scope": "project" if project else "platform",
                                    "person": person, "persona": persona})
    record(factory, person=person, persona=persona, why=f"mode set to {mode}")
    return {"setting": setting(factory), "said": f"Capacity is {mode} {'for ' + project if project else 'everywhere'}"
            f", signed by {person}."}


def pool_size(project: str | None = None) -> int:
    """The lanes a build may take: the fixed size, or where applied is in force (platform-wide, or for ``project``)
    the latest proposal, stepped when new verified progress came in (recorded under IT's standing setting), from the
    home the environment names; anything unreadable keeps the fixed size."""
    from kernel.store import home_from_env

    home = home_from_env()
    if not home:
        return fixed_size()
    try:
        from kernel.store import Factory

        factory = Factory(home)
        if mode_for(factory, project)[0] != "applied":
            return fixed_size()
        s = setting(factory)
        record(factory, person=str(s.get("by") or "it"), persona="it", why="applied: new verified progress")
        last = last_recorded(factory) or {}
        return max(1, min(max_size(), int((last.get("pool") or {}).get("proposed") or fixed_size())))
    except (OSError, ValueError, KeyError, TypeError, ImportError):
        return fixed_size()


__all__ = ["CapacityRefused", "MODES", "belief", "line", "mode_for", "pool_size", "read", "record", "set_mode",
           "setting"]
