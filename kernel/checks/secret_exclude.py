"""Paths a person left out of a check's scan, each with who and why, shown and revocable (FR-HLT2).

Before this, the secret scan took a raw ``exclude`` setting only when it was enabled (IT, under Advanced): nothing
said who left a path out or why, it could not be taken back, and Health did not say what the scan no longer read.
Here a path (a file, a folder as ``dir/**`` or a glob) is left out by a person in a persona that judges secrets
(kernel/assess_precise.py ``MARKERS``: a developer, IT, compliance, operations or a product owner) with a reason of
a few words, signed and in the ledger; it is kept in ``checks/secret_excludes.json`` with ``by``, ``persona``,
``why``, ``at`` and ``state`` (``active`` or ``revoked``, with who revoked it and why). The next scan reads
``paths`` and names each exclusion in its evidence (``evidence``), so nothing is hidden silently.

Refused: an empty path, the whole tree (``/``, ``.``, ``*``, ``**``), an absolute or drive path, ``..``, a reason
shorter than three characters, a person who is not one, a persona that does not judge secrets. A part's file named
as Health names it (``label: rel``) is left out by its path inside the part.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.canon import DecisionRefused
from kernel.store import updating_json

FILE = "checks/secret_excludes.json"
MAX_ACTIVE = 50
MAX_PATH = 200
WHOLE = frozenset({"", ".", "/", "*", "**", "**/*", "*/**", "./**", "/**"})
_DRIVE = re.compile(r"^[A-Za-z]:")
_CTRL = re.compile(r"[\x00-\x1f\x7f]")
EXCLUDED, REVOKED = "secret_scan_excluded", "secret_scan_exclusion_revoked"


class ExcludeRefused(DecisionRefused):
    """An exclusion this person or persona may not make or revoke (403)."""


def who_may() -> tuple[str, ...]:
    """The personas that leave a path out of the scan: those who judge secrets."""
    from kernel.assess_precise import MARKERS

    return tuple(MARKERS)


def normalise(path: Any) -> str:
    """The path as kept: relative, POSIX, no ``..``; ValueError saying why when it is refused."""
    text = str(path or "").strip().replace("\\", "/")
    if ": " in text and not _DRIVE.match(text):        # a part's file as Health names it: "label: rel"
        text = text.split(": ", 1)[1].strip()
    while text.startswith("./"):
        text = text[2:]
    text = text.rstrip("/") if not text.endswith("**") else text
    if text in WHOLE:
        raise ValueError("name a file or a folder inside the project: leaving out the whole tree is turning the scan "
                         "off, which is Pause on Health")
    if text.startswith("/") or text.startswith("~") or _DRIVE.match(text):
        raise ValueError(f"{text!r} is an absolute path: name it relative to the project's folder")
    if ".." in text.split("/") or _CTRL.search(text) or len(text) > MAX_PATH:
        raise ValueError("a path stays inside the project: no '..', no control character, at most 200 characters")
    return text


def _why(why: Any) -> str:
    text = " ".join(str(why or "").split())[:300]
    if len(text) < 3:
        raise ValueError("say why, in a few words: the reason is kept with the exclusion and shown on Health")
    return text


def _may(person: str, persona: str) -> None:
    from kernel.people import is_person

    if not is_person(person):
        raise ExcludeRefused(f"{person!r} is not a person: a path is left out of the scan by a named person")
    if persona not in who_may():
        raise ExcludeRefused(f"a path is left out of the secret scan by a {', '.join(who_may())}, not {persona}")


def _rows(project: Any) -> dict[str, dict[str, Any]]:
    kept = project.read(FILE, {}) or {}
    rows = kept.get("paths") if isinstance(kept, dict) else None
    return {k: v for k, v in (rows or {}).items() if isinstance(v, dict)}


def exclude(project: Any, path: Any, *, person: str, persona: str, why: Any, check: str = "secrets",
            kind: str = EXCLUDED) -> dict[str, Any]:
    """Leave ``path`` out of the check's scan, signed, with why; one ledger record (``kind``)."""
    _may(person, persona)
    rel, reason = normalise(path), _why(why)
    at = project.factory.clock.stamp()
    with updating_json(project.path(FILE), {}) as kept:
        rows = kept.setdefault("paths", {})
        now = rows.get(rel) or {}
        if now.get("state") == "active":
            raise ValueError(f"{rel} is already left out of the scan (by {now.get('by')}: {now.get('why')})")
        if sum(1 for r in rows.values() if r.get("state") == "active") >= MAX_ACTIVE:
            raise ValueError(f"at most {MAX_ACTIVE} paths are left out at once: revoke one first")
        rows[rel] = {"path": rel, "check": check, "by": person, "persona": persona, "why": reason, "at": at,
                     "state": "active"}
        row = dict(rows[rel])
    project.log(kind, {"check": check, "path": rel, "why": reason, "person": person, "persona": persona})
    return row


def revoke(project: Any, path: Any, *, person: str, persona: str, why: Any, kind: str = REVOKED) -> dict[str, Any]:
    """Read ``path`` again from the next scan on, signed, with why; KeyError when it is not left out."""
    _may(person, persona)
    rel, reason = normalise(path), _why(why)
    at = project.factory.clock.stamp()
    with updating_json(project.path(FILE), {}) as kept:
        row = (kept.get("paths") or {}).get(rel)
        if not row or row.get("state") != "active":
            raise KeyError(f"{rel} is not left out of the scan")
        row.update(state="revoked", revoked={"by": person, "persona": persona, "why": reason, "at": at})
        out = dict(row)
    project.log(kind, {"check": out.get("check") or "secrets", "path": rel, "why": reason, "person": person,
                       "persona": persona})
    return out


def listed(project: Any, check: str | None = None) -> list[dict[str, Any]]:
    """Every exclusion of the project (of ``check``'s kind when named), the active ones first, newest first."""
    kind = None if check is None else check.split(":")[0]
    rows = [r for r in _rows(project).values()
            if kind is None or str(r.get("check") or "secrets").split(":")[0] == kind]
    rows.sort(key=lambda r: str(r.get("at") or ""), reverse=True)
    return sorted(rows, key=lambda r: r.get("state") != "active")


def paths(project: Any, check: str = "secrets") -> list[str]:
    """The active exclusions' paths, as the scan's exclude patterns."""
    return [r["path"] for r in listed(project, check) if r.get("state") == "active" and r.get("path")]


def evidence(project: Any, check: str = "secrets") -> list[str]:
    """One evidence line per active exclusion: what, by whom, when and why."""
    return [f"left out of the scan: {r['path']} (by {r.get('by')} as {r.get('persona')} on "
            f"{str(r.get('at') or '')[:10]}: {r.get('why')})" for r in listed(project, check)
            if r.get("state") == "active"]


__all__ = ["EXCLUDED", "ExcludeRefused", "FILE", "REVOKED", "evidence", "exclude", "listed", "normalise", "paths",
           "revoke", "who_may"]
