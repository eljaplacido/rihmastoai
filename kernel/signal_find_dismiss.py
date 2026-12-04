"""Not here: a person says a find is not where a project's users talk (FR-SIG1-AC-12).

Rihma proposes each place it finds until it is collected, so a wrong find (an old reports file, a sample) would be
proposed forever. A person dismisses it with why, signed: it is kept in the project's ``signal_sources.json``
(``dismissed``: who, persona, when, why), logged ``signal_find_dismissed`` in its ledger, read ``dismissed`` by the
Square (kernel/signal_found.py), never proposed again, and Rihma's Start here step stops asking about it. Connecting
it later undoes the mark (kernel/signal_sources.py ``connect``).

``look_again`` is the read behind Look again: the finds now, fresh, with what is new and what is gone since the
look before it, in this cockpit's memory: a read writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import signal_found as sf
from kernel import signal_sources as ss
from kernel.store import updating_json


def dismissed(project: Any) -> dict[str, Any]:
    return dict(ss._book(project).get("dismissed") or {})


def dismiss_find(factory: Any, project: Any, key: str, *, person: str, persona: str, reason: str) -> dict[str, Any]:
    """Mark a find not where users talk, signed; refused for an unknown find, one collected, or no reason."""
    ss._signer(person, persona)
    if project.meta.get("archived"):
        raise ss.SignalRefused(f"{project.pid} is archived: it is read-only until a person restores it")
    why = str(reason or "").strip()[:300]
    if not why:
        raise ss.SignalRefused("say why it is not where users talk: the mark is kept with your name")
    f = sf.find(factory, project, str(key or ""))
    if f is None:
        raise KeyError(f"Rihma finds nothing called {key!r} on {project.pid}")
    if f["state"] in ("connected", "built_in"):
        raise ss.SignalRefused(f"{f['label']} is {'collected' if f['state'] == 'connected' else 'kept by Rihmasto'}: "
                               "stop it instead")
    mark = {"by": person.strip(), "persona": persona, "at": factory.clock.stamp(), "why": why, "label": f["label"]}
    with updating_json(project.path(ss.FILE), {"n": 0, "sources": []}) as book:
        book.setdefault("dismissed", {})[f["key"]] = mark
    ss._forget(project)
    project.log("signal_find_dismissed", {"key": f["key"], "label": f["label"], "why": why, "person": person.strip(),
                                          "persona": persona})
    return {"key": f["key"], "label": f["label"], "dismissed": mark}


_LAST: dict[tuple[str, str], set[str]] = {}


def look_again(factory: Any, project: Any) -> dict[str, Any]:
    """The project's finds looked at afresh, with what is new and what is gone since the last look."""
    key = (str(factory.home), project.pid)
    before = _LAST.get(key)
    if before is None:
        before = {f["key"] for f in sf.detect(factory, project)["finds"]}
    det = sf.detect(factory, project, fresh=True)
    now = {f["key"] for f in det["finds"]}
    _LAST[key] = now
    new = [f for f in det["finds"] if f["key"] in now - before]
    return det | {"since": {"new": sorted(now - before), "gone": sorted(before - now),
                            "new_finds": [{k: f.get(k) for k in ("key", "label", "family", "how", "said", "state")}
                                          for f in new]}}


__all__ = ["dismiss_find", "dismissed", "look_again"]
