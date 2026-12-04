"""A tester's verdict on a fix, per build (FR-SGA1): it works now, or it is still broken.

Try it (kernel/signal_try.py) lists, per build, what people reported that was fixed in it. A tester tries each and
says, signed:

- ``confirm``: it works in this build: kept in the project's ``try_verdicts.json`` (Rihmasto's own records, never the
  project's folder) as ``confirmed``, ``try_fix_confirmed`` in the ledger;
- ``reopen``: it is still broken in this build, in their words: a new end-user change is filed (``change.submit``,
  ``[reopens <ref> in <build>] <words>``, its payload naming the report and the build) and triaged by rule, the
  verdict kept as ``reopened`` with that change, ``try_fix_reopened`` in the ledger.

Only an item that was fixed in that build takes a verdict, and a reopen needs the tester's words. ``verdicts`` and
``latest_by_ref`` are what Try it, the loop's Told step (kernel/signal_marks.py) and Ask Rihma read.
"""

from __future__ import annotations

from typing import Any

from kernel import signal_sources as ss
from kernel.store import updating_json

FILE = "try_verdicts.json"
VERDICTS = ("confirmed", "reopened")


def verdicts(project: Any) -> list[dict[str, Any]]:
    """Every verdict on the project, oldest first."""
    return list((project.read(FILE, None) or {}).get("verdicts") or [])


def latest_by_ref(project: Any) -> dict[str, dict[str, Any]]:
    """The newest verdict per report."""
    out: dict[str, dict[str, Any]] = {}
    for v in verdicts(project):
        out[v["ref"]] = v
    return out


def latest(project: Any, ref: str, build: str) -> dict[str, Any] | None:
    """The newest verdict on a report in one build."""
    return next((v for v in reversed(verdicts(project)) if v["ref"] == ref and v.get("build") == build), None)


def fixed_here(factory: Any, project: Any, ref: str, build: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """The build and the report fixed in it; refused when the report was not fixed in that build."""
    from kernel import signal_try

    v = signal_try.view(factory, project, build)
    if v["build"]["id"] != build:
        raise ss.SignalRefused(f"no build {build!r} on {project.pid}: try one of "
                               f"{', '.join(b['id'] for b in v['builds']) or 'none yet'}")
    row = next((i for g in v["test_this"] for i in g["items"] if i["ref"] == ref), None)
    if row is None:
        raise ss.SignalRefused(f"{ref} was not fixed in {v['build']['label']}: only what was fixed in this build "
                               "is confirmed or reopened here")
    return v["build"], row


def _keep(factory: Any, project: Any, row: dict[str, Any]) -> dict[str, Any]:
    row = row | {"at": factory.clock.stamp()}
    with updating_json(project.path(FILE), {"verdicts": []}) as doc:
        doc.setdefault("verdicts", []).append(row)
    return row


def confirm(factory: Any, project: Any, ref: str, *, build: str, person: str, persona: str) -> dict[str, Any]:
    """The fix works in this build, signed."""
    ss._signer(person, persona)
    b, _ = fixed_here(factory, project, ref, build)
    row = _keep(factory, project, {"ref": ref, "build": b["id"], "build_label": b["label"], "verdict": "confirmed",
                                   "by": person.strip(), "persona": persona})
    project.log("try_fix_confirmed", {"signal": ref, "build": b["id"], "person": person.strip(), "persona": persona})
    return row


def reopen(factory: Any, project: Any, ref: str, *, build: str, person: str, persona: str,
           words: str) -> dict[str, Any]:
    """It is still broken in this build: a new end-user change in the tester's words, signed."""
    from kernel.canon import Canon
    from kernel.change import submit, triage

    ss._signer(person, persona)
    said = " ".join(str(words or "").split())[:1000]
    if not said:
        raise ss.SignalRefused("say what still happens: the change is filed in your words")
    b, _ = fixed_here(factory, project, ref, build)
    card = submit(project, persona=persona, person=person.strip(), text=f"[reopens {ref} in {b['id']}] {said}")
    with Canon(project).edit_card(card["id"]) as c:
        c["payload"].update(source="end_user", reopens=ref, build=b["id"], person=person.strip())
    triage(project, card["id"], model=None)
    row = _keep(factory, project, {"ref": ref, "build": b["id"], "build_label": b["label"], "verdict": "reopened",
                                   "card": card["id"], "words": said, "by": person.strip(), "persona": persona})
    project.log("try_fix_reopened", {"signal": ref, "build": b["id"], "card": card["id"], "person": person.strip(),
                                     "persona": persona})
    return row


__all__ = ["FILE", "VERDICTS", "confirm", "fixed_here", "latest", "latest_by_ref", "reopen", "verdicts"]
