"""Every open theme made a change in one signed batch, and new signals joining the change made from their theme
(FR-SGA1).

kernel/signal_themes.py ``to_change`` makes one change from one theme and names the signals it covers then. Two gaps
were left: a person with ten open themes pressed ten buttons, and a signal that arrived after its theme's change was
made never joined it. Here:

- ``to_changes``: one change per open theme that has none open (each through ``to_change``, so each is the same
  signed change, triaged by rule); a theme that cannot be made a change is skipped with why, never failing the batch;
  one ``signal_themes_changed_all`` in the ledger with the counts;
- ``join_open``: for each theme whose change is still open, the signals left to act on that the change does not name
  yet are added to the card's ``signals`` (up to ``MAX_REFS``) and to the change's refs, with when and how they
  joined (``joined``), logged as ``signal_joined_change``. A decided or closed change never takes new signals: they
  show on the theme as left to act on, as before. kernel/signal_sources.py ``read`` calls it after each read.
"""

from __future__ import annotations

from typing import Any

from kernel import signal_sources as ss
from kernel import signal_themes as st
from kernel.store import updating_json


def _wanted(themes: list[dict[str, Any]], keys: list[str] | None) -> list[str]:
    """The themes to make changes from: the ones named, else every theme left to act on with no open change."""
    if keys:
        return [str(k) for k in keys]
    return [t["key"] for t in themes if t["undecided"] and not (t["change"] and t["change"]["state"] == "open")]


def to_changes(factory: Any, project: Any, *, person: str, persona: str,
               keys: list[str] | None = None) -> dict[str, Any]:
    """One change per open theme with no open change (or per theme named), signed once: what was made and what was
    skipped, with why."""
    ss._signer(person, persona)
    themes = st.themes(project, factory.clock.stamp())
    made, skipped = [], []
    for key in _wanted(themes, keys):
        try:
            out = st.to_change(factory, project, key, person=person, persona=persona)
        except ss.SignalRefused as exc:
            skipped.append({"theme": key, "why": str(exc)})
            continue
        made.append({"card": out["card"], "theme": key, "label": out["label"], "signals": out["signals"]})
    project.log("signal_themes_changed_all", {"made": len(made), "skipped": len(skipped),
                                              "cards": [m["card"] for m in made], "person": person.strip(),
                                              "persona": persona})
    return {"made": made, "skipped": skipped}


def _new_refs(t: dict[str, Any], recs: dict[str, dict[str, Any]], named: set[str]) -> list[str]:
    return [ref for ref in t["refs"] if ref not in named and ref in recs and st.undecided(recs[ref])]


def join_open(factory: Any, project: Any, *, person: str, persona: str, via: str) -> list[dict[str, Any]]:
    """Signals left to act on join the open change made from their theme; what joined, per change."""
    from kernel.canon import Canon

    recs = {r["ref"]: r for r in st.records(project)}
    made = st.store(project)["changes"]
    out = []
    for t in st.themes(project, factory.clock.stamp(), list(recs.values())):
        c = t["change"]
        if not c or c["state"] != "open" or t["key"] not in made:
            continue
        new = _new_refs(t, recs, set(made[t["key"]].get("refs") or []))
        if new:
            out.append(_join(factory, project, Canon(project), t, new, via))
    for j in out:
        project.log("signal_joined_change", j | {"via": via, "person": person.strip(), "persona": persona})
    return out


def _join(factory: Any, project: Any, canon: Any, t: dict[str, Any], new: list[str], via: str) -> dict[str, Any]:
    now = factory.clock.stamp()
    card = t["change"]["card"]
    with canon.edit_card(card) as c:
        have = list(c["payload"].get("signals") or [])
        c["payload"]["signals"] = (have + [r for r in new if r not in have])[:st.MAX_REFS]
    with updating_json(project.path(st.FILE), {"changes": {}, "noise": {}}) as doc:
        ch = doc["changes"][t["key"]]
        ch["refs"] = (list(ch.get("refs") or []) + new)[:st.MAX_REFS]
        ch["joined"] = list(ch.get("joined") or []) + [{"ref": r, "at": now, "via": via} for r in new]
    return {"card": card, "theme": t["key"], "label": t["label"], "refs": new}


__all__ = ["join_open", "to_changes"]
