"""Move a signal to the project it is about (FR-SIG1-AC-14).

A source connected on one project sometimes carries a report about another (a shared tracker, one feedback chat for
two games). A person moves it, with why, signed:

- a **collected** signal (``SS-<n>:<id>``, ``tryit:C-<n>``, ``held:S-<n>``): the origin's ``signal_moves.json`` keeps
  ``out[ref]`` (to, who, persona, why, when) and the target's keeps ``in['<origin>/<ref>']`` with the record as it
  was kept (already masked); ``signal_moved`` is logged in both ledgers. From then on the origin's Square leaves it
  out and the target's counts it (``moved:<origin>/<ref>``, said "moved from <origin>" on its trace), its themes,
  volume and flow included (kernel/signal_themes.py ``records`` calls ``applied``);
- a **held** need not triaged yet (``S-<n>``, new or a concept): its project is named on it (kernel/signals.py
  ``mark``, verdict ``project``), so its triage routes there;
- a held need routed already is refused with its change (decide it there, or mark it noise).

Refused: the same project, a target archived or not here, Rihmasto's own feedback (it is about Rihmasto), a signal
moved in already (move it from its origin), and an empty why.
"""

from __future__ import annotations

from typing import Any

from kernel import signal_sources as ss
from kernel.status_chat import _title
from kernel.store import updating_json

FILE = "signal_moves.json"
KEEP = ("id", "text", "kind", "area", "who", "voice", "at", "status", "fixed_commit", "url", "path", "line",
        "recurs_of", "family", "label", "card")


def store(project: Any) -> dict[str, Any]:
    return {"out": {}, "in": {}} | (project.read(FILE, None) or {})



def _target(factory: Any, project: Any, to: str) -> Any:
    target = factory.project(str(to or ""))   # KeyError: no such project
    if project is not None and target.pid == project.pid:
        raise ss.SignalRefused(f"it is on {_title(project)} already: name another project")
    if target.pid.startswith("_"):
        raise ss.SignalRefused("Rihmasto's own records take no signals: name a project")
    if target.meta.get("archived"):
        raise ss.SignalRefused(f"{_title(target)} is archived: it is read-only until a person restores it")
    return target


def _held(factory: Any, sid: str, target: Any, person: str, persona: str, why: str) -> dict[str, Any]:
    """A held need: named for the target when it waits for its triage, else refused with where it went."""
    from kernel import signals

    s = next((x for x in signals.signals(factory) if x["id"] == sid), None)
    if s is None:
        raise KeyError(sid)
    to = s.get("routed_to") or {}
    if s["state"] == "routed" and to.get("card"):
        raise ss.SignalRefused(f"it is change {to['card']} on {to.get('project')} already: decide it there, or mark "
                               f"it noise (#/p/{to.get('project')}/changes)")
    if s["state"] not in ("new", "concept"):
        raise ss.SignalRefused(f"{sid} is {s['state']} already: nothing waits to be routed")
    if s.get("project") == target.pid:
        raise ss.SignalRefused(f"it is on {_title(target)} already: name another project")
    out = signals.mark(factory, sid, verdict="project", person=person, persona=persona, reason=why,
                       project=target.pid)
    return {"signal": sid, "to": target.pid, "title": _title(target), "held": out}


def move_held(factory: Any, sid: str, *, to: str, person: str, persona: str, why: str = "") -> dict[str, Any]:
    """A need held on the Square said about the project ``to``: refused when routed already or the target is
    archived; signed."""
    ss._signer(person, persona)
    target = _target(factory, None, to)
    return _held(factory, str(sid or "").split(":", 1)[-1], target, person, persona, str(why or "").strip()[:300])


def move(factory: Any, project: Any, ref: str, *, to: str, person: str, persona: str, why: str) -> dict[str, Any]:
    """Move one signal of ``project`` to the project ``to``, signed (see the module's docstring)."""
    from kernel import signal_themes as st

    ss._signer(person, persona)
    if project.meta.get("archived"):
        raise ss.SignalRefused(f"{project.pid} is archived: it is read-only until a person restores it")
    said = str(why or "").strip()[:300]
    if not said:
        raise ss.SignalRefused("say why it is about the other project: the move is kept with your name")
    target = _target(factory, project, to)
    ref = str(ref or "").strip()
    if ref.startswith(("S-", "held:S-")):   # a need held on the Square: its triage routes it (signals.mark)
        return _held(factory, ref.split(":", 1)[-1], target, person, persona, said)
    if ref.startswith("moved:"):
        raise ss.SignalRefused(f"{ref} was moved here from another project: move it from there")
    rec = next((r for r in st.records(project, with_noise=True) if r["ref"] == ref), None)
    if rec is None:
        raise KeyError(f"no signal {ref} on {project.pid}")
    if rec.get("family") == "rihmasto":
        raise ss.SignalRefused("a report about Rihmasto itself stays on Rihmasto's own project")
    now = factory.clock.stamp()
    mark = {"by": person.strip(), "persona": persona, "why": said, "at": now}
    with updating_json(project.path(FILE), {"out": {}, "in": {}}) as doc:
        doc["out"][ref] = {"to": target.pid} | mark
    with updating_json(target.path(FILE), {"out": {}, "in": {}}) as doc:
        doc["in"][f"{project.pid}/{ref}"] = {"from": project.pid, "from_title": _title(project), "ref": ref,
                                              "record": {k: rec.get(k) for k in KEEP}} | mark
    payload = {"signal": ref, "from": project.pid, "to": target.pid, "why": said, "person": person.strip(),
               "persona": persona}
    project.log("signal_moved", payload)
    target.log("signal_moved", payload)
    return {"signal": ref, "to": target.pid, "title": _title(target), "moved": f"moved:{project.pid}/{ref}"}


def applied(project: Any, recs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The project's records with those moved away left out and those moved here added."""
    doc = store(project)
    out = [r for r in recs if r["ref"] not in doc["out"]]
    for key, m in doc["in"].items():
        r = dict(m.get("record") or {})
        out.append(r | {"ref": f"moved:{key}", "source": "moved", "family": r.get("family") or "people",
                        "stopped": False, "label": f"moved from {m.get('from_title') or m.get('from')}",
                        "moved": {k: m.get(k) for k in ("from", "from_title", "ref", "by", "persona", "why", "at")}})
    return out


__all__ = ["FILE", "applied", "move", "move_held", "store"]
