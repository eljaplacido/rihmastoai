"""FR-DEV1-AC-8 in the browser: the developer briefing on the Board lists the commits made outside a hooked session.

A team's repository on this machine is attached (as tests/test_devbrief_commits.py builds it): a commit before the
window, one inside a recorded Claude Code session and a plain commit on feature/late-fees nobody's hook recorded.
The Board's briefing shows "Commits outside a session" with only the plain commit, its task code and branch, and the
link to the Trace's hooks; Ask Rihma's "what's next in development?" says it with the next step.

No step leaves a console error, a failed request or a CSP violation. Skipped when Chrome or git is missing.
"""

import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_devbrief_commits import DEV, commit, git  # noqa: E402
from test_ui_drive import Browser, QuietRunner  # noqa: E402
from ui_roles_base import READY, RolesUiCase  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import devsessions  # noqa: E402
from kernel.attach import attach  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402


class UiDevbriefCommitsTest(RolesUiCase):
    def setUp(self):    # its own home with a repository, not the demo's
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-outside-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes"),
                                               "GNOMON_CMD": str(self.tmp / "no-such-gnomon")})
        patcher.start()
        self.addCleanup(patcher.stop)
        repo = self.tmp / "loans"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        commit(repo, "a.txt", "T-001 the first loan screen", "2026-10-05T10:00:00+00:00")
        self.factory = Factory(self.tmp / "home", clock=FixedClock())
        self.project = attach(self.factory, "Tool store loans", repo=repo, **DEV)
        start = commit(repo, "b.txt", "T-002 a loan is returned", "2026-11-20T10:00:00+00:00")
        devsessions.record(self.project, harness="claude-code", event="start", session="s-1", head=start, **DEV)
        self.inside = commit(repo, "c.txt", "T-002 returned loans are counted", "2026-11-20T11:00:00+00:00")
        devsessions.record(self.project, harness="claude-code", event="end", session="s-1", head=self.inside, **DEV)
        git(repo, "checkout", "-q", "-b", "feature/late-fees")
        self.plain = commit(repo, "d.txt", "T-003 late fees are charged", "2026-11-21T09:00:00+00:00")
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)

    def test_FR_DEV1_AC_8_the_briefing_lists_the_commits_outside_a_session(self):
        b = self.browser
        self.step("the developer's briefing on the Board")
        self.sign_in("developer")
        pid = self.project.pid
        self.go(f"#/p/{pid}/board", READY.format(v="board"), "the Board")
        b.wait("!!document.querySelector('[data-key=\"dev:outside\"]')", "Commits outside a session")
        self.assertTrue(self.has(f'.dv-outside [data-commit="{self.plain[:8]}"]'))
        self.assertFalse(self.has(f'.dv-outside [data-commit="{self.inside[:8]}"]'))
        row = self.text(f'.dv-outside [data-commit="{self.plain[:8]}"]')
        for said in ("T-003", "feature/late-fees"):
            self.assertIn(said, row)
        self.assertTrue(self.has('[data-key="dev:outside-hooks"]'))
        self.step("ask Rihma what is next")
        self.assertIn("outside a hooked session", self.ask("what's next in development?"))
        self.step("done")


if __name__ == "__main__":
    unittest.main()
