"""What the cockpit, Decide what matters and Ask Rihma read of insights from elsewhere (FR-INS3), from the records.

- ``project_view``: a project's (or, for ``_factory``, Rihmasto's own: feeds for all projects and unrouted items)
  feeds with how each was last read (``read``, ``not_read_yet``, ``not_read_now`` with why, the fix and the ask), the
  counts by state, the items (unvetted first, likely duplicates flagged, an accepted item's card state read live),
  Rihma's proposals by rule, the scope, and what cannot be said yet;
- ``across``: per project, how many wait to be vetted, the oldest wait, the feeds and those not read now; the
  acceptance rate is not measured until something is vetted;
- ``decide_items``: one non-blocking row per feed with unvetted items for Decide what matters;
- ``snapshot``: counts only, for Ask Rihma's snapshot: never a title or a text;
- ``scope_of``: whether a project's feeds are its own, routed to it from a feed of all projects, or none.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.insight_import import PLATFORM, holder, inbox, transport
from kernel.insight_import import feeds as kfeeds

SHOWN = 200          # items in one view


def _hours(factory: Any, stamp: Any) -> float | None:
    try:
        at = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    now = factory.clock.now()
    return round(max(0.0, (now - at).total_seconds() / 3600), 1)


def read_state(feed: dict[str, Any]) -> dict[str, Any]:
    """How a feed was last read: read (with its counts), not read yet, or not read now (why, the fix, the ask)."""
    last = feed.get("last") or {}
    if feed.get("kind") in ("push", "agent", "paste"):
        return {"state": "arrives", "said": "insights arrive here: nothing to read"}
    if not last:
        return {"state": "not_read_yet", "said": "Not read yet"}
    if last.get("verdict") != "ok":
        before = f" (last read {str(last['read_at'])[:16]})" if last.get("read_at") else " (never read yet)"
        return {"state": "not_read_now", "at": last.get("at"), "verdict": last.get("verdict"),
                "said": f"Not read now: {transport.words(str(last.get('verdict')))}{before}", "why": last.get("why"),
                "fix": last.get("fix") or [], "ask": last.get("draft"), "read_at": last.get("read_at"),
                "counts": {k: last.get(k) for k in ("new", "updated", "unchanged", "duplicates")}
                if last.get("read_at") else None}
    return {"state": "read", "at": last.get("read_at"), "said": f"read {str(last.get('read_at'))[:16]}, "
            f"{last.get('new', 0)} new", "counts": {k: last.get(k) for k in ("new", "updated", "duplicates",
                                                                             "dismissed_again", "refused", "skipped",
                                                                             "dropped")},
            "refused_rows": last.get("refused_rows") or []}


def _feed_row(factory: Any, feed: dict[str, Any], pid: str) -> dict[str, Any]:
    from kernel.insight_import import push

    where = feed.get("where") or {}
    row = {k: feed.get(k) for k in ("id", "label", "kind", "state", "schedule", "automation", "at", "by")}
    row.update(read=read_state(feed), machine=where.get("machine"),
               scope="platform" if pid == PLATFORM else "project")
    if feed.get("kind") == "https" and where.get("token_env"):     # which variable is sent where, said plainly
        row["sends"] = f"sends {where['token_env']} as a bearer token to {where.get('token_host') or '?'} only"
    if feed.get("kind") == "push":
        row["tokens"] = [{k: t.get(k) for k in ("id", "state", "expires", "made_at", "last_used_at", "counts")}
                         for t in push.tokens(factory, pid, feed["id"])]
    return row


def _card(project: Any, item: dict[str, Any]) -> dict[str, Any] | None:
    from kernel.canon import Canon

    cid = (item.get("accepted") or {}).get("card")
    if not cid or project.pid.startswith("_"):
        return None
    try:
        card = Canon(project).get_card(cid)
    except (KeyError, OSError, ValueError):
        return {"id": cid, "state": "not found"}
    said = {"open": "waiting on a decision", "decided": "decided", "applied": "applied"}.get(str(card.get("state")), "")
    return {"id": cid, "state": card.get("state"), "said": said or str(card.get("state")),
            "class": ((card.get("payload") or {}).get("triage") or {}).get("class")}


def _item_row(project: Any, item: dict[str, Any]) -> dict[str, Any]:
    out = {k: item.get(k) for k in ("id", "feed", "feed_scope", "title", "kind", "area", "severity", "confidence",
                                    "tags", "source", "also_from", "state", "likely_duplicate_of", "revisions", "at",
                                    "updated_at", "accepted", "dismissed", "changed_since_accepted", "unrouted")}
    out["text"] = str(item.get("text") or "")
    out["card"] = _card(project, item)
    return out


def _order(item: dict[str, Any]) -> tuple[int, str]:
    rank = {"unvetted": 0, "accepted": 1, "dismissed": 2}.get(str(item.get("state")), 3)
    return rank, "".join(chr(0x10FFFF - ord(c)) for c in str(item.get("at") or ""))


def counts_of(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {s: sum(1 for i in rows if i.get("state") == s) for s in inbox.STATES}
    out["likely_duplicates"] = sum(1 for i in rows if i.get("state") == "unvetted" and i.get("likely_duplicate_of"))
    vetted = out["accepted"] + out["dismissed"]
    out["acceptance_rate"] = round(out["accepted"] / vetted, 2) if vetted else None
    return out


def _s(n: int) -> str:
    return "" if n == 1 else "s"


def _where(pid: str) -> dict[str, str]:
    return {} if pid == PLATFORM else {"project": pid}


def _unvetted(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [i for i in rows if i.get("state") == "unvetted"]


def _oldest(factory: Any, rows: list[dict[str, Any]]) -> float | None:
    return max((_hours(factory, i.get("at")) or 0 for i in _unvetted(rows)), default=None)


def _stale(factory: Any, f: dict[str, Any]) -> bool:
    """An active feed that reads a source and was not read now, or not for a day."""
    if f.get("state") != "active" or f.get("kind") not in kfeeds.READ_KINDS:
        return False
    read = f["read"]
    return read["state"] == "not_read_now" or (read["state"] == "read" and (_hours(factory, read.get("at")) or 0) > 24)


def proposals(pid: str, rows: list[dict[str, Any]], feeds: list[dict[str, Any]], factory: Any) -> list[dict]:
    """Rihma's next steps by rule: dismiss the likely duplicates, vet the oldest batch, read a feed not read now."""
    out: list[dict[str, Any]] = []
    waiting = sorted(_unvetted(rows), key=lambda i: str(i.get("at")))
    dups = [i["id"] for i in waiting if i.get("likely_duplicate_of")]
    if dups:
        out.append({"op": "dismiss_insights", "args": {"ids": dups[:50], "reason": "duplicate", **_where(pid)},
                    "said": f"Dismiss the {len(dups)} likely duplicate{_s(len(dups))}"})
    if waiting:
        out.append({"op": None, "said": f"Vet the oldest {min(len(waiting), 10)}: accept what matters, dismiss the "
                                        "rest with a reason", "ids": [i["id"] for i in waiting[:10]]})
    out += [{"op": "read_insight_feed", "args": {"feed": f["id"], **_where(pid)}, "said": f"Read {f['label']} now"}
            for f in feeds if _stale(factory, f)]
    return out


def scope_of(factory: Any, project: Any) -> str:
    """``project`` (its own active feed), ``home`` (a feed for all projects routes to it), else ``none``."""
    own = holder(factory, project.pid, create=False) if project is not None else None
    if project is not None and any(f.get("state") == "active" and f["kind"] in kfeeds.ADDED
                                   for f in kfeeds.feeds(own)):
        return "project"
    home = holder(factory, PLATFORM, create=False)
    platform = [f for f in kfeeds.feeds(home) if f.get("state") == "active" and f["kind"] in kfeeds.ADDED]
    if project is None:
        return "home" if platform else "per_project"
    routed = any(i.get("feed_scope") == "platform" for i in inbox.items(own))
    return "home" if platform or routed else "none"


def feed_labels(factory: Any, project: Any) -> dict[str, str]:
    """Each feed's label by the id its items name: the holder's own ``IF-<n>``, and in a project
    ``_factory:IF-<n>`` for a feed for all projects that brought items there."""
    out = {f["id"]: f.get("label") or f["id"] for f in kfeeds.feeds(project)}
    if project is not None and project.pid != PLATFORM:
        out.update({f"{PLATFORM}:{f['id']}": f"{f.get('label') or f['id']} (for all projects)"
                    for f in kfeeds.feeds(holder(factory, PLATFORM, create=False))})
    return out


def project_view(factory: Any, pid: str | None, *, state: str | None = None, feed: str | None = None
                 ) -> dict[str, Any]:
    pid = pid or PLATFORM
    project = holder(factory, pid, create=False)
    every = inbox.items(project) if project is not None else []
    shown = inbox.items(project, state=state, feed=feed) if every else []
    feeds = [_feed_row(factory, f, pid) for f in kfeeds.feeds(project)]
    rows = [_item_row(project, i) for i in sorted(shown, key=_order)[:SHOWN]]
    counts = counts_of(every)
    return {"project": pid, "scope": "platform" if pid == PLATFORM else "project",
            "feed_scope": _feed_scope(factory, pid, project),
            "feeds": feeds, "feed_labels": feed_labels(factory, project), "counts": counts,
            "oldest_wait_h": _oldest(factory, every), "items": rows,
            "shown": len(rows), "proposals": proposals(pid, every, feeds, factory),
            "not_measured": _not_measured(feeds, counts), "door": "/i/v1/insights"}


def _feed_scope(factory: Any, pid: str, project: Any) -> str:
    if project is None:
        return "none"
    return scope_of(factory, None if pid == PLATFORM else project)


def _not_measured(feeds: list[dict[str, Any]], counts: dict[str, Any]) -> list[dict[str, Any]]:
    """What cannot be said now, each with why and how: a feed not read now, the acceptance rate before any vetting."""
    out = [{"what": f"{f['label']} ({f['id']})", "why": f["read"].get("why") or f["read"]["said"],
            "how": f["read"].get("fix") or []} for f in feeds if f["read"]["state"] == "not_read_now"]
    if counts["acceptance_rate"] is None:
        out.append({"what": "acceptance rate", "why": "nothing has been vetted yet",
                    "how": ["Accept or dismiss what came in"]})
    return out


def across(factory: Any) -> dict[str, Any]:
    """Per project: to vet, the oldest wait, its feeds and those not read now; and Rihmasto's own unrouted items."""
    every_project = [p for p in [*factory.projects(), holder(factory, PLATFORM, create=False)] if p is not None]
    rows = [r for r in (_across_row(factory, p) for p in every_project) if r is not None]
    total = counts_of([i for p in every_project for i in inbox.items(p)])
    return {"projects": rows, "counts": total, "unvetted": sum(r["unvetted"] for r in rows),
            "unrouted": next((r["unvetted"] for r in rows if r["project"] == PLATFORM), 0)}


def _across_row(factory: Any, p: Any) -> dict[str, Any] | None:
    every, fs = inbox.items(p), kfeeds.feeds(p)
    if not every and not fs:
        return None
    return {"project": p.pid, "title": "Rihmasto itself" if p.pid == PLATFORM else p.meta.get("title"),
            "counts": counts_of(every), "unvetted": len(_unvetted(every)), "feeds": len(fs),
            "oldest_wait_h": _oldest(factory, every),
            "unreachable": sum(1 for f in fs if read_state(f)["state"] == "not_read_now")}


def decide_items(factory: Any, project: Any, make: Any, href: Any) -> list[dict[str, Any]]:
    """One non-blocking row per feed with unvetted items (Decide what matters): its count, oldest wait and Rihma's
    proposal to dismiss the likely duplicates, linking to the card on Insights."""
    by_feed: dict[str, list[dict[str, Any]]] = {}
    for i in _unvetted(inbox.items(project)):
        by_feed.setdefault(i["feed"], []).append(i)
    label = feed_labels(factory, project)
    link = "#/insights" if project.pid.startswith("_") else href(project.pid, "insights")
    out = []
    for fid, rows in by_feed.items():
        dups = sum(1 for i in rows if i.get("likely_duplicate_of"))
        stays = (f"Rihma proposes dismissing the {dups} likely duplicate{_s(dups)}; "
                 if dups else "") + "accept what matters as a change, dismiss the rest with a reason"
        out.append(make(factory, project, ref=fid, source="insight", kind="insight", cause="insight",
                        title=f"{len(rows)} insight{_s(len(rows))} from {label.get(fid, fid)} to vet",
                        created=min(str(i.get("at") or "") for i in rows) or None, count=len(rows), href=link,
                        stays=stays, duplicates=dups))
    return out


def snapshot(factory: Any, project: Any) -> dict[str, Any]:
    """Counts only, for Ask Rihma's snapshot: never a title or a text."""
    every = inbox.items(project)
    fs = kfeeds.feeds(project)
    return {"unvetted": sum(1 for i in every if i.get("state") == "unvetted"), "feeds": len(fs),
            "not_read_now": sum(1 for f in fs if read_state(f)["state"] == "not_read_now")}


__all__ = ["across", "counts_of", "decide_items", "project_view", "proposals", "read_state", "scope_of", "snapshot"]
