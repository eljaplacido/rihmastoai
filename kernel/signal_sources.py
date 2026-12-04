"""Connected sources of signals (FR-SIG1, FB-0015): Rihma proposes where a project's users talk, a person confirms,
and Rihma collects it from then on.

A project's sources are kept in ``signal_sources.json`` (its own records, never the project's folder): each with its
id (``SS-<n>``), the find it came from (kernel/signal_found.py: its key, family, adapter, label and where), its state
(``connected`` or ``stopped``), who connected it and when, the automation that collects it, and its last read.

- ``connect``: a person confirms a find; it is recorded, signed (``signal_source_connected`` in the project's
  ledger), an automation is set that reads it every morning with that person's rights (action ``collect``, so it
  shows in Automations as what runs where), and it is read once at once. A find that needs IT, or that no reader
  exists for, is refused with what to do;
- ``read``: the adapter reads it (kernel/signal_adapters.py) and the records are kept in ``signals_read.json``
  (``signal_source_read``); a source that cannot be read keeps its last records and says why;
- ``stop``: it is no longer read (``signal_source_stopped``), its automation paused; its records stay, said as old.

Nothing is ever written to the project's repository or folder.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person
from kernel.store import updating_json

FILE = "signal_sources.json"
READ = "signals_read.json"
STATES = ("connected", "stopped")
DAILY = "06:00"
ACTION = {"collect": {"label": "collect what users say from a connected source (the Square)",
                      "personas": tuple(PERSONAS), "per_project": True}}


class SignalRefused(DecisionRefused):
    """A source that may not be connected, read or stopped, with why and what to do instead."""


def _book(project: Any) -> dict[str, Any]:
    return project.read(FILE, None) or {"n": 0, "sources": []}


def sources(project: Any) -> list[dict[str, Any]]:
    return list(_book(project)["sources"])


def get(project: Any, sid: str) -> dict[str, Any]:
    found = next((s for s in sources(project) if s["id"] == sid), None)
    if found is None:
        raise KeyError(f"no signal source {sid} on {project.pid}")
    return found


def kept(project: Any) -> dict[str, Any]:
    """The latest read of every source: {source id: {at, records, left_out, error, ...}}, empty before any."""
    found = project.read(READ, None)
    return found if isinstance(found, dict) else {}


def _forget(project: Any) -> None:
    from kernel import signal_found

    signal_found.forget(project)


def _signer(person: str, persona: str) -> None:
    if not is_person(person):
        raise SignalRefused(f"{person!r} is not a person: a named person connects, reads or stops a source")
    if persona not in PERSONAS:
        raise SignalRefused(f"persona must be one of {', '.join(PERSONAS)}")


def _automation(factory: Any, project: Any, src: dict[str, Any], person: str, persona: str) -> tuple[str | None, str]:
    """The automation that collects the source every morning, set with the person's rights; (its id, or None and
    why not)."""
    from kernel import automations

    if src.get("automation"):   # connected again after a stop: its own automation goes on, never a second one
        try:
            a = automations.get(factory, src["automation"])
            if a["state"] == "paused":
                automations.resume(factory, a["id"], person=person, persona=persona)
                return a["id"], ""
            if a["state"] == "active":
                return a["id"], ""
        except (DecisionRefused, ValueError, KeyError, PermissionError):
            pass   # removed, or not this person's to resume: a new one is set below
    raw = {"name": f"Collect {src['label']}"[:80], "trigger": {"kind": "schedule", "daily": DAILY},
           "action": {"kind": "collect", "source": src["id"]}, "scope": {"kind": "project", "projects": [project.pid]}}
    try:
        return automations.add(factory, raw, person=person, persona=persona,
                               origin={"via": "signal_source", "ref": src["id"], "project": project.pid})["id"], ""
    except (DecisionRefused, ValueError, KeyError, PermissionError) as exc:
        return None, str(exc)[:200]


def _connectable(f: dict[str, Any] | None, project: Any, key: str) -> dict[str, Any]:
    """The find, when it can be connected now; else the refusal with why and what to do."""
    if f is None:
        raise SignalRefused(f"Rihma finds nothing called {key!r} on {project.pid}: ask where its users talk to see "
                            "what can be connected")
    if f["how"] == "built_in":
        raise SignalRefused(f"{f['label']} is kept by Rihmasto already: nothing to connect")
    if f["how"] != "connectable":
        raise SignalRefused(f"{f['label']} cannot be read by Rihma yet: {f['why']}")
    if f.get("source") and f["state"] == "connected":
        raise SignalRefused(f"{f['label']} is connected already ({f['source']})")
    return f


def connect(factory: Any, project: Any, key: str, *, person: str, persona: str) -> dict[str, Any]:
    """Connect a find (its key), set its collecting automation and read it once."""
    from kernel import signal_found

    _signer(person, persona)
    f = _connectable(signal_found.find(factory, project, str(key or "")), project, key)
    now, by = factory.clock.stamp(), {"person": person.strip(), "persona": persona}
    with updating_json(project.path(FILE), {"n": 0, "sources": []}) as book:
        src = next((s for s in book["sources"] if s["key"] == f["key"]), None)
        if src is None:
            book["n"] += 1
            src = {"id": f"SS-{book['n']}", "key": f["key"]}
            book["sources"].append(src)
        src.update({k: f.get(k) for k in ("family", "adapter", "label", "where", "who_key", "folders", "own")
                    if f.get(k) is not None})
        src.update(state="connected", by=by, at=now, stopped=None)
        (book.get("dismissed") or {}).pop(f["key"], None)   # connected after all: Not here undone (FR-SIG1-AC-12)
    aid, why = _automation(factory, project, src, person, persona)
    with updating_json(project.path(FILE), {"n": 0, "sources": []}) as book:
        next(s for s in book["sources"] if s["id"] == src["id"]).update(automation=aid, automation_why=why or None)
    _forget(project)
    project.log("signal_source_connected", {"source": src["id"], "key": f["key"], "family": f["family"],
                                            "label": f["label"], "automation": aid, **by})
    got = read(factory, project, src["id"], person=person, persona=persona, via="connected")
    return {"source": get(project, src["id"]), "read": got, "automation": aid, "automation_why": why or None}


def read(factory: Any, project: Any, sid: str, *, person: str, persona: str, via: str = "asked") -> dict[str, Any]:
    """Read a connected source now; its records replace the last ones. A source that cannot be read keeps its last
    records and says why."""
    from kernel import signal_adapters as sa

    _signer(person, persona)
    src = get(project, sid)
    if src.get("state") != "connected":
        raise SignalRefused(f"{sid} was stopped: connect it again to read it")
    now = factory.clock.stamp()
    try:
        records, left = sa.ADAPTERS[src["adapter"]](factory, project, src)
        error = None
    except sa.SourceUnread as exc:
        records, left, error = None, 0, str(exc)[:400]
    with updating_json(project.path(READ), {}) as data:
        before = data.get(sid) or {}
        data[sid] = {"at": now, "by": person.strip(), "via": via, "error": error,
                     "records": records if records is not None else before.get("records", []),
                     "left_out": left if records is not None else before.get("left_out", 0),
                     "read_at": now if records is not None else before.get("read_at")}
        out = {k: v for k, v in data[sid].items() if k != "records"} | {"count": len(data[sid]["records"])}
    with updating_json(project.path(FILE), {"n": 0, "sources": []}) as book:
        next(s for s in book["sources"] if s["id"] == sid)["last"] = {"at": now, "count": out["count"], "error": error}
    _forget(project)
    project.log("signal_source_read", {"source": sid, "records": out["count"], "left_out": out["left_out"],
                                       "error": error, "via": via, "person": person.strip(), "persona": persona})
    return out | {"joined": _joined(factory, project, person, persona, via)}


def _joined(factory: Any, project: Any, person: str, persona: str, via: str) -> list[dict[str, Any]]:
    """New signals join the open change made from their theme (kernel/signal_theme_all.py, FR-SGA1); a failure there
    never fails the read."""
    from kernel import signal_theme_all

    try:
        return signal_theme_all.join_open(factory, project, person=person, persona=persona, via=f"read {via}")
    except (OSError, ValueError, KeyError, DecisionRefused):
        return []


def stop(factory: Any, project: Any, sid: str, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """Stop reading a source: its automation is paused, its records stay (said as old)."""
    from kernel import automations

    _signer(person, persona)
    src = get(project, sid)
    if src.get("state") == "stopped":
        raise SignalRefused(f"{sid} is stopped already")
    why = str(reason or "").strip()[:300] or f"stopped by {person.strip()}"
    with updating_json(project.path(FILE), {"n": 0, "sources": []}) as book:
        s = next(x for x in book["sources"] if x["id"] == sid)
        s.update(state="stopped", stopped={"by": person.strip(), "persona": persona, "at": factory.clock.stamp(),
                                           "why": why})
    if src.get("automation"):
        try:
            automations.pause(factory, src["automation"], person=person, persona=persona, reason=f"{sid} stopped")
        except (DecisionRefused, KeyError, ValueError):
            pass   # removed or paused already: the source is stopped either way
    _forget(project)
    project.log("signal_source_stopped", {"source": sid, "why": why, "person": person.strip(), "persona": persona})
    return get(project, sid)


# -- the automations' action ---------------------------------------------------------------------------------------

def _fields(factory: Any, a: dict[str, Any]) -> dict[str, Any]:
    sid = str(a.get("source") or "")
    if not sid.startswith("SS-"):
        raise ValueError("a collect action names the signal source it reads (SS-<n>)")
    return {"source": sid}


def handle(factory: Any, a: dict[str, Any], f: dict[str, Any], tools: Any) -> dict[str, Any]:
    """The automation's run: read its source with its owner's rights; the outcome for the automation's history."""
    if not f.get("project"):
        raise ValueError("collect acts on a project, and the firing names none")
    project = factory.project(f["project"])
    owner = a["owner"]
    try:
        out = read(factory, project, a["action"]["source"], person=owner["person"], persona=owner["persona"],
                   via=f"automation {a['id']}")
    except (SignalRefused, KeyError) as exc:
        return {"outcome": "refused", "detail": str(exc)[:300], "refs": {"source": a["action"]["source"]}}
    if out["error"]:
        return {"outcome": "failed", "detail": out["error"][:300], "refs": {"source": a["action"]["source"]}}
    return {"outcome": "done", "detail": f"{out['count']} signals read", "refs": {"source": a["action"]["source"]}}


def register(automations: Any, actions: Any) -> None:
    """Add collect to the automations' allow-list, its field and its handler (idempotent)."""
    automations.ACTIONS.update(ACTION)
    automations._ACTION_FIELDS["collect"] = _fields
    if hasattr(actions, "HANDLERS"):
        actions.HANDLERS["collect"] = handle


__all__ = ["ACTION", "FILE", "READ", "SignalRefused", "connect", "get", "handle", "kept", "read", "register",
           "sources", "stop"]
