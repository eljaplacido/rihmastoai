"""The pipeline rail from real records (M-012 B, FR-ITR1): five stops from code to production, each read from what
Rihmasto keeps, never a fixed state.

- Code and Board: the working copy's uncommitted and unpushed work (kernel/wip.py) and the open cards;
- Health: the enabled checks and their latest verdicts (none enabled: not measured);
- Local preview: the project's stated run commands (the Console's settings) and the last Console run;
- Staging and Production: the road for that environment (ready or what is missing), the last release that landed there
  (releases/<n>.json) and, for production, the open incidents.

``rail(project)`` returns ``{"stops": [{key, label, state, said, href}], "at"}``. A state is ok, look, failing,
not_measured or idle (nothing set up there): not measured is never ok and never failing. Read only.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

STATES = ("ok", "look", "failing", "not_measured", "idle")
DONE_TASKS = {"merged", "done", "closed", "completed"}
BLOCKED_TASKS = {"escalated", "stopped", "failed", "blocked"}
PROBE_TAIL = 400
Stop = tuple[str, str]


def _stop(key: str, label: str, href: str, read: Callable[[], Stop]) -> dict[str, Any]:
    try:
        state, said = read()
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, LookupError) as exc:
        state, said = "not_measured", f"not measured: {str(exc)[:120] or type(exc).__name__}"
    return {"key": key, "label": label, "state": state, "said": said, "href": href}


def _task_status(state: dict[str, Any], tid: str) -> str:
    entry = state.get(tid)
    return str(entry.get("status") or "pending").lower() if isinstance(entry, dict) else "pending"


def _tasks(project: Any) -> tuple[int, int]:
    """Open and blocked tasks from the project's contract and tasks.json."""
    contract = project.read("contract.json", None) or {}
    raw = project.read("tasks.json", {})
    state = raw if isinstance(raw, dict) else {}
    listed = [str(t["id"]) for t in (contract.get("tasks") or []) if isinstance(t, dict) and t.get("id")]
    ids = list(dict.fromkeys(listed + [str(tid) for tid in state]))
    statuses = [_task_status(state, tid) for tid in ids]
    return sum(s not in DONE_TASKS for s in statuses), sum(s in BLOCKED_TASKS for s in statuses)


def _board_parts(open_cards: int, open_tasks: int, blocked_tasks: int) -> list[str]:
    out = [f"{open_cards} open card{'s' if open_cards != 1 else ''}"]
    if open_tasks:
        blocked = f" ({blocked_tasks} blocked)" if blocked_tasks else ""
        out.append(f"{open_tasks} open task{'s' if open_tasks != 1 else ''}{blocked}")
    return out


def _code(project: Any) -> Stop:
    from kernel import wip
    from kernel.canon import Canon

    w = wip.read(project)
    open_cards = len(Canon(project).cards(state="open"))
    open_tasks, blocked_tasks = _tasks(project)
    board = _board_parts(open_cards, open_tasks, blocked_tasks)
    if not w.get("measured"):
        state = "look" if (open_cards or open_tasks or blocked_tasks) else "not_measured"
        return state, f"work in progress not measured ({w.get('why') or 'no working copy'}); {'; '.join(board)}"
    total, ahead = int(w["work"]["total"]), int(w.get("ahead") or 0)
    parts = [f"{total} uncommitted file{'s' if total != 1 else ''}" if total else "all committed"]
    if ahead:
        parts.append(f"{ahead} commit{'s' if ahead != 1 else ''} not pushed")
    state = "look" if (w.get("nudge") or ahead or blocked_tasks) else "ok"
    return state, "; ".join(parts + board)


def _health(project: Any) -> Stop:
    from kernel.checks import store

    enabled = store.enabled(project)
    if not enabled:
        return "not_measured", "no check enabled: enable one on Health"
    verdicts = [str((store.results(project, key, limit=1) or [{}])[-1].get("verdict") or "not measured")
                for key in enabled]
    failed = verdicts.count("failed")
    unmeasured = sum(1 for v in verdicts if v not in ("passed", "failed"))
    if failed:
        return "failing", f"{failed} of {len(verdicts)} check(s) failing"
    if unmeasured == len(verdicts):
        return "not_measured", f"{len(verdicts)} check(s) enabled, none has a result yet"
    if unmeasured:
        return "look", f"{len(verdicts) - unmeasured} passing, {unmeasured} not measured"
    return "ok", f"all {len(verdicts)} check(s) passing"


def _preview(project: Any) -> Stop:
    from kernel import console

    commands = console.settings(project)["commands"]
    try:
        runs = project.ledger().of_kind("console_ran")
    except (OSError, ValueError):
        runs = []
    last = (runs[-1]["event"].get("payload") or {}) if runs else None
    if not commands and last is None:
        return "idle", "not set up: state the run command in Console"
    if last is None:
        return "not_measured", f"{len(commands)} command(s) stated, never run here"
    ok = last.get("state") == "done" and last.get("exit") in (0, None)
    said = f"last run `{str(last.get('command') or '')[:60]}`: {last.get('state')}"
    return ("ok" if ok else "failing" if last.get("state") in ("done", "failed") else "look"), said


RANK = {"idle": 0, "ok": 1, "not_measured": 2, "look": 3, "failing": 4}   # worst wins; not_measured is never ok


def _road(project: Any, env: str) -> Stop | None:
    from kernel import road_settings

    road = next((r for r in road_settings.project_view(project).get("environments") or []
                 if r.get("environment") == env), None)
    if road is None:
        return None
    ready = bool(road.get("ready"))
    said = "ready" if ready else f"{len(road.get('missing') or [])} missing"
    return ("ok" if ready else "look"), f"road {road.get('road') or 'not named'}: {said}"


def _release(project: Any, env: str) -> Stop | None:
    from kernel import deliver

    landed = [r for r in deliver.releases(project) if deliver.LANDING.get(str(r.get("maturity"))) == env]
    if not landed:
        return None
    last = landed[-1]
    if last.get("rollback"):
        state = "failing"
    else:
        state = {"failed": "failing", "waiting": "look", "running": "look", "done": "ok"}.get(
            str(last.get("state") or ""), "not_measured")
    step = f" at {last['failed_step']}" if last.get("failed_step") else ""
    what = "rolled back" if last.get("rollback") else str(last.get("state") or "unknown")
    return state, f"release {last.get('release')} {what}{step}"


def _probe_tail(project: Any, env: str) -> tuple[str, dict[str, Any]] | None:
    path = project.path("ops", "probes.jsonl")
    if not path.exists():
        return None
    best: tuple[str, dict[str, Any]] | None = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[-PROBE_TAIL:]:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if (isinstance(row, dict) and row.get("environment") == env and row.get("slot", "current") == "current"
                and row.get("verdict") != "not applicable"):
            best = (str(row.get("at") or ""), row)
    return best


def _tick_probe(project: Any, env: str) -> tuple[str, dict[str, Any]] | None:
    tick = project.read("ops/tick.json", None) or {}
    if not isinstance(tick, dict):
        return None
    best: tuple[str, dict[str, Any]] | None = None
    for row in tick.get("probes") or []:
        if (isinstance(row, dict) and row.get("environment") == env and row.get("slot", "current") == "current"
                and row.get("verdict") != "not applicable"):
            best = (str(row.get("at") or tick.get("at") or ""), row)
    return best


def _operate(project: Any, env: str) -> Stop | None:
    """Operate probe health for ``env`` from ops/tick.json and ops/probes.jsonl (the newer wins)."""
    found = [x for x in (_tick_probe(project, env), _probe_tail(project, env)) if x is not None]
    if not found:
        return None
    row = max(found, key=lambda x: x[0])[1]
    verdict = str(row.get("verdict") or "")
    if not verdict and "ok" in row:
        verdict = "passed" if row["ok"] else "failed"
    why = str((row.get("health") or {}).get("reason") or row.get("reason") or "")[:80]
    if verdict == "passed":
        return "ok", "operate probe passed"
    if verdict == "failed":
        return "failing", f"operate probe failed{f': {why}' if why else ''}"
    return "not_measured", f"operate probe not measured{f': {why}' if why else ''}"


def _incidents(project: Any, env: str) -> Stop | None:
    if env != "production":
        return None
    from kernel import incidents

    n = len(incidents.incidents(project.factory, pid=project.pid, state="open") or [])
    return ("look", f"{n} open incident{'s' if n != 1 else ''}") if n else None


def _environment(project: Any, env: str) -> Stop:
    parts = [p for p in (_road(project, env), _release(project, env), _operate(project, env),
                         _incidents(project, env)) if p]
    if not parts:
        return "idle", "not mapped: no road and no release here yet"
    return max((p[0] for p in parts), key=RANK.__getitem__), "; ".join(p[1] for p in parts)


def rail(project: Any) -> dict[str, Any]:
    """The five stops, each from its records."""
    pid = project.pid
    p = f"#/p/{pid}"
    return {"project": pid, "at": project.factory.clock.stamp(), "stops": [
        _stop("code", "Code & Board", f"{p}/board", lambda: _code(project)),
        _stop("health", "Health & checks", f"{p}/checks", lambda: _health(project)),
        _stop("preview", "Local preview", f"{p}/console", lambda: _preview(project)),
        _stop("staging", "Staging", f"{p}/releases", lambda: _environment(project, "staging")),
        _stop("production", "Production", f"{p}/releases", lambda: _environment(project, "production")),
    ]}


__all__ = ["STATES", "rail"]
