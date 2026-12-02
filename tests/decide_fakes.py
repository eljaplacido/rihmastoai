"""Fixtures for what waits on a decision and batches on Jobs (FR-DEC1): generic projects, never anyone's real ones.

- ``waiting(project)``: a change card (Rihma defers it), a blocking escalation (it stays with a person), a low-risk
  and a high-risk agent action, and an ask put to a developer, each raised at a known time;
- ``write_rows(case, w)``: the decisions block's signed write for the write-route inventories (tests/test_brief_ln.py):
  Rihma's proposal on the built project, settled once by a named person.
"""

from __future__ import annotations

from typing import Any

from kernel import action_gate, hitl
from kernel.canon import Canon


def waiting(project: Any) -> dict[str, Any]:
    """Something of every source on ``project``; returns their ids."""
    canon = Canon(project)
    change = canon.card("change", "Send a weekly summary to the team")
    esc = canon.card("escalation", "T-001 did not pass its quality check after 3 round(s)", refs={"task": "T-001"})
    low = action_gate.request_approval(project, agent="claude-code", action="read the README and list the modules",
                                       risk="low", operator="Dev Person", persona="developer")
    high = action_gate.request_approval(project, agent="claude-code", action="run the database migration on staging",
                                        risk="medium", operator="Dev Person", persona="developer")
    ask = hitl.ask(project, text="Is the export format final?", person="Dev Person", persona="developer",
                   to_persona="developer")
    return {"change": change["id"], "escalation": esc["id"], "low": low["id"], "high": high["id"], "ask": ask["id"]}


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """POST /api/decide/apply: the built project's change, deferred as Rihma proposes, signed by a named person."""
    b = w["built"]
    cid = Canon(b).card("change", "Show the opening hours on the front page")["id"]
    return [("post_decide_apply", "POST", "/api/decide/apply",
             lambda who, got: {"project": b.pid, "keys": [f"{b.pid}|{cid}"], "person": who,
                               "persona": "product_owner"})]


def running_batch(factory: Any, kind: str = "decide") -> tuple[Any, str]:
    """A batch that runs now, with two items, the first started: (its reporter, its id on the Jobs page)."""
    from kernel import batch_jobs
    from kernel import progress as kprogress
    from kernel.learn import factory_project

    key = kprogress.key_for(factory_project(factory), f"{kind}-test")
    rep = kprogress.register(key, kprogress.Reporter(kind, "Settling Rihma's proposed decisions"))
    rep.plan([kprogress.group("p", "A project", [kprogress.step("p|C-0001", "First"), kprogress.step("p|C-0002", "Second")])])
    rep.start("p|C-0001", "deferring the first")
    return rep, batch_jobs.batch_id(key)


def cancel_row(w: dict[str, Any]) -> tuple[Any, ...]:
    """POST /api/jobs/batches/cancel on a batch that runs, for the access inventory (tests/test_access.py)."""
    _, bid = running_batch(w["built"].factory)
    return ("post_job_batch_cancel", "POST", "/api/jobs/batches/cancel",
            lambda who, got: {"batch": bid, "person": who, "persona": "developer"})


__all__ = ["cancel_row", "running_batch", "waiting", "write_rows"]
