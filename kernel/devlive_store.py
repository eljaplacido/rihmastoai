"""The bounded working buffer of development events, per machine (FR-DEV3, FR-DEV4).

Rihmasto is the record of decisions and evidence, not telemetry (D-0017, D-0023), so development events never go in
the ledger. They are kept here, in ``_factory/devlive/events/<machine>.jsonl``: at most ``KEEP_EVENTS`` per machine
and none older than ``KEEP_DAYS``, deduplicated by id, written under the file's lock so two writers at once (a
relay's post and a pull) neither lose nor double an event. Records are normalised and redacted before they come
here (kernel/devlive_contract.py): no token, no address, no prompt beyond 140 redacted characters.

The only act recorded is a person's: ``forget`` empties a machine's buffer, signed, with its counts.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time
from pathlib import Path
from typing import Any

from kernel import machines
from kernel.store import lock_path, records_lock, write_text

DIR = "devlive"
KEEP_EVENTS = 5000
KEEP_DAYS = 7
SOURCES = ("here", "ssh", "relay", "otlp", "mcp", "import")
FORGOTTEN = "dev_reading_forgotten"


class StoreRefused(ValueError):
    """A machine name or a write the buffer does not take."""


def own(factory: Any, create: bool) -> Any:
    """Rihmasto's own project, where the development reading's settings and records are kept."""
    from kernel.learn import factory_project

    return factory_project(factory, create=create)


def _name(machine: str) -> str:
    name = str(machine or "").strip().lower()
    if not machines.NAME.match(name):
        raise StoreRefused(f"{machine!r} is not a machine name")
    return name


def path(factory: Any, machine: str, *, create: bool = False) -> Path | None:
    home_p = own(factory, create)
    return home_p.path(DIR, "events", f"{_name(machine)}.jsonl") if home_p is not None else None


def _load(p: Path | None) -> list[dict[str, Any]]:
    if p is None or not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and rec.get("id"):
            out.append(rec)
    return out


def _cut(records: list[dict[str, Any]], now: float) -> list[dict[str, Any]]:
    """The newest ``KEEP_EVENTS`` within ``KEEP_DAYS``, oldest first."""
    since = dt.datetime.fromtimestamp(now - KEEP_DAYS * 86400, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    kept = sorted((r for r in records if str(r.get("at") or "") >= since), key=lambda r: str(r.get("at") or ""))
    return kept[-KEEP_EVENTS:]


def _lines(records: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records)


def _clear_sessions() -> None:
    from kernel import agent_sessions

    agent_sessions.clear_cache()


def add(factory: Any, machine: str, records: list[dict[str, Any]], *, now: float) -> dict[str, int]:
    """Keep ``records`` for ``machine``: ``{"accepted", "duplicates"}``. A repeated id is a duplicate."""
    p = path(factory, machine, create=True)
    assert p is not None
    p.parent.mkdir(parents=True, exist_ok=True)
    with records_lock(lock_path(p)):
        have = _load(p)
        ids = {r["id"] for r in have}
        fresh = []
        for rec in records:
            if rec["id"] not in ids:
                ids.add(rec["id"])
                fresh.append(rec)
        if fresh:
            every = have + fresh
            if len(every) > KEEP_EVENTS * 1.2 or (have and _cut(have[:1], now) == []):
                write_text(p, _lines(_cut(every, now)))
            else:
                with p.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(_lines(fresh))
    if fresh:
        _clear_sessions()
    return {"accepted": len(fresh), "duplicates": len(records) - len(fresh)}


def read(factory: Any, machine: str, *, since: str | None = None, now: float | None = None) -> list[dict[str, Any]]:
    """A machine's events, oldest first (within ``KEEP_DAYS`` and the cap), those after ``since`` only."""
    try:
        got = _load(path(factory, machine))
    except StoreRefused:
        return []
    kept = _cut(got, now if now is not None else time.time())
    return [r for r in kept if not since or str(r.get("at") or "") > since]


def stat(factory: Any, machine: str) -> tuple[float, int] | None:
    """The buffer file's (modification time, size), for caches; None when there is none."""
    try:
        p = path(factory, machine)
        st = os.stat(p) if p is not None else None
    except (StoreRefused, OSError):
        return None
    return (st.st_mtime, st.st_size) if st else None


def machines_with_data(factory: Any) -> list[str]:
    home_p = own(factory, False)
    folder = home_p.path(DIR, "events") if home_p is not None else None
    if folder is None or not folder.is_dir():
        return []
    return sorted(p.stem for p in folder.glob("*.jsonl") if machines.NAME.match(p.stem) and p.stat().st_size)


def last_at(factory: Any, machine: str) -> dict[str, str]:
    """The newest event's time per source (ssh, relay, otlp, mcp, import)."""
    out: dict[str, str] = {}
    for r in read(factory, machine):
        src, at = str(r.get("source") or "import"), str(r.get("received") or r.get("at") or "")
        if at > out.get(src, ""):
            out[src] = at
    return out


def forget(factory: Any, machine: str, *, person: str, persona: str) -> dict[str, Any]:
    """Empty a machine's buffer: the developer's or IT's alone (a team: IT's), signed, recorded with its count."""
    from kernel.canon import DecisionRefused
    from kernel.people import is_person

    name = _name(machine)
    if not is_person(person):
        raise DecisionRefused("forgetting a machine's reading is signed by a named person")
    allowed = machines.editors(factory)
    if persona not in allowed:
        raise DecisionRefused(f"a machine's reading is forgotten by {' or '.join(allowed)}, not {persona}")
    p = path(factory, name, create=True)
    assert p is not None
    n = 0
    if p.exists():
        with records_lock(lock_path(p)):
            n = len(_load(p))
            p.unlink()
    own(factory, True).log(FORGOTTEN, {"machine": name, "events": n, "person": person, "persona": persona})
    _clear_sessions()
    return {"machine": name, "events": n, "said": f"{n} development event{'s' if n != 1 else ''} of {name} "
                                                  "forgotten."}


__all__ = ["KEEP_DAYS", "KEEP_EVENTS", "StoreRefused", "add", "forget", "last_at", "machines_with_data", "path",
           "read", "stat"]
