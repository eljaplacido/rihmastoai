"""The relay's two calls at the intake door: ``/i/v1/events`` (dev-event/1) and ``/i/v1/logs`` (OTLP) (FR-DEV4).

kernel/intake_door.py checks the method, the origin, the content type, the size and the relay token (``dr_``,
kernel/devlive_tokens.py) before these run. Here each event is held to the contract (kernel/devlive_contract.py) and
kept for the **token's** machine and person, whatever the payload claims (a claim of another is counted on the
token, so IT sees a misconfigured relay). An event for a project outside the token's scope is refused. One of a
harness this computer reads live, when the token's machine is this computer, is kept as **steps only** (FR-OBS2): its
session stays the local reader's lane (kernel/devlive.py ``attributed`` leaves it out), never listed twice, and its
steps feed the Agent sessions view's step-level sections. The answer says what was accepted, duplicated, refused
(with each line's reason) and dropped; nothing goes in a ledger.
"""

from __future__ import annotations

import json
import time
from typing import Any

from kernel import (
    devlive,
    devlive_contract,
    devlive_otlp,
    devlive_reading,
    devlive_store,
    devlive_tokens,  # noqa: F401  (registers the relay token's kind)
    intake_door,
    scoped_tokens,
)
from kernel import devlive_attr as attr

KIND = devlive_tokens.KIND


def _outside_scope(factory: Any, rec: dict[str, Any], projects: list[str], rows: list[dict[str, Any]],
                   known: dict[str, str]) -> str | None:
    """Why an event is outside the token's projects (by its folder, its git remote or its hint), or None."""
    if "*" in projects:
        return None
    found = attr.attribute(factory, rec, rows=rows, known=known, remote=(rec.get("git") or {}).get("remote"),
                           scope=["*"])
    pid = found.get("pid")
    if pid and pid not in projects:
        return f"this token reports for {', '.join(projects)} only"
    return None


def _keep(factory: Any, row: dict[str, Any], items: list[Any], source: str) -> dict[str, Any]:
    """Check, scope and keep one post's events for the token's machine; count them on the token."""
    scope = row.get("scope") or {}
    machine, person, projects = str(scope.get("machine")), row.get("person"), list(scope.get("projects") or ["*"])
    here = machine == devlive.this_name(factory)
    now = time.time()       # development happens on the wall clock, as the local readers read it
    words = str(devlive_reading.reading_of(factory, machine).get("words") or "summary")
    rows, known = attr.index(factory, machine, here=here), ({} if "*" in projects else attr.origins(factory))
    kept, refused, dropped, claimed = [], [], 0, 0
    for n, raw in enumerate(items, 1):
        try:
            if isinstance(raw, Exception):
                raise raw
            rec = devlive_contract.normalise(raw, machine=machine, person=person, source=source, now=now, words=words)
        except devlive_contract.Refused as exc:
            refused.append({"line": n, "why": str(exc)})
            continue
        why = _outside_scope(factory, rec, projects, rows, known)
        if why:
            refused.append({"line": n, "why": why})
            continue
        claimed += 1 if devlive_contract.claims_other(raw, machine=machine, person=person) else 0
        dropped += int(rec.pop("dropped", 0))
        steps = {"steps_only": True} if here and rec["harness"] in devlive.LOCAL_READERS else {}   # FR-OBS2
        kept.append(rec | {"scope": projects} | steps)
    got = devlive_store.add(factory, machine, kept, now=now) if kept else {"accepted": 0, "duplicates": 0}
    scoped_tokens.used(factory, row["id"], accepted=got["accepted"], refused=len(refused), claimed_other=claimed)
    return {"accepted": got["accepted"], "duplicates": got["duplicates"], "refused": refused[:100],
            "dropped_fields": dropped, "machine": machine,
            "said": f"{got['accepted']} events kept for {machine}, {got['duplicates']} already here, "
                    f"{len(refused)} refused."}


def events(factory: Any, row: dict[str, Any], raw: bytes, ctype: str) -> tuple[int, dict[str, Any]]:
    try:
        items = devlive_contract.lines(raw, ctype)
    except devlive_contract.TooMany as exc:
        return 413, {"error": str(exc)}
    return 200, _keep(factory, row, items, "relay")


def logs(factory: Any, row: dict[str, Any], raw: bytes, ctype: str) -> tuple[int, dict[str, Any]]:
    try:
        doc = json.loads(raw.decode("utf-8", "replace") or "{}")
        wire, rejected, why = devlive_otlp.events(doc, now=time.time())
    except devlive_contract.TooMany as exc:
        return 413, {"error": str(exc)}
    except ValueError as exc:
        return 400, {"error": str(exc) if "OTLP" in str(exc) else "the body is not JSON: send OTLP/HTTP JSON"}
    got = _keep(factory, row, list(wire), "otlp")
    rejected += len(got["refused"])
    why = why or (got["refused"][0]["why"] if got["refused"] else "")
    return 200, {"partialSuccess": {"rejectedLogRecords": rejected, "errorMessage": why} if rejected else {}}


intake_door.register("/i/v1/events", intake_door.Call(
    kind=KIND, handler=events, types=("application/json", "application/x-ndjson"),
    what="development events, dev-event/1, as a JSON array or JSON lines"))
intake_door.register("/i/v1/logs", intake_door.Call(
    kind=KIND, handler=logs, types=("application/json",),
    what="a coding agent's OpenTelemetry logs, OTLP/HTTP JSON (protobuf is refused: send http/json)"))


__all__ = ["events", "logs"]
