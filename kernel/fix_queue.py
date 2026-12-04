"""The fix queue per persona (FR-FIX1-AC-9, M-198): Rihma's suggested fixes ranked by impact, grouped into setting up
measurement and fixing the project, each saying who may confirm it, the asking persona's own first.

``queue(factory, project=None, persona=None, limit=None)`` starts from the suggestion hub (kernel/fixes_hub.py: one fix
per project and cause, already ranked) and gives each row:

- ``impact``, 0 to 100: priority weight (P1 8, P2 3, P3 1) x reach (its projects) x (1 + how busy its projects were
  in 30 days against the busiest, from each project's code areas, ``areas.json``), as a share of the largest; with
  ``impact_said`` in words;
- ``group``: ``setup`` when the fix sets up measurement (a check, a runner, a link, a scan, a connection), else
  ``fix``;
- ``may_confirm``: whose write it is (kernel/ask_gate.py ``who_may``), else the personas of its area's scorecard
  column, else everyone (an empty list); ``yours``: whether the persona is among them.

The persona's own rows come first, then the others' to confirm, each saying whose they are: nothing is hidden. A
critical fix acts on one project at a time. Reading only; Do is POST /api/fixes/apply, signed.
"""

from __future__ import annotations

from typing import Any

WEIGHT = {"P1": 8, "P2": 3, "P3": 1}
SETUP_WORDS = ("enable", "link", "runner", "connect", "follow", "scan", "types", "checks", "setup", "map", "not_run",
               "unknown", "unchecked", "unread", "never", "read_", "align", "probe")
GROUPS = {"setup": "Set up measurement", "fix": "Fix in the project"}


def _activity(project: Any) -> int:
    """The project's commits in 30 days across its code areas, else 0 (not read is not busy)."""
    from kernel.insights_facts import distinct_commits

    got = project.read("areas.json", None) or {}
    try:
        return int(distinct_commits(got.get("activity") or {}, "30"))
    except (TypeError, ValueError):
        return 0


def group_of(row: dict[str, Any]) -> str:
    """'setup' when the fix sets up measurement (its kind, cause or operation says so), else 'fix'."""
    if row.get("priority") == "P1":
        return "fix"
    words = f"{row.get('kind') or ''} {row.get('cause') or ''} {row.get('op') or ''}".lower()
    return "setup" if any(w in words for w in SETUP_WORDS) else "fix"


def may_confirm(row: dict[str, Any], area_personas: dict[str, tuple[str, ...]]) -> list[str]:
    """Whose write the fix is: its operation's own setters, else its area's personas, else [] (anyone)."""
    from kernel.ask_gate import who_may

    pid = (row.get("projects") or [None])[0]
    args = dict((row.get("args") or {}).get(pid or "", {}))
    try:
        who = who_may(str(row.get("op") or ""), args)
    except (KeyError, TypeError, ValueError):
        who = None
    return list(who or area_personas.get(str(row.get("area")), ()) or ())


def _area_personas() -> dict[str, tuple[str, ...]]:
    from kernel import scorecard

    return {p.area: tuple(p.personas) for p in scorecard.providers()}


def _impact_said(n: int) -> str:
    return "highest impact" if n >= 80 else "high impact" if n >= 50 else "some impact" if n >= 20 else "low impact"


def rows(factory: Any, project: Any = None) -> list[dict[str, Any]]:
    """Every suggested fix as a queue row (impact, group, who may confirm), highest impact first."""
    from kernel import fixes_hub

    found = fixes_hub.suggest(factory, project)
    busy = {p.pid: _activity(p) for p in factory.projects() if not p.pid.startswith("_")}
    top = max(busy.values(), default=0) or 1
    personas = _area_personas()
    raw = []
    for f in found:
        reach = max(1, len(f.get("projects") or []))
        churn = max((busy.get(pid, 0) for pid in f.get("projects") or []), default=0) / top
        raw.append(WEIGHT.get(f.get("priority") or "P3", 1) * reach * (1 + churn))
    biggest = max(raw, default=1.0) or 1.0
    out = []
    for f, r in zip(found, raw, strict=True):
        n = round(100 * r / biggest)
        out.append({k: f.get(k) for k in ("id", "title", "area", "priority", "priority_said", "projects", "op",
                                          "critical", "evidence", "kind", "cause", "args")}
                   | {"severity": f.get("priority_said"), "impact": n, "impact_said": _impact_said(n),
                      "group": group_of(f), "may_confirm": may_confirm(f, personas), "hub_rank": f.get("rank")})
    out.sort(key=lambda x: (-x["impact"], x.get("hub_rank") or 0, x["id"]))
    return out


def queue(factory: Any, project: Any = None, persona: str | None = None, limit: int | None = None) -> dict[str, Any]:
    """The persona's fix queue: its own rows first (ranked), then the others' with whose they are."""
    all_rows = rows(factory, project)
    for r in all_rows:
        r["yours"] = True if persona is None else (not r["may_confirm"] or persona in r["may_confirm"])
    mine = [r for r in all_rows if r["yours"]]
    others = [r for r in all_rows if not r["yours"]]
    ordered = mine + others
    for n, r in enumerate(ordered, 1):
        r["rank"] = n
    shown = ordered[:limit] if limit else ordered
    counts = {g: sum(1 for r in ordered if r["group"] == g) for g in GROUPS}
    return {"persona": persona, "project": project.pid if project is not None else None, "rows": shown,
            "total": len(ordered), "mine": len(mine), "others": len(others), "counts": counts, "groups": GROUPS,
            "measured_at": factory.clock.stamp(), "line": line(persona, len(mine), others)}


def line(persona: str | None, mine: int, others: list[dict[str, Any]]) -> str:
    """The queue in one line: 'Nothing to fix for IT; 2 are others' to confirm (developer)'."""
    from kernel.work_structures import plural

    if persona is None:
        return f"{plural(mine, 'fix')} across every persona." if mine else "Nothing to fix right now."
    who = persona.replace("_", " ")
    whose = sorted({p for r in others for p in r["may_confirm"]})
    names = ", ".join(w.replace("_", " ") for w in whose)
    tail = f"; {plural(len(others), 'fix')} wait on others to confirm ({names})" if others else ""
    return (f"{plural(mine, 'fix')} for {who}" if mine else f"Nothing to fix for {who}") + tail + "."


__all__ = ["GROUPS", "group_of", "line", "may_confirm", "queue", "rows"]
