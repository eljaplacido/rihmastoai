"""Freshness lanes with repository drift (FR-CTX2-AC-2, docs/guides/context-and-data.md).

The Context view's Freshness card was a flat list. ``lanes(project, days=30)`` gives one lane per source of the
project's knowledge (kernel/data_sources.py ``sources``, reused as it is), drawn with cockpit/static/timelanes.js:

- each lane's **marks** are the ledger records that read the source (kernel/record_trail.py ``of_kinds``), each with
  its ``seq`` so a click opens that record, plus a span from the last read to now, toned ``good`` (fresh),
  ``warning`` (behind or stale) or ``nm`` (dashed: older than the window, or never read);
- each lane's **chip** says it in words: "fresh", "behind 20 commits since read" (kernel/context_drift.py) or
  "stale: <what> settled after it" (the context map's freshness);
- a **Repository** lane on top has a tick per sync or merge with its seq, "+N commits", and the local folder's note
  (ahead, behind, on a branch of its own, or not reachable here).

Reading writes nothing; git runs only through kernel/context_drift.py (read-only, kept 10 minutes).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.data_sources import plural as _n

WINDOW_DAYS = 30
REPO_KINDS = ("upstream_synced", "merged", "adopted", "repo_created")


def _at(stamp: Any) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")) if stamp else None
    except ValueError:
        return None


def _iso(t: dt.datetime) -> str:
    return t.astimezone(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


RECORDS = ("the brief", "the spec", "the contract")


def _freshness(project: Any) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """What the context map calls stale, by the source it concerns (the folder map, conventions, alignment), and its
    own records' rows (the brief, the spec, the contract: written before something they rest on changed)."""
    from kernel import context_map

    idx = context_map._index(project.ledger().records())       # the map's freshness, without its graph
    fresh = context_map._freshness(project, idx, context_map._sources(project, idx))
    by_label = {"the folder's material map": "material", "the project's own conventions for its ai tools":
                "conventions", "alignment with the repository's own specs and tests": "structure"}
    stale = {by_label.get(f["what"], f["what"]): f.get("why") or "older than it should be"
             for f in fresh if f.get("stale") and f["what"] not in RECORDS}
    return stale, [f for f in fresh if f["what"] in RECORDS]


def _chip(row: dict[str, Any], drift: dict[str, Any], stale: dict[str, str], start: dt.datetime) -> tuple[str, str]:
    """The lane's words and tone: behind in commits first, then stale, then by age."""
    d = (drift.get("sources") or {}).get(row["id"]) or {}
    if not row.get("present"):
        return "never read", "nm"
    if d.get("commits_since"):
        return f"behind {_n(int(d['commits_since']), 'commit')} since read", "warning"
    if row["id"] in stale:
        return f"stale: {stale[row['id']]}", "warning"
    if row.get("behind"):
        return "behind: the code was synced after it was read", "warning"
    at = _at(row.get("at"))
    if at is None:
        return ("recorded" if row["id"] in ("ledger", "channel", "origin") else "never read"), "nm"
    if at < start:
        return f"read {row.get('age_said') or 'long ago'}: older than {WINDOW_DAYS} days", "nm"
    return ("fresh" if row.get("level") in ("high", "medium") else "old"), \
        ("good" if row.get("level") in ("high", "medium") else "warning")


def _marks(project: Any, src: Any, row: dict[str, Any], tone: str, now: dt.datetime) -> list[dict[str, Any]]:
    from kernel import record_trail

    out = []
    for s in record_trail.of_kinds(project, src.reads, limit=40) if src.reads else []:
        who = s.get("who")
        who = who if isinstance(who, dict) else {}
        out.append({"id": f"L-{s['seq']}", "seq": s["seq"], "at": s.get("at"), "kind": "dot", "tone": "info",
                    "label": f"{s.get('what')}" + (f" by {who.get('name')}" if who.get("name") else "")})
    last = row.get("at")
    if row.get("present") and last:
        out.append({"id": f"span:{row['id']}", "at": last, "end": _iso(now), "kind": "span", "tone": tone,
                    "hollow": tone == "nm", "label": f"since the last read: {row.get('age_said')}",
                    "seq": row.get("seq")})
    return out


def _repository(project: Any, drift: dict[str, Any]) -> dict[str, Any]:
    from kernel import record_trail

    ticks = []
    for s in record_trail.of_kinds(project, REPO_KINDS, limit=40):
        p = s.get("payload") or {}
        n = p.get("new_commits")
        word = f"+{_n(int(n), 'commit')}" if isinstance(n, int) and not isinstance(n, bool) else s.get("what")
        ticks.append({"id": f"L-{s['seq']}", "seq": s["seq"], "at": s.get("at"), "kind": "tick", "tone": "info",
                      "label": f"{word} ({str(s.get('kind') or '').replace('_', ' ')})"})
    folder = drift.get("folder") or {}
    tone = "warning" if folder.get("ahead") or folder.get("behind") else "good" if folder.get("ahead") == 0 else "nm"
    head = drift.get("head")
    return {"key": "repository", "label": "Repository", "sub": f"Rihmasto's copy at {head[:12]}" if head else
            "no copy of its code here", "icon": "merge", "marks": ticks, "chip": folder.get("said") or "",
            "tone": tone, "folder": folder, "source": "repository"}


def _fold(repo: dict[str, Any] | None, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The repository's own source row folds into its lane: one lane per key (timelanes keys rows by it)."""
    if not repo:
        return rows
    own = next((r for r in rows if r["key"] == "repository"), None)
    if own:
        seen = {m["id"] for m in repo["marks"]}
        repo["marks"] += [m for m in own["marks"] if m["id"] not in seen]
        repo["chip"] = "; ".join(x for x in (own["chip"], repo["chip"]) if x)
        repo["tone"] = "warning" if "warning" in (own["tone"], repo["tone"]) else own["tone"]
    return [repo] + [r for r in rows if r["key"] != "repository"]


def _line(title: str, rows: list[dict[str, Any]], repo: dict[str, Any] | None) -> str:
    behind = [r for r in rows if r["commits_since"]]
    if behind:
        said = "; ".join(f"{r['label'].lower()} {r['chip']}" for r in behind[:3])
        return f"{title}: the code moved on since {_n(len(behind), 'source')} was read ({said})."
    folder = f"; {repo['chip']}" if repo and repo["chip"] else ""
    return f"{title}: no source is behind its code{folder}."


def lanes(project: Any, days: int = WINDOW_DAYS) -> dict[str, Any]:
    """One lane per source over the last ``days``, the repository's lane on top, and one plain line."""
    from kernel import context_drift, data_sources

    now = project.factory.clock.now()
    start = now - dt.timedelta(days=days)
    drift = context_drift.drift(project)
    stale, records = _freshness(project)
    since = drift.get("sources") or {}
    rows = []
    for row in data_sources.sources(project):
        chip, tone = _chip(row, drift, stale, start)
        rows.append({"key": row["id"], "label": row["plain"], "sub": row["label"], "source": row["id"],
                     "chip": chip, "tone": tone, "commits_since": (since.get(row["id"]) or {}).get("commits_since"),
                     "seq": row.get("seq"), "reread": row.get("reread"),
                     "marks": _marks(project, data_sources.BY_ID[row["id"]], row, tone, now)})
    has_code = project.path("repo.git").exists() or project.path("adopted.json").exists()
    repo = _repository(project, drift) if has_code else None
    rows = _fold(repo, rows)
    title = project.meta.get("title") or project.pid
    return {"from": _iso(start), "to": _iso(now), "now": _iso(now), "rows": rows, "repository": repo,
            "head": drift.get("head"), "line": _line(title, rows[1:] if repo else rows, repo), "days": days,
            "records": records}


__all__ = ["WINDOW_DAYS", "lanes"]
