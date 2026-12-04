"""The swarm view's browser tests (FR-SWV1, FR-SWM2, FR-VIZ1-AC-3) share tests/test_ui_swarm.py's setting: a project
adopted from a folder with one Claude Code session (a fixture coding agent's home, never a real one) and a project
whose folder is not on this computer. ``SwarmViewUi`` adds what each test records (a hand-off taken by a second
session, a hook heard, a failed run, a nudge) and the steps they share. Generic names only. Skipped when Chrome is
not installed; run by the integrator."""

from __future__ import annotations

import datetime as dt
import io
import json
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_swarm  # noqa: E402  (imported as a module, so its own test is not run twice)
from swarm_fixture import claude_session, now_utc  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import agent_hook_fast, agent_sessions, nudge, session_usage  # noqa: E402

SID = test_ui_swarm.SID
SID2 = "5e6f7a8b-2222-4333-8444-555566667777"
LANE = "claude-code:1a2b3c4d"
LANE2 = "claude-code:5e6f7a8b"
PERSON = "Aino Example"


class SwarmViewUi(test_ui_swarm.SwarmUiTest):
    test_FR_SWM1_AC_9_lanes_drawer_connect_nudge_delivered_answered_and_missing_data_dark_light_wide_narrow = None

    def setUp(self):
        super().setUp()
        agent_sessions.clear_cache()
        session_usage.clear_cache()

    def handed_and_taken(self, change: str = "T-012") -> None:
        """A hand-off copied for Claude Code, then a second session started right after it (it took the brief)."""
        msg = ch.post(self.project, author=ch.person(PERSON, "developer"), kind="handoff",
                      text="Handed off to claude-code", refs={"tasks": [change]})
        self.project.log("agent_handoff", {"to": "claude-code", "via": "copy", "person": PERSON,
                                           "persona": "developer", "change": change, "sha256": "1" * 64,
                                           "message": msg["id"]})
        start = now_utc() + dt.timedelta(seconds=2)
        claude_session(self.agent_home, self.folder, SID2, started=start, last=start + dt.timedelta(seconds=30),
                       todos=[("Cover the loan limit", "pending")], title="Take the loan limit change")

    def heard(self, sid: str = SID, event: str = "PostToolUse") -> None:
        """Rihmasto's hook runs for the session, as Claude Code would run it."""
        with mock.patch("sys.stdout", io.StringIO()):
            agent_hook_fast.main(["--home", str(self.factory.home), "--pid", self.project.pid, "--harness",
                                  "claude-code", "--event", event],
                                 stdin=io.StringIO(json.dumps({"session_id": sid, "cwd": str(self.folder)})))

    def nudged(self, text: str = "What is left on the loan form?", minutes_ago: int = 0) -> dict:
        got = nudge.create(self.project, to="claude-code", session=SID[:8], kind="ask", text=text,
                           person=PERSON, persona="developer")
        if minutes_ago:
            at = (now_utc() - dt.timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
            doc = self.project.read(nudge.FILE)
            for row in doc["nudges"]:
                if row["id"] == got["id"]:
                    row["at"] = at
            self.project.write(nudge.FILE, doc)
        return got

    def failed_today(self) -> None:
        self.project.log("automation_ran", {"automation": "nightly-tests", "outcome": "failed",
                                            "summary": "the suite ran", "person": "Rihma", "persona": "developer"})

    def wide_dark(self) -> None:
        self.step("sign in, dark and wide")
        self.sign_in()
        self.theme("dark", "Dark")
        self.size(1440, 900)

    def narrow_light(self) -> None:
        self.theme("light", "Light")
        self.size(390, 844)

    def go(self, hash_: str, ready: str, what: str) -> None:
        agent_sessions.clear_cache()
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{hash_}"})
        self.browser.wait(ready, what)

    def text(self, selector: str) -> str:
        return self.browser.eval(f"(document.querySelector({json.dumps(selector)}) || {{}}).textContent || ''")

    def there(self, selector: str) -> bool:
        return bool(self.browser.eval(f"!!document.querySelector({json.dumps(selector)})"))

    def pressed(self, key: str) -> str:
        """A toggle's aria-pressed, by its data-key."""
        return self.browser.eval(f"document.querySelector('[data-key=\"{key}\"]').getAttribute('aria-pressed')")

    @staticmethod
    def says(selector: str, words: str, prop: str = "textContent") -> str:
        """A wait expression: the element's text (or value) holds the words."""
        return f"(document.querySelector({json.dumps(selector)}) || {{}}).{prop}?.includes({json.dumps(words)})"
