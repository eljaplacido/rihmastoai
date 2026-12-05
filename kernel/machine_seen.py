"""When each machine last answered, kept for every process (kernel/machine_ssh.py).

Every read over ssh (a project's official copy, a development pull, a deployment's ssh reader, an insight folder)
``mark``s its machine: whether it answered, the verdict and when. ``seen`` gives Settings its "last seen" (``at``,
the last time the machine answered) and ``down`` says a machine did not answer in the last ``DOWN_S`` seconds, so a
read skips it unless a person asked: ten projects on one sleeping laptop cost one timeout, not ten. The record is
``_factory/machine_seen.json``, shared by the cockpit, the automations poller and command-line jobs, which are
separate processes. It names machines only, never an address.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

SEEN = "machine_seen.json"         # _factory: per machine {ok, verdict, tried, at}
DOWN_S = 60                        # a machine that did not answer this recently is not tried again unless asked


def now(factory: Any) -> dt.datetime:
    """The factory's clock, or UTC now without one."""
    clock = getattr(factory, "clock", None)
    return clock.now() if clock is not None else dt.datetime.now(dt.UTC).replace(microsecond=0)


def stamp(at: dt.datetime) -> str:
    return at.isoformat().replace("+00:00", "Z")


def _path(factory: Any, *, create: bool) -> Path | None:
    from kernel.learn import factory_project

    own = factory_project(factory, create=create)
    return own.path(SEEN) if own is not None else None


def mark(factory: Any, name: str, ok: bool, verdict: str) -> None:
    """Record a try of ``name``: whether it answered, its verdict, when; ``at`` is the last time it answered."""
    from kernel.store import updating_json

    path = _path(factory, create=True)
    assert path is not None
    when = stamp(now(factory))
    with updating_json(path, {}) as doc:
        row = doc.get(name) if isinstance(doc.get(name), dict) else {}
        doc[name] = {"ok": bool(ok), "verdict": str(verdict), "tried": when, "at": when if ok else row.get("at")}


def seen(factory: Any, name: str) -> dict[str, Any]:
    """``{ok, verdict, tried, at}`` of the last try of ``name``; {} when it was never tried. Reading creates nothing."""
    from kernel.store import read_json

    path = _path(factory, create=False)
    row = (read_json(path, {}) or {}).get(name) if path is not None else None
    return dict(row) if isinstance(row, dict) else {}


def down(factory: Any, name: str) -> bool:
    """Whether ``name`` did not answer in the last ``DOWN_S`` seconds (a try by any process counts)."""
    row = seen(factory, name)
    if not row or row.get("ok"):
        return False
    try:
        tried = dt.datetime.fromisoformat(str(row.get("tried")).replace("Z", "+00:00"))
    except ValueError:
        return False
    return (now(factory) - tried).total_seconds() < DOWN_S
