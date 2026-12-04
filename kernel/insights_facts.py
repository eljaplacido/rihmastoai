"""The facts Insights' lenses answer from, each read from the record another area keeps (FR-INS2).

Insights computes no verdict of its own: each fact here is another area's reading, put in the shape a lens
question needs, with the link to where it shows.

- ``security``: a project's security as Health judges it (kernel/checks/secret_hits.py, the one reader Health and
  the Assessment share): the secret-scan hits Health kept, each real, needing a look or judged not secret; when
  Health has not kept a scan, the latest assessment's secret findings judged by the same rule
  (``judge_one``) with people's marks applied; and the assessment's other security findings (SQL built by string
  formatting, a container that runs as root ...) with their severity and file;
- ``health_rows``: every enabled check's cause and state (kernel/health_causes.py), real failures first;
- ``churn``: the code areas that changed most in the last 30 days (kernel/areas.py ``areas.json``), each with the
  assessment's failed findings inside it;
- ``usage``: tokens, cost (the priced part as a lower bound, with how many runs have no price), the share run
  locally, and tokens by project and by model (kernel/insights/usage.py through ``kernel.insights.read``).

Reading only.
"""

from __future__ import annotations

import re
from typing import Any

SEVERITY = ("critical", "high", "medium", "low", "info")
UNPRICED = re.compile(r"(\d+) runs? had no price \(the priced part is ([\d.]+) (\w+)\)")


def latest_assessment(project: Any) -> dict[str, Any] | None:
    """The project's latest assessment record, or None."""
    index = project.read("assessments/index.json", None)
    if not isinstance(index, list) or not index:
        return None
    record = project.read(f"assessments/{index[-1].get('id')}.json", None)
    return record if isinstance(record, dict) else None


def _rule_of(key: str) -> str:
    return str(key).split(".", 1)[-1].split(":", 1)[0]


def _assessed_hits(project: Any, record: dict[str, Any]) -> list[dict[str, Any]]:
    """The assessment's secret findings as hits, judged by Health's rule on their masked line, marks applied."""
    from kernel.checks import secret_hits as sh

    hits = []
    for c in record.get("checks") or []:
        if c.get("perspective") != "security" or c.get("verdict") != "failed" or "SECRET" not in str(c.get("key")):
            continue
        ev = next((e for e in c.get("evidence") or [] if isinstance(e, dict) and e.get("file")), {})
        rel = str(ev.get("file") or "")
        hit = {"file": rel, "line": int(ev.get("line") or 0), "rule": _rule_of(c.get("key", "")),
               "title": c.get("title"), "evidence": str(ev.get("text") or "")[:160]}
        hits.append(hit | sh.judge_one(project.pid, rel, hit["rule"], str(ev.get("text") or "")))
    return sh.with_marks(project, hits)


def _other_findings(record: dict[str, Any] | None) -> list[dict[str, Any]]:
    out = []
    for c in (record or {}).get("checks") or []:
        if c.get("perspective") == "security" and c.get("verdict") == "failed" and "SECRET" not in str(c.get("key")):
            ev = next((e for e in c.get("evidence") or [] if isinstance(e, dict)), {})
            out.append({"title": c.get("title"), "severity": c.get("severity") or "info", "file": ev.get("file"),
                        "line": ev.get("line"), "suggestion": c.get("suggestion"), "id": c.get("id")})
    return sorted(out, key=lambda f: SEVERITY.index(f["severity"]) if f["severity"] in SEVERITY else 9)


def security(project: Any) -> dict[str, Any]:
    """A project's security now: secret hits by realness (Health's reader), and the other security findings."""
    from kernel.checks import secret_hits as sh

    kept = sh.read(project)
    record = latest_assessment(project)
    if kept.get("at"):
        hits, source = kept["hits"], f"Health's secret scan of {str(kept['at'])[:10]}"
    elif record is not None:
        hits, source = _assessed_hits(project, record), f"assessment {record.get('id')} judged by Health's rule"
    else:
        hits, source = [], None
    t = sh.tally(hits)
    other = _other_findings(record)
    look = [f for f in sh.files(hits) if f["realness"] in ("real", "look")]
    return {"project": project.pid, "measured": source is not None, "source": source, "tally": t,
            "said": sh.said(t), "to_look": look[:8], "other": other[:8], "other_count": len(other),
            "href": f"#/p/{project.pid}/checks?explain=secrets" if kept.get("at") else f"#/p/{project.pid}/assessment"}


def health_rows(project: Any) -> list[dict[str, Any]]:
    """Every enabled check with its cause and state, as Health says it: real failures first."""
    from kernel import health_causes as hc

    order = ("failing", "look", "not_measured", "gap", "ok")
    rows = []
    for r in hc.project_rows(project):
        cause = r.get("cause") or {}
        rows.append({"check": r["check"], "kind": r["kind"], "state": r["state"], "cause": cause.get("title"),
                     "realness": cause.get("realness"), "fix_said": cause.get("fix"),
                     "said": str((r.get("last") or {}).get("summary") or cause.get("means") or "")[:240],
                     "href": f"#/p/{project.pid}/checks?explain={r['check']}"})
    return sorted(rows, key=lambda r: order.index(r["state"]) if r["state"] in order else 9)


def _failed_files(record: dict[str, Any] | None) -> list[tuple[str, dict[str, Any]]]:
    """The assessment's failed checks with the file their first evidence names."""
    out = []
    for c in (record or {}).get("checks") or []:
        ev = (c.get("evidence") or [None])[0]
        if c.get("verdict") == "failed" and isinstance(ev, dict) and ev.get("file"):
            out.append((str(ev["file"]), c))
    return out


def _inside(area: str, rel: str) -> bool:
    return ("/" not in rel) if area == "(top level)" else rel.startswith(area + "/")


def churn(project: Any, days: str = "30") -> dict[str, Any]:
    """The code areas that changed most in the window, with the assessment's failed findings inside each."""
    got = project.read("areas.json", None) or {}
    whole = got.get("activity") or {}
    act = whole.get("windows") or {}
    failed = _failed_files(latest_assessment(project))
    out = []
    for a in [a for a in act.get(days) or [] if a.get("commits")][:10]:
        area = str(a.get("area"))
        mine = [c for rel, c in failed if _inside(area, rel)]
        out.append({"area": area, "commits": int(a.get("commits") or 0), "files": int(a.get("files") or 0),
                    "findings": len(mine), "top": mine[0].get("title") if mine else None})
    return {"measured": bool(got.get("measured")), "revision": got.get("revision"), "rows": out,
            "commits": distinct_commits(whole, days), "href": f"#/p/{project.pid}/overview"}


def distinct_commits(activity: dict[str, Any], days: str = "30") -> int:
    """The commits in the window, each once however many areas it touched (an area's count is per area, so a sum
    of areas counts a commit once per area it touched). An older reading has no such count: its authors' commits,
    each commit once by its author, say it."""
    kept = (activity.get("window_commits") or {}).get(days)
    if kept is not None:
        return int(kept)
    return sum(int(a.get("commits") or 0) for a in (activity.get("authors") or {}).get(days) or [])


def _cost(cost: dict[str, Any]) -> tuple[int, str | None]:
    """How many runs have no price, and the priced part as a floor ('3.06 USD'), when the cost is not known."""
    if cost.get("measured"):
        return 0, cost.get("display")
    found = UNPRICED.search(f"{cost.get('why') or ''} {cost.get('line') or ''}")
    if not found:
        return 0, None
    return int(found.group(1)), f"{float(found.group(2)):.2f} {found.group(3)}"


def _rows(charts: dict[str, Any], key: str, limit: int) -> list[dict[str, Any]]:
    return [r for r in (charts.get(key) or {}).get("rows") or [] if r.get("value")][:limit]


def usage(factory: Any, pid: str | None) -> dict[str, Any]:
    """Tokens, cost (priced part, unpriced runs), local share, and tokens by project and model, in 30 days."""
    from kernel import insights

    m = insights.read(factory, "usage", pid=pid, window="30d")
    tiles = {t["key"]: t for t in m.get("tiles") or []}
    charts = {c["key"]: c for c in m.get("charts") or []}
    cost = tiles.get("cost") or {}
    unpriced, priced = _cost(cost)
    if unpriced:     # the runs with no price as Models setup counts them: one price table, one count (FR-SWO1)
        from kernel.model_status import unpriced as no_price

        unpriced = no_price(factory, "30d", pid)["runs"] or unpriced
    runs = tiles.get("runs") or {}
    return {"tokens": tiles.get("tokens"), "runs": runs, "local": tiles.get("local_share"), "cost": cost,
            "cost_known": bool(cost.get("measured")), "unpriced": unpriced, "priced": priced,
            "by_project": _rows(charts, "by_project", 8), "by_model": _rows(charts, "by_model", 6),
            "measured": bool(runs.get("measured") and runs.get("value")),
            "impact": _impact(_rows(charts, "by_project", 8), _rows(charts, "by_model", 6))}   # FR-VIZ2


def _impact(by_project: list[dict[str, Any]], by_model: list[dict[str, Any]]) -> dict[str, Any]:
    """What the usage charts mean: which project and which model take the most tokens, and their share."""
    from kernel.chart_impact import bars

    def rows(got: list[dict[str, Any]]) -> list[tuple[str, Any]]:
        return [(str(r.get("label") or r.get("key") or "?"), r.get("value")) for r in got]

    return {"by_project": bars(rows(by_project), unit="tokens"), "by_model": bars(rows(by_model), unit="tokens")}


__all__ = ["churn", "health_rows", "latest_assessment", "security", "usage"]
