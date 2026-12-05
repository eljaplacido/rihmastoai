"""FR-SWM2-AC-12 and AC-13 in a real browser: an ended Claude Code session's drawer offers Resume headless with the
exact command; the instruction typed, confirmed, it starts a console job and the Console view follows it; OpenCode's
sessions show as their own lanes. Dark at 1440 px, light at 390 px; no console error, failed request or CSP violation.
Skipped when Chrome is not installed. Written for the integrator: run with the browser suites.
"""

import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_ui import AgentConnectUi  # noqa: E402


class SwarmResumeUiTest(AgentConnectUi):
    minutes_ago = 120          # the session ended two hours ago

    @classmethod
    def more_world(cls) -> None:
        store = cls.tmp / "xdg" / "opencode" / "storage"
        now = time.time() * 1000
        (store / "session" / "prj_1").mkdir(parents=True)
        (store / "session" / "prj_1" / "ses_ab12cd34ef56.json").write_text(json.dumps(
            {"id": "ses_ab12cd34ef56", "title": "Polish the booking page", "directory": str(cls.folder),
             "time": {"created": now - 600_000, "updated": now - 60_000}}), encoding="utf-8")
        cls.found = mock.patch("kernel.session_resume.FIND", lambda name: "/usr/local/bin/" + name)
        cls.found.start()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "found", None):
            cls.found.stop()
        super().tearDownClass()

    def test_FR_SWM2_AC_13_resume_headless_shows_the_command_and_follows_the_job_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("OpenCode's session is its own lane")
        self.open_swarm(pid, "!!document.querySelector('[data-key^=\"sw-lead:opencode:\"]')")
        self.assertIn("Polish the booking page", b.eval("document.querySelector('.sw-view').textContent"))
        self.step("the ended session offers Resume headless with its command")
        self.open_drawer()
        b.click('[data-key="td:sw-drawer-headless"]', what="Resume headless")
        self.modal_has("claude --resume", "the exact command")
        b.type('[data-key="sw-headless-text"]', "run the loan form tests again")
        self.fits()
        b.click('[data-key="sw-headless-go"]', what="Resume headless")
        self.toast("resumes headless", "a console job")
        b.wait("location.hash.endsWith('/console')", "the Console view")
        self.theme("light", "Light")
        self.size(390, 844)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
