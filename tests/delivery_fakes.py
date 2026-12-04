"""Work and asks delivered to agents where they are, for the write-route and signed-command inventories
(tests/test_brief_ln.py, tests/test_access.py): an inbox token for an agent at a deployment and its revoke (FR-XAG2),
a pull token for a machine of the list and its revoke (FR-RMN1), a hand-off sent into a running session, a withdrawn
nudge sent again and a reply to an agent's answer (FR-SWM2-AC-5/6), each signed by a named person. The running
session is a stand-in (the sessions on this machine are read from the person's own agent folders, which a test never
reads); everything else is the kernel's own. Generic names only."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest import mock

SID = "1a2b3c4d-1111-4222-8333-444455556666"
MACHINE = "pull-host"
IT = {"person": "Ilkka Example", "persona": "it"}
DEV = {"person": "Dana Example", "persona": "developer"}


def _session() -> list[dict[str, Any]]:
    """One running Claude Code session that hears you, as kernel/handoff_live.sessions shapes it."""
    return [{"lane": "claude-code:" + SID[:8], "id": SID, "harness": "claude-code", "harness_label": "Claude Code",
             "title": "Work on the shop", "folder": None, "active": True, "last_active_at": None, "branch": None,
             "short": SID[:8], "reach": {"level": "live", "word": "Hears you live", "tone": "good", "said": "",
                                         "fix": None}}]


def seed(case: Any, b: Any) -> dict[str, str]:
    """A machine on the list, a nudge withdrawn (to send again) and a nudge answered (to reply to), on ``b``."""
    from kernel import agent_channel as ch
    from kernel import machines, nudge

    if machines.get(b.factory, MACHINE) is None:
        machines.add(b.factory, {"name": MACHINE, "reach": "https", "address": f"https://{MACHINE}.example.com",
                                 "os": "linux", "agents": ["claude-code"]}, **IT)
    gone = nudge.create(b, to="claude-code", session=SID[:8], text="Where does T-001 stand?", **DEV)
    nudge.withdraw(b, gone["id"], **DEV)
    asked = nudge.create(b, to="claude-code", session=SID[:8], text="Is the cart test green?", **DEV)
    nudge.claim(b, "claude-code", SID, "PostToolUse")
    ch.post(b, author=ch.agent("claude-code", DEV["person"], DEV["persona"], harness="claude-code"), kind="answer",
            text="Green: 12 passed.", refs={"message": asked["message"]})
    patch = mock.patch("kernel.handoff_live.sessions", lambda project, to=None: _session())
    patch.start()
    case.addCleanup(patch.stop)
    return {"withdrawn": gone["id"], "answered": asked["id"]}


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b = w["built"]
    made = seed(case, b)
    base = f"/api/projects/{b.pid}/swarm"

    def signed(who: str, persona: str = "developer", **extra: Any) -> dict[str, Any]:
        return {**extra, "person": who, "persona": persona}

    def token(got: dict[str, Any], name: str) -> str:
        return str((got.get(name) or {}).get("id") or "XQ-000000")
    return [
        ("post_ask_inbox", "POST", "/api/asks/inbox",
         lambda who, got: signed(who, "it", agent="claude-code", place=f"{b.pid}:prod", projects=[b.pid])),
        ("post_ask_inbox_revoke", "POST", lambda got: f"/api/asks/inbox/{token(got, 'post_ask_inbox')}/revoke",
         lambda who, got: signed(who, "it")),
        ("post_swarm_pull_token", "POST", f"{base}/pull-tokens",
         lambda who, got: signed(who, "it", machine=MACHINE, projects=[b.pid], tools=["claude-code"])),
        ("post_swarm_pull_token_revoke", "POST", f"{base}/pull-tokens/revoke",
         lambda who, got: signed(who, "it", id=token(got, "post_swarm_pull_token"), why="done")),
        ("post_swarm_handoff", "POST", f"{base}/handoff",
         lambda who, got: signed(who, to="claude-code", session=SID[:8])),
        ("post_swarm_resend", "POST", f"{base}/resend", lambda who, got: signed(who, nudge=made["withdrawn"])),
        ("post_swarm_reply", "POST", f"{base}/reply",
         lambda who, got: signed(who, nudge=made["answered"], text=f"Thanks: now the tax test ({who}).")),
    ]


def cli_writes(pid: str, tmp: Path) -> dict[str, list[str]]:
    """Each signed `rihmasto agent-delivery` command; the access test refuses every one before it acts."""
    who = ["--person", "Mallory Example", "--persona", "developer"]
    return {
        "agent-delivery handoff": ["agent-delivery", "handoff", pid, "--to", "claude-code", "--session", SID[:8], *who],
        "agent-delivery resend": ["agent-delivery", "resend", pid, "N-0001", *who],
        "agent-delivery reply": ["agent-delivery", "reply", pid, "N-0001", "--text", "Thanks", *who],
        "agent-delivery inbox-issue": ["agent-delivery", "inbox-issue", "--agent", "claude-code", "--place",
                                       f"{pid}:prod", "--project", pid, *who],
        "agent-delivery inbox-revoke": ["agent-delivery", "inbox-revoke", "XQ-000000", *who],
        "agent-delivery pull-token-issue": ["agent-delivery", "pull-token-issue", "--machine", MACHINE, "--project",
                                            pid, *who],
        "agent-delivery pull-token-revoke": ["agent-delivery", "pull-token-revoke", "NP-000000", *who],
    }


__all__ = ["MACHINE", "SID", "cli_writes", "seed", "write_rows"]
