"""Ask Rihma which feedback sources are connected (FR-CNX1-AC-8, AC-9): "which feedback sources are connected?", "what
does the Square collect from?", "what do we hear our users through?".

Answered from IT's one view (kernel/connect_view.py, the connections of kind ``signal``): each source on or off, who
connected it, its last read, and the places that wait on IT with why. Test (``test_connection``) is proposed for the
sources on, and Stop collecting (``disconnect_connection``) for one the question names; a waiting one names IT's
steps. Reading only, until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.data_chat import _here, _out

ASKS = re.compile(r"\b(which|what) (feedback |signal )?sources? (are|is) (connected|collected|on|set up)\b|"
                  r"\bwhat does the square (collect|read|hear) from\b|\b(which|what) (feedback|signal) sources? "
                  r"(do|does) (we|i|it) have\b|\bwhat do (we|i) hear (our|the|its) users through\b", re.I)
SHOWN = 6


def _said(x: dict[str, Any]) -> str:
    who = (x.get("written") or {}).get("by")
    h = x.get("health") or {}
    last = f", last read {str(h.get('at'))[:16].replace('T', ' ')}: {h.get('why')}" if h.get("at") else ", never read"
    if x["state"] == "waiting":
        return f"{x['label']} (waiting: {x.get('why')})"
    return f"{x['label']} ({'on' if x['state'] == 'on' else 'stopped'}" + (f", connected by {who}" if who else "") + \
        f"{last})"


def _offer(factory: Any, ops: Any, op: str, x: dict[str, Any], persona: str, summary: str,
           **more: Any) -> list[dict[str, Any]]:
    p = ops.proposal(factory, op, {"item": x["id"], "project": x["projects"][0], **more}, persona=persona,
                     project=factory.project(x["projects"][0]), summary=summary)
    return [p] if p else []


def _proposals(factory: Any, on: list[dict[str, Any]], q: str, persona: str, ops: Any) -> list[dict[str, Any]]:
    """Test for the sources on (three at most); Stop collecting for the one the question names to stop."""
    out = [p for x in on[:3] for p in _offer(factory, ops, "test_connection", x, persona,
                                              f"Test {x['label']}: read it now")]
    if not re.search(r"\b(stop|disconnect)\b", q, re.I):
        return out
    words = re.findall(r"[a-z]{4,}", q.lower())
    named = next((x for x in on if any(w in x["label"].lower() for w in words)), None)
    if named is not None:
        out += _offer(factory, ops, "disconnect_connection", named, persona, f"Stop collecting {named['label']}",
                      reason="stopped in Ask Rihma")
    return out


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import assistant_ops, connect_view

    q = str(question or "")
    if not ASKS.search(q):
        return None
    here = _here(factory, project, q)
    pid = here.pid if here is not None else None
    view = connect_view.project(here, persona) if here is not None else connect_view.platform(factory, persona)
    rows = [x for x in view["items"] if x["kind"] == "signal"]
    if not rows:
        return _out("Nothing is collected yet: ask \"where do my users tell me things?\" and I propose what Rihma "
                    "found.", "#/square", "signal_collect", [], pid)
    on = [x for x in rows if x["state"] == "on"]
    propose = _proposals(factory, on, q, persona, assistant_ops)
    text = _listed(rows, on) + (" Confirm below to test one now (it reads it, as its morning collect does)."
                                if propose else "")
    return _out(text, f"#/p/{pid}/connections" if pid else "#/connections", "connect_test", propose, pid)


def _listed(rows: list[dict[str, Any]], on: list[dict[str, Any]]) -> str:
    """How many are collected, stopped and waiting, then each (a few)."""
    waiting = sum(1 for x in rows if x["state"] == "waiting")
    more = "; ..." if len(rows) > SHOWN else "."
    return (f"{len(on)} collected, {len(rows) - len(on) - waiting} stopped, {waiting} waiting on IT: "
            + "; ".join(_said(x) for x in rows[:SHOWN]) + more)


__all__ = ["ASKS", "answer"]
