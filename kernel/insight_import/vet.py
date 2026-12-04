"""Vetting insights from elsewhere (FR-INS3): a named person accepts, dismisses or routes them, in one signed batch.

- ``accept``: up to 50 unvetted items of a project, each **checked before anything is written** (an accepted,
  dismissed or unknown id refuses the whole call, each named). Each becomes a change card through the same path as
  a filed change (``change.submit``, then ``Canon.edit_card`` adds ``refs.insight`` and ``payload.insight``, then
  ``change.triage`` by rule), its text starting ``[insight IN-… via IF-…]`` (the feed's id, which Decide what matters
  strips) and naming its source. ``as_="question"`` files it with the question hint. A failure part-way (a disk
  error) cannot un-file a card already filed: the answer lists what was done, and so does the ledger.
- ``dismiss``: with a reason (``not_now``, ``duplicate``, ``wrong_project``, ``not_true``, ``other``) and an optional
  note kept in the records; the item's fingerprint joins ``dismissed_fps``, so the same content from any feed is
  never a new item again. The ledger names the ids and the reason's category only.
- ``route``: items of a feed for all projects that named no known project move from Rihmasto's own records into a
  project, each de-duplicated there by its own key and kept under its own feed, recorded in both ledgers.
"""

from __future__ import annotations

from typing import Any

from kernel.insight_import import ITEMS, PLATFORM, InsightRefused, holder, inbox, signer
from kernel.store import updating_json

MAX_BATCH = 50
REASONS = ("not_now", "duplicate", "wrong_project", "not_true", "other")
AS = ("change", "question")


def _ids(ids: Any) -> list[str]:
    if isinstance(ids, str):
        ids = [ids]
    if not isinstance(ids, list) or not ids or len(ids) > MAX_BATCH or not all(isinstance(i, str) for i in ids):
        raise ValueError(f"name 1 to {MAX_BATCH} insights by id (IN-0001)")
    return list(dict.fromkeys(i.strip() for i in ids))


def _checked(project: Any, ids: list[str], verb: str) -> list[dict[str, Any]]:
    """Every item named, unvetted; else InsightRefused naming each that is not."""
    have = {i["id"]: i for i in inbox.doc(project).get("items", [])}
    bad = [f"{i} is {have[i]['state']}" if i in have else f"{i} is not here" for i in ids
           if i not in have or have[i].get("state") != "unvetted"]
    if bad:
        raise InsightRefused(f"nothing was {verb}: " + "; ".join(bad))
    return [have[i] for i in ids]


def _text(item: dict[str, Any]) -> str:
    src = item.get("source") or {}
    platform = item.get("feed_scope") == "platform" and "a feed for all projects"
    said = ", ".join(str(x) for x in (src.get("tool"), src.get("author"), src.get("url"), platform) if x)
    fid = str(item["feed"]).rpartition(":")[2]          # _factory:IF-1 is said IF-1, and where it came from below
    body = f"[insight {item['id']} via {fid}] {item.get('title') or ''}\n\n{item.get('text') or ''}"
    return (body.rstrip() + (f"\n\nSource: {said}" if said else ""))[:4000]


def _file(project: Any, item: dict[str, Any], as_: str, person: str, persona: str) -> dict[str, Any]:
    from kernel.canon import Canon
    from kernel.change import submit, triage

    card = submit(project, persona=persona, person=person, text=_text(item),
                  kind_hint="question" if as_ == "question" else None)
    with Canon(project).edit_card(card["id"]) as c:
        c.setdefault("refs", {})["insight"] = item["id"]
        c.setdefault("payload", {})["insight"] = {"feed": item["feed"], "key": item["key"], "fp": item["fp"],
                                                  "url": (item.get("source") or {}).get("url")}
    got = triage(project, card["id"], model=None)
    return {"item": item["id"], "card": card["id"], "class": (got or {}).get("class")}


def _mark(project: Any, done: dict[str, str], fields: dict[str, Any]) -> None:
    with updating_json(project.path(ITEMS), inbox._empty()) as data:
        for item in data["items"]:
            if item["id"] in done:
                item.update(state="accepted", accepted=dict(fields, card=done[item["id"]]))


def accept(factory: Any, pid: str, ids: Any, *, person: str, persona: str, as_: str = "change") -> dict[str, Any]:
    """Accept unvetted items as change cards (or questions), in one signed call; see the module's docstring."""
    signer(person, persona)
    if as_ not in AS:
        raise ValueError("accept as change or question")
    if not pid or pid == PLATFORM:
        raise InsightRefused("a change is filed in a project: send the insight to a project first")
    project = holder(factory, pid)
    chosen = _checked(project, _ids(ids), "accepted")
    accepted: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    fields = {"by": person.strip(), "persona": persona, "at": factory.clock.stamp(), "as": as_}
    for item in chosen:
        try:
            accepted.append(_file(project, item, as_, person.strip(), persona))
        except (OSError, ValueError) as exc:
            failed.append({"item": item["id"], "why": str(exc)[:200]})
            break
    _mark(project, {a["item"]: a["card"] for a in accepted}, fields)
    project.log("insights_accepted", {"items": [a["item"] for a in accepted], "cards": [a["card"] for a in accepted],
                                      "as": as_, "person": person.strip(), "persona": persona})
    left = [i["id"] for i in chosen if i["id"] not in {a["item"] for a in accepted}]
    return {"project": pid, "accepted": accepted, "refused": failed, "left_unvetted": left}


def dismiss(factory: Any, pid: str | None, ids: Any, *, person: str, persona: str, reason: str,
            note: str = "") -> dict[str, Any]:
    """Dismiss unvetted items with a reason; the same content arriving again from any feed stays out."""
    signer(person, persona)
    if reason not in REASONS:
        raise ValueError(f"a reason is one of {', '.join(REASONS)}")
    pid = pid or PLATFORM
    project = holder(factory, pid)
    chosen = _checked(project, _ids(ids), "dismissed")
    names = {i["id"] for i in chosen}
    fields = {"by": person.strip(), "persona": persona, "at": factory.clock.stamp(), "reason": reason,
              "note": str(note or "").strip()[:300]}
    with updating_json(project.path(ITEMS), inbox._empty()) as data:
        fps = data.setdefault("dismissed_fps", {})
        for item in data["items"]:
            if item["id"] in names:
                item.update(state="dismissed", dismissed=dict(fields))
                fps[item["fp"]] = int(fps.get(item["fp"]) or 0)
    project.log("insights_dismissed", {"items": sorted(names), "reason": reason, "person": person.strip(),
                                       "persona": persona})
    return {"project": pid, "dismissed": sorted(names), "reason": reason}


def _routed_row(item: dict[str, Any]) -> dict[str, Any]:
    """An unrouted item as a row to keep in a project: its words, its source, and its own de-duplication key."""
    src = item.get("source") or {}
    return {**{k: item.get(k) for k in ("title", "text", "kind", "area", "severity", "confidence", "tags", "evidence")},
            **{k: src.get(k) for k in ("tool", "author", "url", "path", "line", "created")},
            "source_id": src.get("id"), "id_given": True, "key": item["key"]}


def route(factory: Any, ids: Any, *, to: str, person: str, persona: str) -> dict[str, Any]:
    """Send unrouted items of a feed for all projects to project ``to``: de-duplicated there by each item's own key,
    filed under its own feed, gone from here (an item the project has no room for stays here, said in ``full``)."""
    signer(person, persona)
    target, why = inbox._known(factory, str(to or "").strip())
    if target is None:
        raise InsightRefused(f"they cannot be sent there: {why}")
    home = holder(factory, PLATFORM)
    chosen = _checked(home, _ids(ids), "sent")
    there, now, via = holder(factory, target), factory.clock.stamp(), {"via": "routed", "by": person.strip()}
    got: dict[str, Any] = {}
    left: list[str] = []
    for fid in dict.fromkeys(i["feed"] for i in chosen):
        part = inbox._into(there, {"id": fid, "kind": "routed", "scope": "platform"},
                           [_routed_row(i) for i in chosen if i["feed"] == fid], via, now, left)
        inbox._add(got, part)
    gone = set(left)
    names = {i["id"] for i in chosen if i["key"] not in gone}
    with updating_json(home.path(ITEMS), inbox._empty()) as data:
        data["items"] = [i for i in data["items"] if i["id"] not in names]
    payload = {"person": person.strip(), "persona": persona}
    home.log("insights_routed", {"items": sorted(names), "to": target, **payload})
    factory.project(target).log("insights_routed", {"items": got["items"], "from": PLATFORM, **payload})
    return {"project": target, "routed": sorted(names), "counts": got,
            "full": sorted(i["id"] for i in chosen if i["id"] not in names)}


__all__ = ["AS", "MAX_BATCH", "REASONS", "accept", "dismiss", "route"]
