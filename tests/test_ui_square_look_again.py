"""Look again and Not here, in a real browser (FR-SIG1-AC-12; M-167).

On one project's Square, Look again says nothing new; after a feedback file is committed and synced, it says one new
place found and the testers' drawer lists it. Not here, with why, says Rihma no longer proposes it, and the find
reads dismissed. Checked at 1440 and 390 pixels: nothing sideways, every control named, no console error, failed
request or CSP violation.

Written for the integrator; skipped when Chrome or git is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import signal_fixture  # noqa: E402
from ui_square_tools import SquareToolsUi  # noqa: E402

BETA = '{"id": "b1", "summary": "The mill wheel turns backwards", "found_by": "player", "status": "open"}\n'
NEW = "file:beta/feedback.jsonl"


class SquareLookAgainUiTest(SquareToolsUi):
    def test_FR_SIG1_AC_12_look_again_finds_the_new_place_and_not_here_dismisses_it(self):
        b = self.browser
        self.sign_in()
        self.square()
        b.click('[data-key="sq-look-again"]', what="Look again")
        self.toast("Nothing new")
        repo = self.tmp / "sig-repo-lakeside-village"
        signal_fixture.write(repo, {"beta/feedback.jsonl": BETA})
        signal_fixture.git(repo, "add", "-A")
        signal_fixture.git(repo, "commit", "-q", "-m", "Beta feedback")
        signal_fixture.git(self.game.path("repo.git"), "fetch", "-q", "upstream")
        b.click('[data-key="sq-look-again"]', what="Look again")
        self.toast("1 new place found")
        text = self.open_tile("Testers and playtests")
        self.assertIn("beta/feedback.jsonl", text)
        self.check("the testers' drawer with the new place")
        b.type(f'[data-key="sq-nothere-why:{NEW}"]', "a beta export, not where players talk")
        b.click(f'[data-key="sq-nothere:{NEW}"]', what="Not here")
        self.toast("no longer proposes")
        b.wait("!document.querySelector('#td-drawer[open]')", "drawer closed after not here")
        text = self.open_tile("Testers and playtests")
        self.assertIn("Not here", text)
        self.assertIn("a beta export, not where players talk", text)
        self.assertFalse(b.eval(f"!!document.querySelector('[data-key=\"sq-nothere:{NEW}\"]')"))
        self.assertIn("Collect anyway", b.eval(f"(document.querySelector('[data-key=\"sq-collect:{NEW}\"]') || {{}}).textContent || ''"))
        self.phone("the square after not here")


if __name__ == "__main__":
    unittest.main()
