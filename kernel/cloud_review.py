"""Cloud agents' outputs in the Review's "From agents" group and in the Swarm's "Cloud and remote agents" band
(FR-CLD2).

All of it reads only what the follow kept: the snapshot in the project's ``cloud_agents.json`` (``seen``,
``last_follow``) and the ledger's ``cloud_output_seen``/``cloud_output_changed`` records, never git or gh. The
Review re-reads every project and the Swarm re-reads every 30 seconds; a gh call there would stall both. A project
whose cloud agents were never followed adds nothing.

- ``from_cloud``: one Review item per output recorded in the period (its latest record), and every output whose turn
  is the person's however old (ranked first, like a waiting proposal); Seen marks it as looked at.
- ``lanes``: one Swarm lane per agent seen in the window: a span per pull request from opened to merged/closed/now,
  a dot per pushed branch or commit; one ``cloud:none`` lane saying why when the last follow could not read GitHub.
- ``stuck``: failed CI with no newer commit for 2 hours (waiting on the agent), a review waiting more than
  ``WAIT_HOURS`` (waiting on you).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import cloud_agents
from kernel.review_items import action, href, item

BAND = {"key": "cloud", "label": "Cloud and remote agents"}
WAIT_HOURS = 24
CI_STALL_HOURS = 2
KINDS = ("cloud_output_seen", "cloud_output_changed")
TONE = {"ci_failed": "critical", "changes_requested": "serious", "waiting_review": "warning", "approved": "warning",
        "merged": "good", "draft": "info", "ci_running": "info", "closed": "neutral", "pushed": "info",
        "committed": "neutral"}


def _title(o: dict[str, Any], oid: str) -> str:
    what = f"PR #{o.get('number')}" if o.get("kind") == "pr" else oid
    state = cloud_agents.STATE_WORDS.get(str(o.get("state")), str(o.get("state")))
    return f"{o.get('label') or o.get('agent')}: {what} {state}" + (f": {o['title']}" if o.get("title") else "")


def _latest(project: Any, start: str, end: str) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    """Each output's latest cloud record in the period, and the seq of the latest Seen mark on each item."""
    latest: dict[str, dict[str, Any]] = {}
    marks: dict[str, int] = {}
    for r in project.ledger().records():
        ev = r.get("event") or {}
        kind, pl, at = ev.get("kind"), ev.get("payload") or {}, str(ev.get("at") or "")
        if kind == "review_marked" and isinstance(pl.get("item"), str):
            marks[pl["item"]] = r["seq"]
        elif kind in KINDS and start <= at <= end and pl.get("output"):
            latest[pl["output"]] = {"seq": r["seq"], "at": at, "kind": kind}
    return latest, marks


def _item(project: Any, oid: str, o: dict[str, Any], rec: dict[str, Any], new: bool, marks: dict[str, int]
          ) -> dict[str, Any]:
    iid = f"{project.pid}/ledger/{rec['seq']}"
    waiting = o.get("turn") == "person"
    link = href(project.pid, "cloud", oid)
    links: list[dict[str, Any]] = [{"label": "Cloud agents", "href": link}]
    if o.get("url"):
        links.append({"label": "Open on GitHub", "href": o["url"], "external": True})
    seen = marks.get(iid, -1) > rec["seq"]
    return item(iid, "agents", f"cloud_{o.get('state')}", _title(o, oid), project, at=rec.get("at"),
                by={"type": "agent", "name": o.get("label") or o.get("agent"), "harness": o.get("harness"),
                    "where": o.get("where"), "operator": o.get("operator")},
                rank=(0 if waiting else 1) * 100_000 - rec["seq"],
                record={"project": project.pid, "seq": rec["seq"], "kind": rec.get("kind"), "output": oid},
                links=links, new=new, reviewed={"seq": marks[iid]} if seen else None,
                actions=[action("reviewed", "Seen", key="r", path="/api/review/mark", body={"items": [iid]}),
                         action("open", "Reply to the agent", key="o", link=link)])


def from_cloud(project: Any, start: str, end: str) -> list[dict[str, Any]]:
    """The Review's cloud items of ``project`` in ``[start, end]``, and those waiting on a person however old."""
    seen = cloud_agents.snapshot(project)["seen"]
    if not seen:
        return []
    latest, marks = _latest(project, start, end)
    out = []
    for oid, o in seen.items():
        rec = latest.get(oid)
        if rec is None and o.get("turn") == "person" and isinstance(o.get("seq"), int):
            rec = {"seq": o["seq"], "at": o.get("updated_at"), "kind": "cloud_output_seen"}
            out.append(_item(project, oid, o, rec, False, marks))
        elif rec is not None:
            out.append(_item(project, oid, o, rec, True, marks))
    return out


# -- the Swarm --------------------------------------------------------------------------------------------------------

def _mark(oid: str, o: dict[str, Any], since: str, now: str) -> dict[str, Any] | None:
    at = str(o.get("first_seen") or o.get("updated_at") or "")
    last = str(o.get("updated_at") or at)
    if max(at, last) < since:
        return None
    label = _title(o, oid)
    tone = TONE.get(str(o.get("state")), "neutral")
    if o.get("kind") == "pr":
        end = last if o.get("state") in ("merged", "closed") else now
        return {"id": oid, "kind": "span", "at": max(at, since), "end": end, "tone": tone, "label": label}
    return {"id": oid, "kind": "dot", "at": last, "tone": tone, "label": label}


def _lane(name: str, o: dict[str, Any]) -> dict[str, Any]:
    return {"key": f"cloud:{name}", "band": BAND["key"], "label": o.get("label") or name,
            "sub": f"{o.get('where') or 'cloud'}, by {o.get('matched_by') or 'a rule'}", "icon": "cloud",
            "harness": o.get("harness"), "marks": []}


def _unread(last: dict[str, Any]) -> dict[str, Any] | None:
    """The lane saying why pull requests cannot be seen, when the last follow could not read GitHub."""
    if (last.get("measured") or {}).get("forge"):
        return None
    why = "; ".join(last.get("why") or []) or "GitHub was not read at the last follow"
    return {"key": "cloud:none", "band": BAND["key"], "label": "Pull requests on GitHub", "icon": "cloud",
            "marks": [], "off": {"note": why, "ask": "Why can't Rihmasto see the cloud agents?"}}


def lanes(project: Any, since: str, now: str) -> list[dict[str, Any]]:
    """The Swarm's cloud band: one lane per agent with outputs in the window, or one saying why none can be seen."""
    snap = cloud_agents.snapshot(project)
    if not snap["seen"] and not snap["last_follow"]:
        return []
    by: dict[str, dict[str, Any]] = {}
    for oid, o in sorted(snap["seen"].items(), key=lambda kv: str(kv[1].get("first_seen") or "")):
        mark = _mark(oid, o, since, now)
        if mark is not None:
            name = str(o.get("agent") or "agent")
            by.setdefault(name, _lane(name, o))["marks"].append(mark)
    out = list(by.values())
    for lane in out:
        lane["tail"] = f"{len(lane['marks'])} output" + ("" if len(lane["marks"]) == 1 else "s")
    unread = _unread(snap["last_follow"])
    return out + ([unread] if unread else [])


def _hours(since: Any, now: str) -> float:
    try:
        a = dt.datetime.fromisoformat(str(since).replace("Z", "+00:00"))
        b = dt.datetime.fromisoformat(now.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    return (b - a).total_seconds() / 3600


def stuck(project: Any, now: str) -> list[dict[str, Any]]:
    """What a cloud agent's output needs now: failed CI with no newer commit for 2 h; a review waiting a day."""
    out = []
    for oid, o in cloud_agents.snapshot(project)["seen"].items():
        what = f"PR #{o.get('number')}" if o.get("kind") == "pr" else oid
        link = href(project.pid, "cloud", oid)
        lane = f"cloud:{o.get('agent')}"
        if o.get("state") == "ci_failed" and _hours(o.get("last_commit_at") or o.get("updated_at"), now) >= \
                CI_STALL_HOURS:
            out.append({"rule": "waiting_on_agent", "lane": lane, "item": oid,
                        "said": f"{what} by {o.get('label')} failed CI and nothing was pushed since",
                        "fix": {"kind": "cloud", "label": "Reply to the agent", "href": link}})
        elif o.get("state") == "waiting_review" and _hours(o.get("updated_at"), now) >= WAIT_HOURS:
            out.append({"rule": "waiting_on_you", "lane": lane, "item": oid,
                        "said": f"{what} by {o.get('label')} has waited for your review over {WAIT_HOURS} hours",
                        "fix": {"kind": "cloud", "label": f"Open {what}", "href": link}})
    return out


def into_swarm(project: Any, view: dict[str, Any]) -> dict[str, Any]:
    """The Swarm's view with the cloud band's lanes and what waits (the one hook at the end of swarm.view)."""
    try:
        extra = lanes(project, view["since"], view["now"])
        needs = [] if project.meta.get("archived") else stuck(project, view["now"])
    except (OSError, ValueError, KeyError):
        return view
    if not extra and not needs:
        return view
    from kernel import swarm

    view["lanes"] = view["lanes"] + extra
    view["stuck"] = view["stuck"] + needs
    summary = dict(view["summary"])
    summary["waiting_on_you"] += sum(1 for s in needs if s["rule"] == "waiting_on_you")
    summary["stuck"] += len(needs)
    view["summary"] = summary
    view["said"] = swarm.said(project, summary, view["stuck"])
    return view


__all__ = ["BAND", "WAIT_HOURS", "from_cloud", "into_swarm", "lanes", "stuck"]
