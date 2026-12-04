"""What changed on the Board since yesterday, or this week (FR-STA1-AC-17).

Every scan kept (kernel/project_scan.py) leaves a small digest in Rihmasto's own records of the project
(``scans/history.jsonl``): its id, time, counts per column and each card's column, code and title. The digests are
capped (``MAX_DIGESTS`` entries, ``MAX_DAYS`` days). ``prune`` keeps the newest ``KEEP`` scans as before, and always
the newest scan older than a day, so a day-old baseline survives many rescans in one day.

``since(project, hours)`` compares the latest scan with a baseline: the newest digest at least ``hours`` older, else
the oldest one kept (said so). It gives the new cards, the moved ones (from and to), the closed ones (gone, or now
done), the change in each column's count, and the baseline. One scan alone is not measured ("the next scan gives a
comparison"), never zeros; a latest scan older than a day says to scan now. Reading writes nothing.
"""

from __future__ import annotations

import contextlib
import json
from typing import Any

from kernel.plan_age import _at

FILE = "scans/history.jsonl"
MAX_DIGESTS = 60
MAX_DAYS = 30
DAY = 86400
TITLE = 80


def digest(doc: dict[str, Any]) -> dict[str, Any]:
    """A scan in a few bytes: its id, time, counts, and each card's column, code and title."""
    return {"id": doc.get("id"), "at": doc.get("at"), "counts": doc.get("counts") or {},
            "cards": {c["id"]: [c.get("column"), c.get("code") or "", str(c.get("title") or "")[:TITLE]]
                      for c in doc.get("cards") or [] if c.get("id") and not c.get("old")}}


def read(project: Any) -> list[dict[str, Any]]:
    """The digests kept, oldest first; with none kept yet, those of the scans still on file."""
    try:
        text = project.path(FILE).read_text(encoding="utf-8")
    except OSError:
        text = ""
    rows = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("id"):
            rows.append(row)
    return rows or _from_scans(project)


def _from_scans(project: Any) -> list[dict[str, Any]]:
    from kernel import project_scan
    from kernel.store import read_json

    out = []
    for n in project_scan._numbers(project):
        doc = read_json(project.path(project_scan.DIR, f"SCAN-{n:04d}.json"), None)
        if isinstance(doc, dict):
            out.append(digest(doc))
    return out


def _append(project: Any, doc: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [r for r in read(project) if r.get("id") != doc.get("id")] + [digest(doc)]
    newest = _at(doc.get("at"))
    if newest is not None:
        rows = [r for r in rows if (t := _at(r.get("at"))) is None or (newest - t).total_seconds() <= MAX_DAYS * DAY]
    rows = rows[-MAX_DIGESTS:]
    path = project.path(FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(path)
    return rows


def prune(project: Any, nums: list[int], keep: int, doc: dict[str, Any]) -> None:
    """After ``doc`` was kept: its digest appended, the newest ``keep`` scans kept, and the newest scan older than a
    day kept too (``nums``: the scans' numbers before ``doc``)."""
    rows = _append(project, doc)
    when = {r["id"]: _at(r.get("at")) for r in rows}
    now = _at(doc.get("at"))
    day_old = [n for n in nums if now is not None and (t := when.get(f"SCAN-{n:04d}")) is not None
               and (now - t).total_seconds() >= DAY]
    hold = {max(day_old)} if day_old else set()
    for old in nums[: max(0, len(nums) + 1 - keep)]:
        if old in hold:
            continue
        with contextlib.suppress(OSError):
            project.path("scans", f"SCAN-{old:04d}.json").unlink()


def _baseline(rows: list[dict[str, Any]], latest: dict[str, Any], hours: int) -> tuple[dict[str, Any], bool]:
    """The newest digest at least ``hours`` older than the latest, else the oldest (False: not that old)."""
    top = _at(latest.get("at"))
    older = [r for r in rows[:-1] if top is not None and (t := _at(r.get("at"))) is not None
             and (top - t).total_seconds() >= hours * 3600]
    return (older[-1], True) if older else (rows[0], False)


def _card(cid: str, row: list[Any], **more: Any) -> dict[str, Any]:
    return {"id": cid, "column": row[0], "code": row[1], "title": row[2], **more}


def _diff_cards(latest: dict[str, Any], then: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]],
                                                                       list[dict[str, Any]], dict[str, int]]:
    now_cards, was = latest["cards"], then["cards"]
    new = [_card(k, v) for k, v in now_cards.items() if k not in was and v[0] != "done"]
    moved = [_card(k, v, **{"from": was[k][0]}) for k, v in now_cards.items() if k in was and was[k][0] != v[0]
             and v[0] != "done"]
    closed = [_card(k, v, gone=k not in now_cards) for k, v in was.items() if v[0] != "done"
              and (k not in now_cards or now_cards[k][0] == "done")]
    cur_c, old_c = latest.get("counts") or {}, then.get("counts") or {}
    delta = {c: int(cur_c.get(c, 0)) - int(old_c.get(c, 0)) for c in sorted(set(cur_c) | set(old_c))}
    return new, moved, closed, delta


def since(project: Any, hours: int = 24) -> dict[str, Any]:
    """New, moved and closed cards and the column deltas since a baseline ``hours`` back (or the oldest kept)."""
    from kernel import project_scan

    hours = 168 if int(hours or 24) >= 168 else 24
    rows = read(project)
    latest_doc = project_scan.latest(project)
    if latest_doc is not None and (not rows or rows[-1].get("id") != latest_doc.get("id")):
        rows = [r for r in rows if r.get("id") != latest_doc.get("id")] + [digest(latest_doc)]
    base = {"project": project.pid, "hours": hours, "window": "this week" if hours >= 168 else "since yesterday"}
    if latest_doc is None:
        return base | {"measured": False, "why": "never scanned: Scan this project reads its work and puts it on "
                                                 "the Board", "next": "scan"}
    if len(rows) < 2:
        return base | {"measured": False, "why": "one scan kept: the next scan gives a comparison", "next": "scan",
                       "latest": {"id": rows[-1]["id"], "at": rows[-1]["at"]}}
    latest = rows[-1]
    then, old_enough = _baseline(rows, latest, hours)
    new, moved, closed, delta = _diff_cards(latest, then)
    age = project.factory.clock.now() - (_at(latest.get("at")) or project.factory.clock.now())
    said = None if old_enough else f"compared with the oldest scan kept, {str(then['at'])[:16].replace('T', ' ')} UTC"
    return base | {"measured": True, "new": new[:200], "moved": moved[:200], "closed": closed[:200],
                   "counts": {"new": len(new), "moved": len(moved), "closed": len(closed)}, "delta": delta,
                   "baseline": {"id": then["id"], "at": then["at"], "old_enough": old_enough, "said": said},
                   "latest": {"id": latest["id"], "at": latest["at"]},
                   "stale": age.total_seconds() > DAY, "next": "scan" if age.total_seconds() > DAY else "open"}


def badges(report: dict[str, Any]) -> dict[str, str]:
    """``{card id: "new" | "moved from <column>"}`` for the Board's cards."""
    if not report.get("measured"):
        return {}
    out = {c["id"]: "new" for c in report.get("new") or []}
    out.update({c["id"]: f"moved from {c['from']}" for c in report.get("moved") or []})
    return out


__all__ = ["FILE", "badges", "digest", "prune", "read", "since"]
