"""Insights from elsewhere for the write-route and signed-command inventories (C17; tests/test_brief_ln.py,
tests/test_access.py): a folder of notes the cockpit may read, a push feed and one unrouted item of a feed for all
projects, so a person can add a feed, read it, paste, accept, dismiss, make and revoke a push token, stop the feed
and send the unrouted item to the project, each signed. Generic names only."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from unittest import mock

PASTE = "\n".join(json.dumps(r) for r in (
    {"title": "Gift cards", "text": "Shoppers ask for gift cards at the checkout.", "id": "p-1"},
    {"title": "Night theme", "text": "Evening shoppers would like a darker page.", "id": "p-2"}))


def seed(case: Any, pid: str) -> dict[str, Any]:
    """The notes folder, a push feed on ``pid`` and one unrouted item waiting on Rihmasto's own records."""
    import insight_import_fakes as fakes

    from kernel import source_guard
    from kernel.insight_import import PLATFORM, feeds, inbox

    case.enterContext(mock.patch.dict(os.environ, {source_guard.ROOTS_ENV: str(case.tmp)}))
    notes = fakes.write_notes(Path(case.tmp) / "ins-notes")
    who = {"person": "Seed Example", "persona": "it"}
    pushed = feeds.add(case.factory, pid, {"kind": "push", "label": "Research job"}, **who)["feed"]
    pasted = feeds.implicit(case.factory, PLATFORM, "paste", "Pasted for all projects")
    got = inbox.ingest(case.factory, PLATFORM, pasted, [{"title": "An idea for nobody",
                                                         "text": "It names no project yet.", "source_id": "u-1",
                                                         "id_given": True}], via="paste")
    return {"notes": str(notes), "push": pushed["id"], "unrouted": got["items"][0]}


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b = w["built"].pid
    s = seed(case, b)

    def feed(got: dict[str, Any]) -> str:
        return (got.get("post_insight_feed") or {}).get("feed", {}).get("id", "IF-2")

    def pasted(got: dict[str, Any], n: int) -> str:
        return ((got.get("post_insights_paste") or {}).get("counts", {}).get("items") or ["IN-9998", "IN-9999"])[n]

    return [("post_insight_feed", "POST", "/api/insight-feeds",
             lambda who, got: {"project": b, "kind": "folder", "label": "Notes", "path": s["notes"], "person": who,
                               "persona": "developer"}),
            ("post_insight_feed_read", "POST", lambda got: f"/api/insight-feeds/{feed(got)}/read",
             lambda who, got: {"project": b, "person": who, "persona": "developer"}),
            ("post_insights_paste", "POST", f"/api/projects/{b}/insights-in/paste",
             lambda who, got: {"text": PASTE, "format": "jsonl", "person": who, "persona": "product_owner"}),
            ("post_insights_accept", "POST", f"/api/projects/{b}/insights-in/accept",
             lambda who, got: {"ids": [pasted(got, 0)], "as": "change", "person": who, "persona": "business_owner"}),
            ("post_insights_dismiss", "POST", "/api/insights-in/dismiss",
             lambda who, got: {"project": b, "ids": [pasted(got, 1)], "reason": "not_now", "person": who,
                               "persona": "developer"}),
            ("post_insight_token", "POST", f"/api/insight-feeds/{s['push']}/token",
             lambda who, got: {"project": b, "person": who, "persona": "it"}),
            ("post_insight_token_revoke", "POST", f"/api/insight-feeds/{s['push']}/token/revoke",
             lambda who, got: {"project": b, "token": (got.get("post_insight_token") or {}).get("id", "XI-000000"),
                               "person": who, "persona": "it"}),
            ("post_insight_feed_stop", "POST", lambda got: f"/api/insight-feeds/{feed(got)}/stop",
             lambda who, got: {"project": b, "person": who, "persona": "developer"}),
            ("post_insights_route", "POST", "/api/insights-in/route",
             lambda who, got: {"ids": [s["unrouted"]], "project": b, "person": who, "persona": "developer"})]


def cli_writes(pid: str, tmp: Path) -> dict[str, list[str]]:
    """The signed commands, each with a persona the local user "mallory" is not granted where it acts."""
    who = ["--person", "Mallory Example"]
    return {
        "insights-in add": ["insights-in", "add", pid, "--kind", "folder", "--path", str(tmp), *who, "--persona",
                            "developer"],
        "insights-in read": ["insights-in", "read", pid, "IF-1", *who, "--persona", "developer"],
        "insights-in stop": ["insights-in", "stop", pid, "IF-1", *who, "--persona", "developer"],
        "insights-in token": ["insights-in", "token", pid, "IF-1", *who, "--persona", "it"],
        "insights-in revoke": ["insights-in", "revoke", pid, "IF-1", "XI-000000", *who, "--persona", "it"],
        "insights-in import": ["insights-in", "import", pid, "--file", str(tmp / "insight.md"), *who, "--persona",
                               "developer"],
        "insights-in accept": ["insights-in", "accept", pid, "IN-0001", *who, "--persona", "business_owner"],
        "insights-in dismiss": ["insights-in", "dismiss", pid, "IN-0001", "--reason", "not_now", *who, "--persona",
                                "developer"],
        "insights-in route": ["insights-in", "route", "IN-0001", "--to", pid, *who, "--persona", "developer"],
    }
