"""Imported insights kept, de-duplicated and attributed (FR-INS3): ``ingest``, the items, and a person's paste.

A holder's items are in its records' ``insights_in.json`` ``{n, items, dismissed_fps}``. ``ingest`` takes the items
of one read, push or offer under that file's lock, and for each:

1. the same source key (``<feed>:<the source's id>``) with the same fingerprint: **unchanged**, nothing written;
2. the same key with another fingerprint: **updated** in place while unvetted (``revisions`` + 1); marked
   ``changed_since_accepted`` with the new words kept as ``latest`` when accepted; when dismissed it stays dismissed
   (``changed_since_dismissed`` + 1, no new item: a source that keeps editing a dismissed idea does not bring it
   back);
3. a fingerprint that was dismissed: **dismissed again** (its count goes up), no item;
4. a fingerprint another item has: **duplicate**, ``also_from`` names this feed on that item, no new item;
5. otherwise **new**, with ``likely_duplicate_of`` the most alike unvetted or accepted item, or open change card, when
   their words are at least ``record.SIMILAR`` alike (bounded: the newest 1 000 items and the open change cards,
   their word sets computed once per read).

A feed for all projects routes each item by its ``project``: to that project (its records, its lock alone), or,
naming an unknown or archived project or none, it waits unrouted on Rihmasto's own records with why. Two item files
are never locked at once. An item a feed for all projects brought into a project names that feed ``_factory:IF-<n>``
there, so it is never taken for the project's own ``IF-<n>`` (its list, its push token's status, its labels).

A holder keeps at most ``record.KEPT_MAX`` items: the oldest dismissed fall out first, and when the rest fill it, a
new item is **not kept** (``full`` counts them; a push, an offer and a paste are refused up front with why) until a
person vets what is there.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from kernel.insight_import import ITEMS, PLATFORM, InsightRefused, holder, record, signer
from kernel.store import updating_json

COMPARED = 1000
STATES = ("unvetted", "accepted", "dismissed")


def _empty() -> dict[str, Any]:
    return {"n": 0, "items": [], "dismissed_fps": {}}


def doc(project: Any) -> dict[str, Any]:
    found = project.read(ITEMS, None) if project is not None else None
    return found if isinstance(found, dict) else _empty()


def items(project: Any, *, state: str | None = None, feed: str | None = None) -> list[dict[str, Any]]:
    """A holder's items, newest first, by state (``duplicate``: unvetted likely duplicates) and feed."""
    rows = [i for i in doc(project).get("items", []) if isinstance(i, dict)]
    if state == "duplicate":
        rows = [i for i in rows if i.get("state") == "unvetted" and i.get("likely_duplicate_of")]
    elif state:
        rows = [i for i in rows if i.get("state") == state]
    if feed:
        rows = [i for i in rows if i.get("feed") == feed]
    return sorted(rows, key=lambda i: str(i.get("at") or ""), reverse=True)


def room(project: Any) -> int:
    """How many more items the holder keeps (dismissed ones fall out to make room)."""
    rows = doc(project).get("items", [])
    return record.KEPT_MAX - sum(1 for i in rows if isinstance(i, dict) and i.get("state") != "dismissed")


def full_line(pid: str) -> str:
    return (f"{'Rihmasto' if pid == PLATFORM else pid}'s insights from elsewhere are full "
            f"({record.KEPT_MAX} kept): a person vets what is there first")


def get(project: Any, iid: str) -> dict[str, Any]:
    found = next((i for i in doc(project).get("items", []) if i.get("id") == iid), None)
    if found is None:
        raise KeyError(f"no imported insight {iid} on {getattr(project, 'pid', '?')}")
    return found


# -- ingest -------------------------------------------------------------------------------------------------------

def _known(factory: Any, pid: str | None) -> tuple[str | None, str]:
    """(the project an item names when it may be routed there, else None; why not)."""
    if not pid:
        return None, "it names no project"
    try:
        p = factory.project(pid)
    except (KeyError, ValueError):
        return None, f"no project {pid[:40]} here"
    if p.pid.startswith("_"):
        return None, "it names Rihmasto itself"
    if p.meta.get("archived"):
        return None, f"{pid} is archived"
    return p.pid, ""


def _cards(project: Any) -> list[tuple[str, frozenset[str]]]:
    from kernel.canon import Canon

    if project.pid.startswith("_"):
        return []
    try:
        cards = Canon(project).cards(kind="change", state="open")
    except (OSError, ValueError):
        return []
    return [(c["id"], record.words(str((c.get("payload") or {}).get("text") or c.get("body") or c.get("title"))))
            for c in cards]


def _twins(data: dict[str, Any], project: Any) -> list[tuple[str, frozenset[str]]]:
    kept = [i for i in data["items"] if i.get("state") in ("unvetted", "accepted")][-COMPARED:]
    return [(i["id"], record.words(i.get("title", "") + " " + i.get("text", ""))) for i in kept] + _cards(project)


def _likely(words: frozenset[str], twins: list[tuple[str, frozenset[str]]]) -> str | None:
    best, score = None, 0.0
    for ref, theirs in twins:
        s = record.similar(words, theirs)
        if s >= record.SIMILAR and s > score:
            best, score = ref, s
    return best


def _fields(raw: dict[str, Any]) -> dict[str, Any]:
    return {k: raw.get(k) for k in ("title", "text", "kind", "area", "severity", "confidence", "tags", "evidence")}


def _source(raw: dict[str, Any], via: dict[str, Any]) -> dict[str, Any]:
    return {"tool": raw.get("tool"), "author": raw.get("author"), "id": raw.get("source_id"), "url": raw.get("url"),
            "path": raw.get("path"), "line": raw.get("line"), "created": raw.get("created"), **via}


def _changed(item: dict[str, Any], raw: dict[str, Any], fp: str, now: str) -> str:
    state = item.get("state")
    if state == "unvetted":
        item.update(_fields(raw), fp=fp, revisions=int(item.get("revisions") or 1) + 1, updated_at=now)
        return "updated"
    if state == "accepted":
        item.update(changed_since_accepted=True, latest={"title": raw.get("title"), "text": raw.get("text"),
                                                         "fp": fp, "at": now})
        return "updated"
    item["changed_since_dismissed"] = int(item.get("changed_since_dismissed") or 0) + 1
    return "dismissed_again"


def _new(data: dict[str, Any], raw: dict[str, Any], key: str, fp: str, feed: dict[str, Any], via: dict[str, Any],
         twin: str | None, now: str) -> dict[str, Any]:
    data["n"] = int(data.get("n") or 0) + 1
    item = {"id": f"IN-{data['n']:04d}", "feed": feed.get("ref") or feed["id"],
            "feed_scope": feed.get("scope") or "project", "key": key, "fp": fp, **_fields(raw),
            "source": _source(raw, via), "also_from": [], "state": "unvetted", "likely_duplicate_of": twin,
            "revisions": 1, "at": now, "updated_at": now, "accepted": None, "dismissed": None,
            "changed_since_accepted": False}
    if raw.get("unrouted"):
        item["unrouted"] = raw["unrouted"]
    data["items"].append(item)
    return item


def _one(data: dict[str, Any], raw: dict[str, Any], feed: dict[str, Any], via: dict[str, Any], now: str,
         seen: dict[str, Any]) -> str:
    """What became of one item: unchanged, updated, dismissed_again, duplicates or new."""
    fp = record.fingerprint(raw.get("title") or "", raw.get("text") or "")
    prefix = "*" if feed.get("scope") == "platform" else ""
    arrives = feed.get("kind") in ("push", "agent", "paste") and not raw.get("id_given")
    key = raw.get("key") or f"{prefix}{feed['id']}:{fp if arrives else raw.get('source_id')}"   # routed: its own key
    have = seen["keys"].get(key)
    if have is not None:
        return "unchanged" if have.get("fp") == fp else _changed(have, raw, fp, now)
    dismissed = data.setdefault("dismissed_fps", {})
    if fp in dismissed:
        dismissed[fp] = int(dismissed[fp]) + 1
        return "dismissed_again"
    twin = seen["fps"].get(fp)
    if twin is not None:
        if not any(a.get("key") == key for a in twin["also_from"]):
            twin["also_from"].append({"feed": feed.get("ref") or feed["id"], "key": key, "at": now})
        return "duplicates"
    if seen["room"] <= 0:
        seen["full"].append(key)
        return "full"
    seen["room"] -= 1
    item = _new(data, raw, key, fp, feed, via, _likely(record.words(f"{raw.get('title')} {raw.get('text')}"),
                                                     seen["twins"]), now)
    seen["keys"][key], seen["fps"][fp] = item, item
    seen["new"].append(item["id"])
    return "new"


def _into(project: Any, feed: dict[str, Any], rows: list[dict[str, Any]], via: dict[str, Any], now: str,
          left: list[str] | None = None) -> dict[str, Any]:
    """Keep ``rows`` in ``project``'s items; ``left`` gets the keys not kept because the holder is full."""
    counts: dict[str, Any] = {k: 0 for k in ("new", "updated", "unchanged", "dismissed_again", "duplicates", "full")}
    if feed.get("scope") == "platform" and project.pid != PLATFORM:
        feed = dict(feed, ref=f"{PLATFORM}:{feed['id']}")         # never taken for the project's own IF-<n>
    with updating_json(project.path(ITEMS), _empty()) as data:
        kept = sum(1 for i in data["items"] if i.get("state") != "dismissed")
        seen: dict[str, Any] = {"keys": {i["key"]: i for i in data["items"]},
                                "fps": {i["fp"]: i for i in data["items"]},
                "twins": _twins(data, project), "new": [], "room": record.KEPT_MAX - kept, "full": []}
        for raw in rows:
            counts[_one(data, raw, feed, via, now, seen)] += 1
        prune(data)
    counts["items"] = seen["new"]
    if left is not None:
        left += seen["full"]
    return counts


def _add(total: dict[str, Any], part: dict[str, Any]) -> None:
    for k, v in part.items():
        total[k] = total.get(k, []) + v if isinstance(v, list) else int(total.get(k) or 0) + v


def ingest(factory: Any, pid: str, feed: dict[str, Any], rows: list[dict[str, Any]], *, via: str,
           extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Keep the items of one read, push, offer or paste (see the module's docstring); the counts and new ids.
    ``extra`` is kept with each item's source (the token that pushed it, the agent that offered it)."""
    now = factory.clock.stamp()
    how = {"via": via.split(" ")[0], **(extra or {})}
    if pid != PLATFORM:
        return _into(holder(factory, pid), dict(feed, scope="project"), rows, how, now) | {"routed": {}}
    groups: dict[str | None, list[dict[str, Any]]] = defaultdict(list)
    for raw in rows:
        target, why = _known(factory, raw.get("project"))
        groups[target].append(raw if target else dict(raw, unrouted=why))
    total: dict[str, Any] = {"routed": {}}
    for target, part in groups.items():
        got = _into(holder(factory, target or PLATFORM), dict(feed, scope="platform"), part, how, now)
        if target:
            total["routed"][target] = got["new"]
            factory.project(target).log("insights_routed", {"items": got["items"], "feed": feed["id"],
                                                             "from": PLATFORM, "by": "feed"})
        _add(total, {k: v for k, v in got.items()})
    total["unrouted"] = len(groups.get(None, []))
    return total


def prune(data: dict[str, Any]) -> None:
    """At most ``record.KEPT_MAX`` items: the oldest dismissed go first (their fingerprints stay)."""
    rows = data["items"]
    over = len(rows) - record.KEPT_MAX
    if over <= 0:
        return
    gone = {i["id"] for i in sorted((i for i in rows if i.get("state") == "dismissed"),
                                    key=lambda i: str(i.get("at")))[:over]}
    data["items"] = [i for i in rows if i["id"] not in gone]


# -- a person's paste ---------------------------------------------------------------------------------------------

def paste(factory: Any, pid: str, text: str, *, person: str, persona: str, fmt: str | None = None) -> dict[str, Any]:
    """Import insights a person pasted (Markdown with front matter, or JSON Lines) through the project's ``paste``
    feed, attributed to that person."""
    from kernel.insight_import import feeds, parse

    signer(person, persona)
    if not isinstance(text, str) or not text.strip() or len(text) > record.PUSH_MAX:
        raise ValueError(f"paste one or more insights: Markdown or JSON Lines, at most {record.PUSH_MAX // 1024} KB")
    kind = fmt if fmt in ("md", "jsonl", "json") else ("jsonl" if text.lstrip().startswith("{") else
                                                       "json" if text.lstrip().startswith("[") else "md")
    found, refused, _ = parse.files([(f"pasted.{kind}", text)])
    if not found:
        raise InsightRefused("nothing was read from it: " + "; ".join(r["why"] for r in refused[:3]))
    project = holder(factory, pid)
    if room(project) <= 0:
        raise InsightRefused(full_line(pid))
    feed = feeds.implicit(factory, pid, "paste", "Pasted by a person")
    counts = ingest(factory, pid, feed, found, via="pasted", extra={"by": person.strip()})
    project.log("insights_pasted", {"items": counts["items"], "feed": feed["id"], "new": counts["new"],
                                    "duplicates": counts["duplicates"], "person": person.strip(), "persona": persona})
    return {"project": pid, "feed": feed["id"], "counts": counts, "refused": refused}


__all__ = ["STATES", "doc", "full_line", "get", "ingest", "items", "paste", "prune", "room"]
