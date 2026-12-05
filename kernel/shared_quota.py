"""Leases and quotas shared across factory homes on one machine or GPU box (FR-QTA1, "reef").

Off by default: with no shared quota folder nothing changes, and one home runs as before. The folder is named by
``RIHMA_SHARED_QUOTA``, else by the platform's setting (``capacity.json`` ``shared_quota``, set by IT). It holds:

- ``quota.json``: the slots per resource (``{"resources": {"gpu-box": {"slots": 2}}}``), set by IT, signed and
  recorded (``shared_quota_set`` in the factory's ledger);
- ``leases/<home-id>.json``: what one home holds (each holder since when, its last heartbeat) and its yield, written
  under the folder's exclusive lock (kernel/filelock.py). A home's id is a hash of its folder, never its name.

``acquire`` grants a slot when the resource has one free and the home is within its fair share: the slots split by
each asking home's yield (kernel/yield_sched.py) when every one has a yield, else equally, with a floor of one slot
each so no home starves. A lease whose heartbeat is older than ``TTL_S`` is expired and its slot freed.
``held(holder)`` wraps a lane lease (kernel/lanes.py) in a slot of ``RIHMA_SHARED_RESOURCE`` (default ``gpu-box``):
the folder is the environment's or IT's platform setting of the home the environment names, the home asks with its
yield (the median verified progress per unit spent, kernel/yield_sched.py), and a heartbeat every ``BEAT_S`` keeps the
slot while the lane works, however long that is.
``view`` is what the capacity panel reads: who holds what, since when. Reading writes nothing.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kernel.filelock import LockHeld, locked

ENV = "RIHMA_SHARED_QUOTA"
RESOURCE_ENV = "RIHMA_SHARED_RESOURCE"
DEFAULT_RESOURCE = "gpu-box"
TTL_S = 600.0
BEAT_S = TTL_S / 3
MAX_SLOTS = 64


class QuotaFull(LockHeld):
    """No slot is free for this home now: the resource is full, or this home holds its fair share."""


class QuotaRefused(ValueError):
    """A quota setting the rules refuse: no person, a persona that may not, a bad resource or count."""


def home_id(home: str | Path) -> str:
    """A home's id in the shared folder: a hash of its resolved folder, so no name of it is written there."""
    return "home-" + hashlib.sha256(str(Path(home).resolve()).encode("utf-8")).hexdigest()[:12]


def folder(factory: Any = None) -> Path | None:
    """The shared quota folder: the environment's, else the platform's setting; None when not configured."""
    if os.environ.get(ENV):
        return Path(os.environ[ENV])
    if factory is None:
        return None
    from kernel.yield_sched import FILE, _store

    store = _store(factory)
    doc = (store.read(FILE, {}) if store is not None else {}) or {}
    return Path(doc["shared_quota"]) if doc.get("shared_quota") else None


def _read(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(path: Path, doc: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def slots(root: Path, resource: str) -> int:
    got = (_read(root / "quota.json", {}).get("resources") or {}).get(resource) or {}
    return int(got.get("slots") or 0)


def _leases(root: Path, now: float) -> dict[str, dict[str, Any]]:
    """Every home's lease file, its expired holders dropped."""
    out = {}
    for f in sorted((root / "leases").glob("*.json")):
        doc = _read(f, {})
        if isinstance(doc, dict):
            doc["held"] = [h for h in doc.get("held") or [] if now - float(h.get("beat") or 0) <= TTL_S]
            out[f.stem] = doc
    return out


def shares(total: int, asking: dict[str, float | None]) -> dict[str, int]:
    """The fair split of ``total`` slots among the homes asking: by yield when every one has a yield, else equal;
    at least one slot each (the starvation floor), with largest-remainder so no slot is wasted."""
    if not asking:
        return {}
    ys = list(asking.values())
    use_y = all(v is not None and v > 0 for v in ys)
    weights = {h: float(y) if (use_y and y is not None) else 1.0 for h, y in asking.items()}
    whole = sum(weights.values()) or 1.0
    exact = {h: total * w / whole for h, w in weights.items()}
    out = {h: max(1, int(q)) for h, q in exact.items()}
    keys = sorted(out)
    while sum(out.values()) > total:
        cut = [h for h in keys if out[h] > 1]
        if not cut:
            break
        out[min(cut, key=lambda h: (exact[h] - out[h], weights[h]))] -= 1
    while sum(out.values()) < total:
        out[max(keys, key=lambda h: (exact[h] - out[h], weights[h]))] += 1
    return out


def _asks(lease: dict[str, Any], resource: str, now: float) -> bool:
    """Whether a home holds or lately asked for ``resource``: it counts in the fair split."""
    if any(x.get("resource") == resource for x in lease["held"]):
        return True
    return now - float((lease.get("want") or {}).get(resource) or 0) <= TTL_S


def acquire(root: Path, home: str, holder: str, *, resource: str = DEFAULT_RESOURCE,
            yield_: float | None = None) -> dict[str, Any]:
    """Take one slot of ``resource`` for ``holder`` of ``home``; QuotaFull when none is free for this home."""
    now = time.time()
    with locked(root / "quota.lock"):
        total = slots(root, resource)
        if total <= 0:
            return {"granted": True, "resource": resource, "unlimited": True}
        leases = _leases(root, now)
        mine = leases.setdefault(home, {"home": home, "held": []})
        mine["yield"] = yield_
        on = {h: d for h, d in leases.items() if h == home or _asks(d, resource, now)}
        share = shares(total, {h: d.get("yield") for h, d in on.items()}).get(home, 1)
        taken = sum(1 for d in leases.values() for x in d["held"] if x.get("resource") == resource)
        have = sum(1 for x in mine["held"] if x.get("resource") == resource)
        if have >= share or taken >= total:
            mine.setdefault("want", {})[resource] = now  # asking: counted in the split while it waits
            _write(root / "leases" / f"{home}.json", mine)
            raise QuotaFull(f"the shared {resource} has no slot for this home now: it holds {have} of its fair share "
                            f"of {share}, and {taken} of {total} slots are taken")
        (mine.get("want") or {}).pop(resource, None)
        mine["held"].append({"holder": holder, "resource": resource, "since": now, "beat": now})
        _write(root / "leases" / f"{home}.json", mine)
    return {"granted": True, "resource": resource, "share": share, "slots": total}


def release(root: Path, home: str, holder: str) -> None:
    with locked(root / "quota.lock"):
        path = root / "leases" / f"{home}.json"
        doc = _read(path, {})
        if isinstance(doc, dict) and doc.get("held"):
            dropped = {h.get("resource") for h in doc["held"] if h.get("holder") == holder}
            doc["held"] = [h for h in doc["held"] if h.get("holder") != holder]
            still = {h.get("resource") for h in doc["held"]}
            for res in dropped - still:
                (doc.get("want") or {}).pop(res, None)
            _write(path, doc)


def heartbeat(root: Path, home: str, holder: str) -> None:
    with locked(root / "quota.lock"):
        path = root / "leases" / f"{home}.json"
        doc = _read(path, {})
        for h in doc.get("held") or []:
            if h.get("holder") == holder:
                h["beat"] = time.time()
        if doc:
            _write(path, doc)


def _home() -> Any:
    """The factory of the home the environment names, or None."""
    from kernel.store import Factory, home_from_env

    try:
        return Factory(home_from_env()) if home_from_env() else None
    except (OSError, ValueError):
        return None


def _home_yield(factory: Any) -> float | None:
    """The home's yield for the fair split: the median verified progress per unit spent; None when not measured."""
    from kernel import yield_sched

    try:
        return yield_sched.read(factory)["pool"].get("yield") if factory is not None else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _beating(root: Path, home: str, holder: str, stop: threading.Event) -> None:
    while not stop.wait(BEAT_S):
        with contextlib.suppress(OSError, LockHeld):      # a busy or unreadable folder: try again at the next beat
            heartbeat(root, home, holder)


@contextlib.contextmanager
def held(holder: str) -> Iterator[None]:
    """A slot of the shared resource around a lane lease, heartbeated while held; nothing at all when no shared
    folder is configured (neither the environment nor IT's platform setting)."""
    factory = _home()
    root = folder(factory)
    if root is None:
        yield
        return
    home = home_id(factory.home if factory is not None else os.environ.get("GF_LANES") or Path.home())
    acquire(root, home, holder, resource=os.environ.get(RESOURCE_ENV) or DEFAULT_RESOURCE, yield_=_home_yield(factory))
    stop = threading.Event()
    beat = threading.Thread(target=_beating, args=(root, home, holder, stop), name=f"quota-beat-{holder}", daemon=True)
    beat.start()
    try:
        yield
    finally:
        stop.set()
        beat.join(timeout=5)
        release(root, home, holder)


def lease_with(try_local: Any, holder: str, deadline: float, poll: float) -> tuple[Any, Any, Any]:
    """Acquire a local lane lock and (when configured) a shared quota slot, retrying until ``deadline``
    without holding the local lane lock while waiting for a shared slot."""
    while True:
        path, lock = try_local()
        if path is not None:
            cm = held(holder)
            try:
                cm.__enter__()
                return path, lock, cm
            except BaseException as exc:
                lock.__exit__(None, None, None)
                if not isinstance(exc, QuotaFull) or time.monotonic() >= deadline:
                    raise
        elif time.monotonic() >= deadline:
            return None, None, None
        time.sleep(min(poll, max(0.0, deadline - time.monotonic())))


def view(factory: Any) -> dict[str, Any]:
    """What the capacity panel shows: whether a shared folder is set and where from, each resource's slots and who
    holds what since when (this home marked); not configured is said, never 0."""
    root = folder(factory)
    if root is None:
        return {"configured": False, "said": "No shared quota: this home's lanes are its own. IT sets a shared "
                "folder (RIHMA_SHARED_QUOTA, or Set the shared quota) so two homes share one GPU box fairly.",
                "resources": []}
    me = home_id(factory.home)
    now = time.time()
    leases = _leases(root, now)
    res = _read(root / "quota.json", {}).get("resources") or {}
    rows = []
    for name, spec in sorted(res.items()):
        holders = [{"home": h, "mine": h == me, "holder": x.get("holder"), "since": x.get("since"),
                    "for_s": round(now - float(x.get("since") or now))}
                   for h, d in leases.items() for x in d["held"] if x.get("resource") == name]
        rows.append({"resource": name, "slots": int(spec.get("slots") or 0), "taken": len(holders),
                     "holders": holders})
    where = "the environment (RIHMA_SHARED_QUOTA)" if os.environ.get(ENV) else "IT's platform setting"
    return {"configured": True, "folder": str(root), "from": where, "home": me, "resources": rows,
            "homes": sorted(leases), "said": f"Shared with {max(1, len(leases))} home(s), set by {where}."}


def _target_root(factory: Any, shared: str | None) -> Path:
    """Resolve and validate the shared quota folder before mutating any state."""
    env_root = os.environ.get(ENV)
    if shared:
        root = Path(shared).expanduser().resolve()
        if env_root and Path(env_root).expanduser().resolve() != root:
            raise QuotaRefused(f"{ENV} is set to {env_root}; unset it to change the shared folder, "
                               "or omit shared to update that folder")
    else:
        found = folder(factory)
        if found is None:
            raise QuotaRefused("no shared quota folder: name one (shared) or set RIHMA_SHARED_QUOTA")
        root = found
    if root.exists() and not root.is_dir():
        raise QuotaRefused(f"shared quota folder is not a directory: {root}")
    root.mkdir(parents=True, exist_ok=True)
    return root


def set_quota(factory: Any, resource: str, count: int, *, person: str, persona: str,
              shared: str | None = None) -> dict[str, Any]:
    """IT sets a resource's slots (and the shared folder, platform-wide, when named); signed and recorded."""
    import re

    from kernel import teams
    from kernel.people import is_person
    from kernel.yield_sched import FILE, SETTERS, _store

    if not is_person(person):
        raise QuotaRefused(f"{person!r} is not a person: a quota is set by a named person")
    if persona not in SETTERS and not teams.is_solo(factory):
        raise QuotaRefused(f"a shared quota is set by IT, not {persona}")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,40}", str(resource or "")):
        raise QuotaRefused("a resource is a short lower-case name, such as gpu-box")
    if not 0 <= int(count) <= MAX_SLOTS:
        raise QuotaRefused(f"slots are 0 (no limit) to {MAX_SLOTS}")
    root = _target_root(factory, shared)
    with locked(root / "quota.lock"):
        q = _read(root / "quota.json", {}) or {}
        q.setdefault("resources", {})[resource] = {"slots": int(count)}
        q["updated"] = factory.clock.stamp()
        _write(root / "quota.json", q)
    store = _store(factory, create=True)
    if shared:
        doc = store.read(FILE, {}) or {}
        doc["shared_quota"] = str(root)
        store.write(FILE, doc)
    store.log("shared_quota_set", {"resource": resource, "slots": int(count), "home": home_id(factory.home),
                                   "person": person, "persona": persona})
    return {"quota": view(factory), "said": f"{resource}: {count} slot(s) shared, signed by {person}."}


__all__ = ["ENV", "QuotaFull", "QuotaRefused", "acquire", "folder", "heartbeat", "held", "home_id", "lease_with",
           "release", "set_quota", "shares", "slots", "view"]
