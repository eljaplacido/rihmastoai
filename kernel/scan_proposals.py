"""What a scan proposes, accepted or dismissed (FR-OBD1-AC-3): a "Not this" is remembered across rescans.

A scan (kernel/project_scan.py) reads a project's folders and its agents' sessions and makes cards. Each card's id is
a stable hash of where it came from, so a decision on it survives every rescan. This module keeps those decisions in
Rihmasto's own records of the project (``scans/proposals.json``):

- ``accepted`` ``{card_id: {by, persona, at}}`` and ``dismissed`` ``{card_id: {by, persona, at, reason}}``;
- ``dismissed_sources`` ``{source path or session: {by, at, reason}}``: "Not this source" hides every card that
  file or session gives, now and on later scans;
- ``auto_own``: the project's own records are its truth, so the cards a scan reads from them (its own work lists and
  sources, its agents' to-do lists and memory notes) show on the Board without being accepted one by one. It is the
  shipped default for every project (``AUTO_OWN_DEFAULT``); a project may turn it off, and then only accepted cards
  show. The sheet says which applies, platform-wide or this project's own.

``sheet`` lists what the latest scan proposes that nobody decided yet, grouped by source, with the scan's missing
items. ``on_board`` filters the scanned cards for the Board. ``decide`` and ``restore`` are signed and ledgered
(``scan_proposals_decided``, ``scan_proposals_restored``). Reading writes nothing.

The project's own sources the scan can offer (FR-STA1-AC-25): ``sources`` lists what source detection proposes
(kernel/native_sources.py) that is not mapped yet, for an adopted or attached project; ``accept_sources`` maps the
keys a person ticked with one signature (each through ``native_sources.map_source``) and logs ``scan_accepted``.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person

FILE = "scans/proposals.json"
AUTO_OWN_DEFAULT = True
AUTO_KINDS = ("own", "own_source", "session_todo", "agent_memory")   # read from the project's and agents' own records
MAX_IDS = 3000


def _blank() -> dict[str, Any]:
    return {"accepted": {}, "dismissed": {}, "dismissed_sources": {}, "auto_own": None}


def state(project: Any) -> dict[str, Any]:
    got = project.read(FILE, {}) or {}
    out = _blank()
    if isinstance(got, dict):
        for k in ("accepted", "dismissed", "dismissed_sources"):
            out[k] = got.get(k) if isinstance(got.get(k), dict) else {}
        out["auto_own"] = got.get("auto_own") if isinstance(got.get("auto_own"), bool) else None
    return out


def auto_own(st: dict[str, Any]) -> tuple[bool, str]:
    """Whether the project's own records show without acceptance, and whose setting says so."""
    if st.get("auto_own") is None:
        return AUTO_OWN_DEFAULT, "platform default"
    return bool(st["auto_own"]), "this project's own setting"


def source_key(card: dict[str, Any]) -> str:
    """The file or session a card came from: what "Not this source" hides."""
    src = card.get("source") or {}
    return str(card.get("session") or src.get("path") or src.get("said") or src.get("kind") or "")


def _hidden(card: dict[str, Any], st: dict[str, Any]) -> bool:
    return card.get("id") in st["dismissed"] or source_key(card) in st["dismissed_sources"]


def on_board(project: Any, cards: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """The scanned cards the Board shows, and how many the scan proposes that nobody decided yet."""
    st = state(project)
    auto, _ = auto_own(st)
    out, proposed = [], 0
    for c in cards:
        if _hidden(c, st):
            continue
        decided = c.get("id") in st["accepted"]
        proposed += 0 if decided else 1
        if decided or (auto and (c.get("source") or {}).get("kind") in AUTO_KINDS):
            out.append(c)
    return out, proposed


def sheet(project: Any) -> dict[str, Any]:
    """What the latest scan proposes that is neither accepted nor dismissed, grouped by source, with its missing
    items; never scanned, it says so."""
    from kernel import project_scan

    doc = project_scan.latest(project)
    st = state(project)
    auto, whose = auto_own(st)
    base = {"project": project.pid, "auto_own": auto, "auto_own_from": whose, "auto_own_default": AUTO_OWN_DEFAULT,
            "accepted": len(st["accepted"]), "dismissed": len(st["dismissed"]),
            "dismissed_sources": sorted(st["dismissed_sources"]), "dismissed_ids": sorted(st["dismissed"])[:200]}
    if doc is None:
        return base | {"scanned": False, "groups": [], "proposed": 0, "missing": [],
                       "said": "Never scanned: Scan this project reads its folders and agents and proposes cards."}
    groups: dict[str, dict[str, Any]] = {}
    for c in doc.get("cards") or []:
        if _hidden(c, st) or c.get("id") in st["accepted"]:
            continue
        key = source_key(c)
        g = groups.setdefault(key, {"source": key, "said": (c.get("source") or {}).get("said"), "cards": []})
        g["cards"].append({k: c.get(k) for k in ("id", "code", "title", "column", "status", "part", "owner")})
    rows = sorted(groups.values(), key=lambda g: -len(g["cards"]))
    for g in rows:
        g["count"] = len(g["cards"])
    n = sum(g["count"] for g in rows)
    return base | {"scanned": True, "scan": doc.get("id"), "groups": rows, "proposed": n,
                   "missing": doc.get("missing") or [],
                   "said": f"Scan {doc.get('id')} proposes {n} card(s) nobody accepted or dismissed yet"
                           + (" (they show on the Board: the project's own records are its truth, "
                              f"{whose})." if auto else f" (only accepted cards show: {whose}).")}


def _signed(person: str, persona: str) -> str:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a scan's proposals are decided by a named person")
    if persona not in PERSONAS:
        raise ValueError(f"persona must be one of {', '.join(PERSONAS)}")
    return person.strip()


def _ids(raw: Any) -> list[str]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list) or not all(isinstance(x, str) and 0 < len(x) <= 200 for x in raw):
        raise ValueError("card ids are a list of short strings")
    return raw[:MAX_IDS]


def decide(project: Any, *, accept: Any = None, dismiss: Any = None, dismiss_source: Any = None,
           reason: str = "", auto: Any = None, person: str, persona: str) -> dict[str, Any]:
    """Accept cards (a list of ids, or 'all' the sheet proposes), dismiss cards or whole sources, or set the
    project's own auto_own; signed and ledgered with the counts."""
    who = _signed(person, persona)
    st = state(project)
    at = project.factory.clock.stamp()
    if accept == "all":
        accept = [c["id"] for g in sheet(project)["groups"] for c in g["cards"]]
    took, dropped, sources = _ids(accept), _ids(dismiss), _ids(dismiss_source)
    if auto is not None and not isinstance(auto, bool):
        raise ValueError("auto_own is true or false")
    if not (took or dropped or sources or auto is not None):
        raise ValueError("name what to accept or dismiss")
    why = str(reason or "").strip()[:300]
    for cid in took:
        st["accepted"][cid] = {"by": who, "persona": persona, "at": at}
        st["dismissed"].pop(cid, None)
    for cid in dropped:
        st["dismissed"][cid] = {"by": who, "persona": persona, "at": at, "reason": why}
        st["accepted"].pop(cid, None)
    for key in sources:
        st["dismissed_sources"][key] = {"by": who, "persona": persona, "at": at, "reason": why}
    if auto is not None:
        st["auto_own"] = auto
    project.write(FILE, st)
    counts = {"accepted": len(took), "dismissed": len(dropped), "dismissed_sources": len(sources)}
    project.log("scan_proposals_decided", counts | {"auto_own": auto, "reason": why, "person": who,
                                                    "persona": persona})
    return {"decided": counts, "auto_own": auto_own(st)[0],
            "said": f"Accepted {counts['accepted']}, dismissed {counts['dismissed']} card(s) and "
                    f"{counts['dismissed_sources']} source(s); a rescan keeps these decisions."}


def restore(project: Any, ids: Any, *, person: str, persona: str, sources: Any = None) -> dict[str, Any]:
    """Bring dismissed cards (or sources) back as proposals; signed and ledgered."""
    who = _signed(person, persona)
    st = state(project)
    back = [cid for cid in _ids(ids) if st["dismissed"].pop(cid, None) is not None]
    back_src = [k for k in _ids(sources) if st["dismissed_sources"].pop(k, None) is not None]
    if not (back or back_src):
        raise KeyError("none of these was dismissed")
    project.write(FILE, st)
    project.log("scan_proposals_restored", {"cards": len(back), "sources": len(back_src), "person": who,
                                            "persona": persona})
    return {"restored": back, "sources": back_src, "said": f"{len(back) + len(back_src)} brought back as proposals."}


def sources(project: Any) -> list[dict[str, Any]]:
    """The project's own sources detection proposes and nobody mapped yet; [] for a project that keeps none."""
    from kernel import native_sources

    if not native_sources.applies(project):
        return []
    try:
        found = native_sources.proposals(project)["proposals"]
    except (OSError, ValueError, KeyError, LookupError):
        return []
    mapped = {(s.get("kind"), s.get("glob") or "") for s in native_sources.active(project)}
    return [{k: p.get(k) for k in ("key", "kind", "glob", "label", "count", "why", "every")}
            for p in found if (p.get("kind"), p.get("glob") or "") not in mapped]


def accept_sources(project: Any, keys: Any, *, person: str, persona: str) -> dict[str, Any]:
    """Map each proposed source named by its key, signed once; ``scan_accepted`` names the keys."""
    from kernel import native_sources

    who = _signed(person, persona)
    wanted = _ids(keys)
    if not wanted:
        raise ValueError("name the proposals to accept (their keys)")
    offered = {p["key"] for p in sources(project)}
    unknown = [k for k in wanted if k not in offered]
    if unknown:
        raise KeyError(f"not proposed now: {', '.join(unknown[:5])} (scan again, or it is mapped already)")
    mapped = [native_sources.map_source(project, person=who, persona=persona, key=k)["source"]["id"] for k in wanted]
    project.log("scan_accepted", {"keys": wanted, "sources": mapped, "person": who, "persona": persona})
    return {"accepted": wanted, "sources": mapped, "said": f"Mapped {len(mapped)} source(s) as the project's own: "
            + ", ".join(mapped) + ". They are read now and on every scan."}


__all__ = ["AUTO_KINDS", "AUTO_OWN_DEFAULT", "FILE", "accept_sources", "decide", "on_board", "restore", "sheet",
           "source_key", "sources", "state"]
