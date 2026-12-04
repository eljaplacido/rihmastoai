"""The cloud agents' rows in the every-write tests (C17): tests/test_brief_ln.py and tests/test_access.py.

``write_rows(case, w)``: each signed POST route of cockpit/cloud_routes.py, with the body a person (or a non-person)
sends. Nothing reaches git or gh: the built project has no origin and no working copy, and the reply is a draft on an
output the follow kept (seeded here in the project's snapshot). ``cli_writes(pid, tmp)``: each signed ``cloud``
command, signed by a person who is not granted the persona.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _seed(project: Any) -> None:
    """A pull request the follow kept, so a reply has something to answer (a draft: no gh)."""
    path = project.path("cloud_agents.json")
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    doc.setdefault("seen", {})["pr-12"] = {
        "kind": "pr", "number": 12, "state": "ci_failed", "turn": "agent", "agent": "claude-code",
        "label": "Claude Code", "harness": "claude-code", "where": "cloud", "branch": "fix/login-timeout",
        "url": "https://github.com/owner/webshop/pull/12", "title": "Fix the login timeout", "seq": None,
        "first_seen": "2026-11-22T10:00:00Z", "updated_at": "2026-11-22T10:00:00Z"}
    path.write_bytes((json.dumps(doc, indent=2) + "\n").encode("utf-8"))


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[str, str, str, Any]]:
    b = w["built"].pid
    _seed(w["built"])

    def dev(who: str, got: dict[str, Any]) -> dict[str, Any]:
        return {"person": who, "persona": "developer"}

    identity = {"name": "nightly-bot", "kind": "scheduled", "match": {"logins": ["nightly-bot"]}}
    return [
        ("post_cloud_follow", "POST", f"/api/projects/{b}/cloud/follow", dev),
        ("post_cloud_identity", "POST", f"/api/projects/{b}/cloud/identities",
         lambda who, got: {"scope": "project", "identity": identity, **dev(who, got)}),
        ("post_cloud_identity_remove", "POST", f"/api/projects/{b}/cloud/identities/remove",
         lambda who, got: {"scope": "project", "name": "nightly-bot", **dev(who, got)}),
        ("post_cloud_identity_ignore", "POST", f"/api/projects/{b}/cloud/identities/ignore",
         lambda who, got: {"name": "dependabot", "on": True, **dev(who, got)}),
        ("post_cloud_reply", "POST", f"/api/projects/{b}/cloud/reply",
         lambda who, got: {"output": "pr-12", "text": "Please add a test", "post": False, **dev(who, got)}),
    ]


def cli_writes(pid: str, tmp: Path) -> dict[str, list[str]]:
    who = ["--person", "Mallory Example", "--persona", "developer"]
    return {
        "cloud follow": ["cloud", "follow", pid, *who],
        "cloud declare": ["cloud", "declare", pid, "--name", "nightly-bot", "--login", "nightly-bot", *who],
        "cloud forget": ["cloud", "forget", pid, "--name", "nightly-bot", *who],
        "cloud ignore": ["cloud", "ignore", pid, "--name", "dependabot", *who],
        "cloud reply": ["cloud", "reply", pid, "pr-12", "--text", "Please add a test", "--draft", *who],
    }


__all__ = ["cli_writes", "write_rows"]
