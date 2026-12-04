"""Confirming a secret real starts its rotation (FR-HLT2): a change card per file, followed until it is done.

Health's cause for a value that may be a real key told the person to "confirm it real, which starts its rotation", and
nothing started: a mark on Health (kernel/checks/secret_hits.py ``mark``) or on the Assessment
(kernel/assess_precise.py ``_mark_secret``) only kept the mark. Now ``start`` files, per file confirmed real and
unless an open rotation already exists for it, one change through kernel/change.py ``submit``:

    [rotation] Rotate the password or key found in <file> (lines 3, 7): replace it at its provider, take it out of
    the file, remove it from the history

It names the file, the lines and the scanner's rule, never the value. The change is triaged by rule (no model), kept
in the project's ``secret_rotations.json`` ``{file: {card, at, by, persona, via, lines, rules}}`` and recorded once on
the ledger as ``secret_rotation_started``. ``state(project, file)`` is ``open`` until the card is decided and the
latest scan has no hit on those lines, then ``done``; a file never confirmed has none.
"""

from __future__ import annotations

from typing import Any

FILE = "secret_rotations.json"
KIND = "secret_rotation_started"


def _kept(project: Any) -> dict[str, dict[str, Any]]:
    rows = project.read(FILE, {}) or {}
    return {k: v for k, v in rows.items() if isinstance(v, dict)} if isinstance(rows, dict) else {}


def _hits_of(project: Any, rel: str) -> list[dict[str, Any]]:
    from kernel.checks import secret_hits

    return [h for h in secret_hits.read(project)["hits"] if h.get("file") == rel]


def text_for(rel: str, lines: list[int], rules: list[str]) -> str:
    """The change's words: the file, its lines and the rule, never the value."""
    where = f" (line{'s' if len(lines) != 1 else ''} {', '.join(str(n) for n in lines[:8])})" if lines else ""
    rule = f" The scanner's rule: {', '.join(rules[:3])}." if rules else ""
    return (f"[rotation] Rotate the password or key found in {rel}{where}: replace it at its provider, take it out "
            f"of the file, remove it from the history.{rule} Confirmed real on Health or the Assessment; run the "
            "secret scan again once it is gone.")


def _card_open(project: Any, card: str | None) -> bool:
    from kernel.canon import Canon

    if not card:
        return False
    try:
        return Canon(project).get_card(card)["state"] == "open"
    except KeyError:
        return False


def state(project: Any, rel: str) -> str | None:
    """``open`` while the rotation's card waits or the latest scan still has a hit on its lines; ``done`` after;
    None when the file's rotation was never started."""
    row = _kept(project).get(str(rel))
    if row is None:
        return None
    if _card_open(project, row.get("card")):
        return "open"
    lines = set(row.get("lines") or [])
    still = [h for h in _hits_of(project, str(rel)) if not lines or h.get("line") in lines]
    return "open" if still else "done"


def start(project: Any, files: list[str], *, person: str, persona: str, via: str,
          lines: dict[str, list[int]] | None = None) -> list[dict[str, Any]]:
    """One rotation change per file confirmed real, never a second while one is open; ``[{file, card, new}]``."""
    from kernel.change import submit, triage

    out = []
    for rel in [str(f) for f in files if str(f).strip()]:
        now = _kept(project).get(rel)
        if now is not None and state(project, rel) == "open":
            out.append({"file": rel, "card": now.get("card"), "new": False})
            continue
        hits = _hits_of(project, rel)
        given: list[Any] = list((lines or {}).get(rel) or [])
        named: list[Any] = given or [h.get("line") for h in hits]
        nums = sorted({int(str(n)) for n in named if str(n or "").isdigit()})
        rules = sorted({str(h.get("rule")) for h in hits if h.get("rule")})
        card = submit(project, persona=persona, person=person, text=text_for(rel, nums, rules), kind_hint="defect")
        triage(project, card["id"], model=None)
        row = {"card": card["id"], "at": project.factory.clock.stamp(), "by": person, "persona": persona,
               "via": via, "lines": nums, "rules": rules}
        from kernel.store import updating_json

        with updating_json(project.path(FILE), {}) as kept:
            kept[rel] = row
        project.log(KIND, {"file": rel, "card": card["id"], "lines": nums, "rules": rules, "via": via,
                           "person": person, "persona": persona})
        out.append({"file": rel, "card": card["id"], "new": True})
    return out


def listed(project: Any) -> list[dict[str, Any]]:
    """Every rotation started on the project, with its state now, newest first."""
    rows = [{"file": rel, **row, "state": state(project, rel)} for rel, row in _kept(project).items()]
    return sorted(rows, key=lambda r: str(r.get("at") or ""), reverse=True)


def said(started: list[dict[str, Any]]) -> str:
    """'rotation started: C-0007 (app/settings.py)', or the card already open."""
    if not started:
        return ""
    parts = [f"{r['card']} ({r['file']}){'' if r.get('new') else ', already open'}" for r in started]
    return "rotation started: " + "; ".join(parts)


__all__ = ["FILE", "KIND", "listed", "said", "start", "state", "text_for"]
