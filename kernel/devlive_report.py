"""An agent's own development step, reported on **this** computer (FR-DEV4, FR-OBS2): one place for the cockpit's
``POST /api/projects/<pid>/devlive/report`` and the MCP tool ``rihma_dev_report``, so both give the same answer.

The step is held to dev-event/1 (kernel/devlive_contract.py): who reports comes from the signed write (the cockpit's
person, or the MCP server's operator), never from the payload; a secret in the summary is redacted; the record goes
into this computer's development buffer (kernel/devlive_store.py) scoped to the project, never into a ledger. A
harness this computer reads from its own transcripts (``devlive.LOCAL_READERS``) is kept as **steps only**: its
session stays the local reader's lane, never a second one, and the steps feed the Agent sessions view (FR-OBS2).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Any

from kernel import devlive_contract

OUTCOMES = ("passed", "failed", "unknown")


def wire(pid: str, fields: dict[str, Any], at: str) -> dict[str, Any]:
    """The dev-event/1 event of a report's fields (event, summary, files, test_command, test_outcome, session,
    harness). ``files`` is a list or a comma-separated text."""
    what: dict[str, Any] = {}
    if fields.get("summary"):
        what["summary"] = str(fields["summary"])
    files = fields.get("files")
    if isinstance(files, str):
        files = [f.strip() for f in files.split(",")]
    if isinstance(files, list):
        what["files"] = [str(f) for f in files if str(f).strip()][:20]
    command, outcome = fields.get("test_command"), fields.get("test_outcome")
    if command or outcome:
        what["test"] = {"command": command, "outcome": outcome if outcome in OUTCOMES else "unknown"}
    agent = {"harness": str(fields.get("harness") or "mcp-agent").lower(),
             "session": str(fields.get("session") or "mcp-session"), "reporter": "step"}
    eid = hashlib.sha256(json.dumps([pid, fields.get("event"), at, agent, what], sort_keys=True,
                                    default=str).encode()).hexdigest()[:24]
    return {"v": 1, "id": eid, "at": at, "event": fields.get("event"), "agent": agent, "where": {"project": pid},
            "what": what}


def report(factory: Any, project: Any, fields: dict[str, Any], *, person: str, source: str = "mcp",
           now: dt.datetime | None = None) -> dict[str, Any]:
    """Keep one reported step for ``project`` in this computer's buffer; ``devlive_contract.Refused`` with the
    reason when the contract does not take it. Nothing is written in a ledger."""
    from kernel import devlive, devlive_store
    from kernel.canon import DecisionRefused
    from kernel.people import is_person

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a step is reported as a named person")
    when = now or dt.datetime.now(dt.UTC)        # development happens on the wall clock
    raw = wire(project.pid, fields, devlive_contract.stamp(when))
    machine = devlive.this_name(factory)
    rec = devlive_contract.normalise(raw, machine=machine, person=person, source=source, now=when.timestamp(),
                                     words="summary")
    rec.pop("dropped", None)
    steps_only = rec["harness"] in devlive.LOCAL_READERS     # this computer reads its sessions: steps, never a lane
    if steps_only:
        rec["steps_only"] = True
    got = devlive_store.add(factory, machine, [rec | {"scope": [project.pid]}], now=when.timestamp())
    devlive.clear_cache()
    kept = f"Kept on {machine} for {project.pid}: {rec['event']}"
    return {"stored": got["accepted"], "duplicate": bool(got["duplicates"]), "machine": machine,
            "event": rec["event"], "session": rec.get("session"), "harness": rec["harness"],
            "steps_only": steps_only,
            "said": kept + (" (steps only: this computer reads that harness's sessions itself)." if steps_only
                            else ".")}


__all__ = ["report", "wire"]
