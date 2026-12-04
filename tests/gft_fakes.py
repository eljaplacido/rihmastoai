"""The governance, feedback and teams build's fixtures for the shared tables (tests/test_access.py, test_brief_ln.py):
its signed commands (FR-TCL1) and its signed write routes (FR-FBL2, FR-RSH1, FR-ITR1). Invented names."""

from __future__ import annotations

from typing import Any
from unittest import mock


def cli_writes(pid: str, tmp: Any = None) -> dict[str, list[str]]:
    who = ["--person", "Mallory Example"]
    body = str(tmp / "team-settings.json") if tmp is not None else "team-settings.json"
    return {"teams settings-set": ["teams", "settings-set", "team-solo", "--file", body, *who, "--persona", "it"],
            "teams settings-undo": ["teams", "settings-undo", "team-solo", *who, "--persona", "it"],
            "address set": ["address", "set", "https://cockpit.example.org", *who, "--persona", "it"]}


FEED = (b'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Example releases</title>'
        b'<entry><title>v2.0: a breaking change to tool calls</title><updated>2026-12-01T00:00:00Z</updated>'
        b'<link href="https://example.org/releases/v2.0"/></entry></feed>')


def offline(case: Any = None) -> None:
    """Research reads no public source in a test: every source answers with FEED (kernel/research_sources.fetch)."""
    patch = mock.patch("kernel.research_sources.fetch", return_value=("application/atom+xml", FEED))
    patch.start()
    if case is not None:
        case.addCleanup(patch.stop)


def telegram_reply(project: Any) -> str:
    """An open ask put to the developer and a Telegram reply naming it: the proposed answer's channel id."""
    from kernel import hitl, telegram_threads

    ask = hitl.ask(project, text="Is the export ready for review?", kind="question", family="quality",
                   to_persona="developer", person="Mallory Example", persona="product_owner")
    got = telegram_threads.on_message(project.factory, project, {"chat": {"id": -1001234567890}},
                                      "@reviewer", f"{ask['id']} yes, it reads well")
    return got["proposal"]


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The build's signed write routes for tests/test_brief_ln.py's table, each after the record it acts on."""
    offline(case)
    b = w["built"].pid
    reply = telegram_reply(w["built"])
    return [
        ("post_feedback_loop_batch", "POST", "/api/feedback/loop/batch",      # FR-FBL2: several items, one signature
         lambda who, got: {"ids": [got["post_feedback_loop"]["id"]], "state": "closed", "note": "a duplicate",
                           "person": who, "persona": "developer"}),
        ("put_research_sources", "PUT", "/api/research/sources",              # FR-RSH1: the platform's sources
         lambda who, got: {"sources": [], "off": ["owasp_llm"], "person": who, "persona": "it"}),
        ("post_research_schedule", "POST", f"/api/projects/{b}/research/schedule",   # FR-RSH1: weekly research
         lambda who, got: {"topic": "integrations_radar", "person": who, "persona": "developer"}),
        ("post_telegram_reply_accept", "POST", f"/api/projects/{b}/telegram/replies/{reply}/accept",   # FR-ITR1
         lambda who, got: {"person": who, "persona": "developer"}),
    ]
