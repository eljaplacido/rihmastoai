"""FR-TM3-AC-9 and AC-10 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

Settings › Where each setting applies: the Gnomon row reads a local release repository's tags by itself (never read
here before) and says the latest (0.6.9) beside the installed one (0.6.7) and that it is behind; a newer tag is read
when Check now is pressed (0.6.11); "Preview for all projects" on the modules row says a change for all projects reaches
one project and that Room bookings keeps its own module set, and changes nothing. Dark at 1440 px, then light at
390 px; after every step no console error, failed request or CSP violation, every control named, nothing wider than
the screen. Skipped when Chrome is not installed.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)

from kernel import gnomon_latest  # noqa: E402
from kernel.lanes import GIT_ID  # noqa: E402
from kernel.modules import set_modules  # noqa: E402

INSTALLED = {"found": True, "version": "0.6.7", "build": "npm", "command": ["gnomon"], "raw": "gnomon/0.6.7+npm"}


class ScopeReachUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        set_modules(cls.other, person="Aino", persona="developer", preset="spec_only", reason="only the plan")
        src = cls.tmp / "gnomon-releases"
        src.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=src, check=True)
        (src / "README.md").write_text("gnomon", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=src, check=True)
        subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "release"], cwd=src, check=True)
        for tag in ("v0.6.7", "v0.6.9", "v0.7.0-rc.1"):
            subprocess.run(["git", "tag", tag], cwd=src, check=True)
        cls.src = src
        cls.patches = [mock.patch.dict(os.environ, {gnomon_latest.SOURCE_ENV: str(src)}),
                       mock.patch("kernel.doctor.gnomon_version", return_value=INSTALLED)]
        for p in cls.patches:
            p.start()
            cls.addClassCleanup(p.stop)

    def open_scope(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/settings"})
        b.wait("!!document.querySelector('[data-control=\"scope_view\"]')", "Where each setting applies")
        b.wait("!!document.querySelector('.sc-row[data-surface=\"gnomon\"]')", "the Gnomon row")
        b.eval("document.querySelectorAll('.sc-fold, .sc-part').forEach((d) => { d.open = true; }); true")

    def test_FR_TM3_AC_9_and_AC_10_gnomon_latest_and_a_change_reach_in_chrome_dark_light_wide_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the Gnomon row reads the release tags by itself, dark and wide")
        self.open_scope()
        b.wait("(document.querySelector('[data-key=\"gn-latest\"]') || {}).textContent?.includes('0.6.9')",
               "the latest release read, unasked")
        said = b.eval("document.querySelector('.gn-latest').textContent")
        self.assertIn("0.6.7 is installed; 0.6.9 is the latest", said)
        self.assertIn("gnomon update", said)
        self.assertNotIn("0.7.0", said)                                            # a pre-release is not the latest
        self.assertEqual(gnomon_latest.cached(self.factory.home)["version"], "0.6.9")
        self.fits()
        self.step("Check now reads a newer tag at once")
        subprocess.run(["git", "tag", "v0.6.11"], cwd=self.src, check=True)
        b.click('[data-key="gn-check"]', what="Check now")
        b.wait("(document.querySelector('[data-key=\"gn-latest\"]') || {}).textContent?.includes('0.6.11')",
               "the newer release read")
        self.assertEqual(gnomon_latest.cached(self.factory.home)["version"], "0.6.11")
        self.step("Preview for all projects on the modules row")
        b.click('[data-key="sc-reach:modules"]', what="Preview for all projects")
        b.wait("!!document.querySelector('.sc-reach[data-surface=\"modules\"] [data-key=\"reach-kept\"]')",
               "who keeps their own")
        said = b.eval("document.querySelector('.sc-reach[data-surface=\"modules\"]').textContent")
        self.assertIn("reaches 1 project(s)", said)
        self.assertIn("Room bookings keeps its own", said)
        self.assertIn("Nothing is changed by this preview", said)
        self.step("light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_scope()
        b.wait("(document.querySelector('[data-key=\"gn-latest\"]') || {}).textContent?.includes('0.6.11')",
               "the kept latest, read again")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
