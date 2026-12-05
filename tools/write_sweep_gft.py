"""The write sweep's resolvers for the governance, feedback and teams build (tools/write_sweep.py, FR-SWP1): a person's
verdict on feedback and a batch (FR-FBL2), the audit-or-enforce mode of the more areas (FR-GVA1), research and its
schedule (FR-RSH1) and a Telegram reply accepted as an answer (FR-ITR1). Each reads the record its operation acts on the
way its own view or Ask Rihma answer reads it, and returns the project and the arguments; with none it raises
NotPressed("nothing").
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_args import NotPressed, main_project
from write_sweep_records import _any

Found = tuple[Any, dict[str, Any]]
REASON = "the write sweep"


# -- Your feedback: a person's verdict, and a batch (FR-FBL2) ---------------------------------------------------

def _feedback(f: Any, states: tuple[str, ...], what: str) -> list[dict[str, Any]]:
    from kernel import feedback_loop

    rows = [r for r in feedback_loop.items(f) if r.get("state") in states]
    if not rows:
        raise NotPressed("nothing", what)
    return rows


def feedback_fixed(f: Any) -> Found:
    return None, {"feedback": _feedback(f, ("fixed",), "a feedback item read fixed")[0]["id"], "state": "confirm"}


def feedback_open(f: Any) -> Found:
    row = _feedback(f, ("received", "being fixed"), "a received or being-fixed feedback item")[0]
    return None, {"feedback": row["id"], "state": "close", "note": f"{REASON}: a duplicate"}


def feedback_closed(f: Any) -> Found:
    row = _feedback(f, ("closed", "won't fix"), "a closed or won't-fix feedback item")[0]
    return None, {"feedback": row["id"], "state": "reopen", "note": f"{REASON}: it still happens"}


def feedback_batch(f: Any) -> Found:
    rows = _feedback(f, ("received", "being fixed"), "received or being-fixed feedback items")
    return None, {"ids": [r["id"] for r in rows[:5]], "state": "closed", "note": f"{REASON}: duplicates"}


# -- research (FR-RSH1) and Telegram replies (FR-ITR1) ------------------------------------------------------------

def research_run(f: Any) -> Found:
    raise NotPressed("outside", "research reads public sources on the internet")


def research_schedule(f: Any) -> Found:
    project = main_project(f)
    if project is None:
        raise NotPressed("nothing", "a project to schedule research on")
    return project, {"topic": "integrations_radar"}


def research_sources(f: Any) -> Found:
    from kernel import research_sources as rs

    off = sorted({s["id"] for s in rs.catalogue(f)["sources"] if not s["on"]})
    return None, {"sources": [], "off": off}      # as they stand: signed, nothing changed


def telegram_reply(f: Any) -> Found:
    from kernel import telegram_threads

    def read(p: Any) -> dict[str, Any] | None:
        rows = telegram_threads.replies(p)
        return {"reply": rows[0]["id"]} if rows else None
    return _any(f, read, "a Telegram reply proposed as an answer")


GFT: dict[str, Callable[[Any], Found]] = {
    "confirm_feedback": feedback_fixed, "close_feedback": feedback_open, "reopen_closed_feedback": feedback_closed,
    "batch_feedback": feedback_batch, "run_research": research_run, "schedule_research": research_schedule,
    "set_research_sources": research_sources, "accept_telegram_reply": telegram_reply,
}
