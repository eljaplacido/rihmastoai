"""CI run history (FR-AUM1): every CI workflow's own runs over weeks, not only the latest the CI check judged.

Health's CI check (kernel/checks/ci.py) reads the latest 30 runs on the default branch each time it runs and judges
the newest finished one; its results are kept for a few days. ``keep`` merges each read into the project's
``checks/ci_runs.json``: one row per run (by GitHub's run id, else its address, else its workflow, commit and time),
newest first, at most ``MAX_RUNS`` runs and ``MAX_DAYS`` days. A row keeps what a person reads of a run (its
workflow, status and conclusion, commit, time, event, branch and its page on GitHub), never a token, a log or any
other address.

- ``history(project, w)``: one workflow's own runs (matched as the Automations map matches them,
  kernel/ci_workflow_runs.py), each with its verdict, and a summary: runs, passed, failed, the failing streak, the
  pass rate and a sentence;
- ``lanes(project, since, now)``: one timeline lane per workflow (the map item's id, ``{pid}:ci:{file}``), each run
  a mark whose run id is ``ci:{pid}:{github run id}`` (it opens the run's page on GitHub), the tail its cadence
  ("push and PR: 9 runs, 2 failed"). When the CI check is off, or has not measured, the lane waits and says why:
  never 0 runs, never failed.

Reading writes nothing; ``keep`` is called by the CI check after it read the runs.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from typing import Any

SCHEMA = "rihmasto.ci_runs/1"
MAX_RUNS = 300
MAX_DAYS = 60
FIELDS = ("id", "name", "workflow", "path", "status", "conclusion", "commit", "at", "event", "branch")
TONE = {"passed": "good", "failed": "critical", "not measured": "nm", "running": "neutral"}
OUTCOME = {"passed": "ok", "failed": "failed", "not measured": "not_measured", "running": "running"}
OFF = "the CI check is off on this project, so no run is read: turn on Health's CI check"


def _path(project: Any) -> Any:
    return project.path("checks", "ci_runs.json")


def _key(r: dict[str, Any]) -> str:
    if r.get("id"):
        return f"id:{r['id']}"
    if r.get("url"):
        return f"url:{r['url']}"
    return f"run:{r.get('workflow') or r.get('name')}|{r.get('commit')}|{r.get('at')}"


def _clean(r: dict[str, Any]) -> dict[str, Any]:
    """What a row keeps of a run: never a token, a log or an address beyond the run's own page."""
    out = {k: (r[k] if isinstance(r[k], int) and not isinstance(r[k], bool) else str(r[k])[:200])
           for k in FIELDS if r.get(k) not in (None, "")}
    url = str(r.get("url") or "")
    if re.match(r"https://[^\s?#]+\Z", url):
        out["url"] = url[:300]
    return out


def _when(stamp: Any) -> dt.datetime | None:
    from kernel.checks.store import _parse

    got = _parse(stamp) if stamp else None
    return got if got is None or got.tzinfo else got.replace(tzinfo=dt.UTC)


def load(project: Any) -> list[dict[str, Any]]:
    """The runs kept for the project, newest first."""
    kept = project.read("checks/ci_runs.json", {}) or {}
    rows = kept.get("runs") if isinstance(kept, dict) else None
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def keep(project: Any, runs: Any) -> int:
    """Merge the runs the CI check read into the project's history; how many runs it keeps now."""
    if not isinstance(runs, list) or not runs:
        return len(load(project))
    from kernel.store import updating_json

    cutoff = project.factory.clock.now() - dt.timedelta(days=MAX_DAYS)
    with updating_json(_path(project), {}) as kept:
        have = {_key(r): r for r in kept.get("runs") or [] if isinstance(r, dict)}
        for r in runs:
            if isinstance(r, dict):
                row = _clean(r)
                have[_key(row)] = {**have.get(_key(row), {}), **row}
        rows = [r for r in have.values() if (_when(r.get("at")) or cutoff) >= cutoff]
        rows.sort(key=lambda r: str(r.get("at") or ""), reverse=True)
        kept.update(schema=SCHEMA, runs=rows[:MAX_RUNS])
    return min(len(rows), MAX_RUNS)


def verdict(r: dict[str, Any]) -> str:
    """A run's verdict: passed, failed or not measured once it finished; running before."""
    from kernel.ci_workflow_runs import _verdict

    if str(r.get("status") or "").lower() not in ("completed", ""):
        return "running"
    return _verdict(str(r.get("conclusion") or "").lower())


def _summary(name: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    done = [r for r in rows if r["verdict"] in ("passed", "failed")]
    passed = sum(1 for r in done if r["verdict"] == "passed")
    failed = len(done) - passed
    streak = 0
    for r in done:
        if r["verdict"] != "failed":
            break
        streak += 1
    rate = round(100 * passed / len(done)) if done else None
    last_bad = next((r for r in done if r["verdict"] == "failed"), None)
    said = (f"{name}: {len(rows)} run(s) kept, {passed} passed, {failed} failed"
            + (f" (pass rate {rate}%)" if rate is not None else "")
            + (f"; failing {streak} run(s) in a row" if streak else "")
            + (f"; the last failure was on {last_bad.get('commit') or 'an unnamed commit'}"
               f" ({str(last_bad.get('at') or '')[:10]})" if last_bad else "") + ".")
    return {"runs": len(rows), "passed": passed, "failed": failed, "streak": streak, "pass_rate": rate,
            "last_failed": last_bad, "said": said}


def history(project: Any, w: dict[str, Any], limit: int = 20) -> dict[str, Any]:
    """One workflow's own runs, newest first, and their summary."""
    from kernel.ci_workflow_runs import _mine

    rows = [{"verdict": verdict(r), "commit": r.get("commit"), "at": r.get("at"), "url": r.get("url"),
             "event": r.get("event"), "branch": r.get("branch"), "id": r.get("id"), "conclusion": r.get("conclusion")}
            for r in load(project) if _mine(r, w)]
    name = str(w.get("name") or w.get("file") or "the workflow")
    return {"workflow": name, "runs": rows[:limit], "summary": _summary(name, rows)}


def _run_id(pid: str, r: dict[str, Any]) -> str:
    gid = str(r.get("id") or hashlib.sha256(_key(r).encode("utf-8")).hexdigest()[:10])
    return f"ci:{pid}:{gid}"


def _mark(pid: str, r: dict[str, Any], label: str) -> dict[str, Any]:
    v = verdict(r)
    out = OUTCOME[v]
    run = _run_id(pid, r)
    return {"id": run, "run": run, "at": r.get("at"), "end": None, "tone": TONE[v], "outcome": out,
            "label": f"{r.get('workflow') or r.get('name') or label}: {r.get('conclusion') or r.get('status')} "
                     f"({r.get('commit') or '-'})", "said": v, "failed": v == "failed", "project": pid,
            "machine": None, "seq": None, "item": label, "url": r.get("url")}


def _waiting(project: Any, on: bool) -> str | None:
    """Why a lane has no run: the CI check is off, or it has not measured (its own words)."""
    if not on:
        return OFF
    from kernel.checks import store as cstore

    last = next(iter(sorted((r for k in cstore.enabled(project) if k.split(":")[0] == "ci"
                             for r in cstore.results(project, k, 1)), key=lambda r: str(r.get("at")),
                            reverse=True)), None)
    if last is None:
        return "the CI check has not run yet: its first run reads the workflow's runs"
    return f"not measured: {str(last.get('summary') or 'no run read')[:160]}"


def workflows(project: Any) -> list[dict[str, Any]]:
    """The CI workflows of the project's main repository, as the Automations map names them."""
    from kernel import automation_map as amap

    try:
        return [i for i in amap.project_items(project)["ci"] if i["id"] == f"{project.pid}:ci:{i['file']}"]
    except (OSError, ValueError, KeyError):
        return []


def _shown(runs: list[dict[str, Any]], since: dt.datetime, now: dt.datetime) -> list[dict[str, Any]]:
    return [r for r in runs if since <= (_when(r.get("at")) or since) <= now]


def lanes(project: Any, since: dt.datetime, now: dt.datetime) -> list[dict[str, Any]]:
    """One lane per CI workflow of the project's main repository, its runs in the window as marks."""
    from kernel.automation_runs import cadence
    from kernel.checks import store as cstore

    on = any(k.split(":")[0] == "ci" for k in cstore.enabled(project))
    items, runs = workflows(project), load(project)
    if not items and not runs:
        return []
    out, left = _mapped(project, items, _shown(runs, since, now), on)
    out += _others(project, left, on)
    for lane in out:
        lane["tail"] = cadence(lane.pop("_word"), lane["marks"], [])
    return out


def _mapped(project: Any, items: list[dict[str, Any]], shown: list[dict[str, Any]],
            on: bool) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """A lane per workflow the map lists, and the runs none of them took."""
    from kernel.ci_workflow_runs import _mine

    out, left = [], list(shown)
    for it in items:
        mine = [r for r in shown if _mine(r, {"name": it["name"], "file": it["file"]})]
        left = [r for r in left if r not in mine]
        word = (it.get("trigger") or {}).get("words") or "its trigger"
        out.append(_lane(project, it["id"], it["name"], word, mine, on))
    return out, left


def _named(r: dict[str, Any]) -> str:
    return str(r.get("workflow") or r.get("name") or "CI")


def _others(project: Any, left: list[dict[str, Any]], on: bool) -> list[dict[str, Any]]:
    """A lane per workflow the map does not list (its file gone, or another repository's), by the run's own name."""
    out = []
    for name in dict.fromkeys(_named(r) for r in left):
        key = f"{project.pid}:ci:{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'ci'}"
        out.append(_lane(project, key, name, "on GitHub", [r for r in left if _named(r) == name], on))
    return out


def _lane(project: Any, key: str, name: str, word: str, runs: list[dict[str, Any]], on: bool) -> dict[str, Any]:
    marks = [_mark(project.pid, r, name) for r in sorted(runs, key=lambda r: str(r.get("at") or ""))]
    return {"key": key, "label": f"CI: {name}", "kind": "ci", "item": key, "project": project.pid,
            "icon": "pipeline", "marks": marks, "slots": [], "next_at": None,
            "waiting": None if marks else (_waiting(project, on) if not on or not load(project) else
                                           "no run of this workflow in this window"),
            "_word": word, "href": f"#/p/{project.pid}/automations?item={key}"}


__all__ = ["MAX_DAYS", "MAX_RUNS", "OFF", "history", "keep", "lanes", "load", "verdict"]
