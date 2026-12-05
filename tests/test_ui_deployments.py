"""FR-DPL3-AC-8: followed deployments on Destinations in a real browser (headless Chrome over the DevTools protocol).

Over a project that follows one deployment behind a small server on 127.0.0.1 (healthy) and one whose version address
redirects elsewhere (not measured), with a fake gh (kernel/gh_run.py's seam) and a deploy workflow found in its files,
a person opens Destinations, follows a second deployment from Rihmasto's suggestion (its address typed in), checks it
now while that address answers 503, sees it failing with Investigate, opens What changed, and stops following it,
in the dark theme at 1440 px and then the light theme at 390 px. After every step there is no console error, failed
request or Content-Security-Policy violation, every control has a name, nothing is wider than the screen, and the
not measured card is hatched with its reason. Skipped when Chrome is not installed (``RIHMA_CHROME`` names another
browser binary) or git is missing.

Run it alone: ``python -m unittest tests.test_ui_deployments``.
"""

import contextlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import deploy_fakes  # noqa: E402
from deploy_fakes import REPO, FakeGh, Site, gh_answers  # noqa: E402
from test_ui_drive import PERSON, Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import deploy_discover, deploy_follow, gh_run, heal_wiring  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

UNNAMED = """[...document.querySelectorAll('.view-body button, .view-body a[href], .view-body input')]
  .filter((el) => el.getClientRects().length)
  .filter((el) => !((el.getAttribute('aria-label') || '').trim()
                    || (el.labels && [...el.labels].some((l) => l.textContent.trim()))
                    || (el.tagName !== 'INPUT' && el.textContent.trim())))
  .map((el) => el.outerHTML.slice(0, 120))"""
OVERFLOW = "document.documentElement.scrollWidth - window.innerWidth"
FLOWS = [{"file": ".github/workflows/deploy.yml", "environments": ["production"], "deploy_jobs": ["deploy"]}]
DEV = deploy_fakes.PERSON
ORIGIN = {"slug": REPO, "url": f"https://github.com/{REPO}", "source": "its mirror's upstream"}


def card(name: str) -> str:
    return f"document.querySelector('[data-key=\"dpl:{name}\"]')"


class DeploymentsUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is needed for the project's mirror")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-dpl-")).resolve()
        cls.patches = [mock.patch.dict(gh_run.RUNNER, {"gh": FakeGh(gh_answers())}),
                       mock.patch("kernel.project_origin.github_repo", return_value=ORIGIN),
                       mock.patch.object(deploy_discover, "_workflows", return_value=FLOWS)]
        for p in cls.patches:
            p.start()
        deploy_discover.forget()
        cls.site, cls.other = Site(), Site()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        cls.project = cls.factory.new_project("Webshop", mode="mixed", maturity="production")
        for name, url, reader in (("web-prod", cls.site.url("/"), cls.site.url("/version.json")),
                                  ("old-site", None, cls.site.url("/moved"))):
            deploy_follow.follow(cls.project, {"name": name, "environment": "production" if name == "web-prod"
                                               else "staging", "url": url, "private": True,
                                               "readers": [{"kind": "version_url", "url": reader}]},
                                 person=DEV, persona="developer")
            cstore.run(cls.project, f"deployment:{name}", person=DEV, persona="developer")
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "server", None):
            cls.server.shutdown()
            cls.server.server_close()
            cls.thread.join(5)
        for site in (getattr(cls, "site", None), getattr(cls, "other", None)):
            if site is not None:
                site.stop()
        for p in getattr(cls, "patches", []):
            p.stop()
        deploy_discover.forget()
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-dpl")
        self.addCleanup(self.browser.close)

    def step(self, name: str) -> None:
        if self.browser.step != "start":
            self.check()
        self.browser.step = name

    def check(self) -> None:
        b = self.browser
        b.eval("1")
        time.sleep(0.3)
        b.eval("1")
        self.assertEqual(b.problems, [], f"console errors or failed requests during '{b.step}'")
        self.assertEqual(b.violations(), [], f"CSP violations during '{b.step}'")
        if os.environ.get("RIHMA_UI_SHOTS"):
            shots = Path(os.environ["RIHMA_UI_SHOTS"])
            shots.mkdir(parents=True, exist_ok=True)
            b.screenshot(shots / f"deployments-{b.step.replace(' ', '-').replace(',', '')}.png")

    def fits_and_named(self) -> None:
        b = self.browser
        self.assertEqual(b.eval(UNNAMED), [], f"controls without a name during '{b.step}'")
        self.assertLessEqual(b.eval(OVERFLOW), 0, f"the page is wider than the screen during '{b.step}'")

    def theme(self, mode: str, label: str) -> None:
        b = self.browser
        b.click("#theme", what="Theme")
        b.click("#menu-pop .menu-item", text=label, what=f"{label} in the theme menu")
        b.wait(f"document.documentElement.dataset.theme === {json.dumps(mode)}", f"the {mode} theme")

    def sign_in(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') "
               "&& !!document.querySelector('#grid .widget')", "the signed-in dashboard")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-it"]', what="the IT persona")
        b.click("#pp-done", what="Done in the person menu")
        b.wait(f"document.querySelector('#pc-name').textContent === {json.dumps(PERSON)}", "the person chip")

    def toast(self, words: str, what: str) -> None:
        b = self.browser
        b.wait(f"(document.querySelector('#status') || {{}}).textContent.includes({json.dumps(words)})", what)
        b.click("#status .toast .icon-btn", what="Dismiss on the message")
        b.wait("!document.querySelector('#status .toast')", "the message dismissed")

    def open_destinations(self) -> None:
        b, pid = self.browser, self.project.pid
        b.eval(f"location.hash = '#/p/{pid}/overview'; true")
        b.wait("!!document.querySelector('[data-control=\"destinations_where\"]')", "the overview")
        b.eval(f"location.hash = '#/p/{pid}/destinations'; true")
        b.wait(f"!!{card('web-prod')}", "the followed deployments panel")

    def test_FR_DPL3_AC_8_a_person_follows_checks_reads_changes_and_stops_dark_wide_and_light_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the followed deployments, dark and wide")
        self.open_destinations()
        self.assertEqual(b.eval(f"{card('web-prod')}.dataset.state"), "healthy")
        self.assertEqual(b.eval(f"{card('old-site')}.dataset.state"), "not measured")
        self.assertIn("redirects", b.eval(f"{card('old-site')}.querySelector('.dpl-nm-box').textContent"))
        self.assertIn("repeating-linear-gradient", b.eval(f"getComputedStyle({card('old-site')}).backgroundImage"))
        self.assertIn("This project", b.eval("document.querySelector('[data-key=\"dpl-scope\"]').textContent"))
        self.fits_and_named()
        self.step("follow from a suggestion")
        b.click('[data-key="dpl-suggest-use:0"]', what="Follow this on the suggestion")
        b.wait("!!document.querySelector('[data-key=\"dpl-form\"]')", "the Follow form, filled in")
        self.assertEqual(b.eval("document.querySelector('[data-key=\"dpl-name\"]').value"), "production")
        b.type('[data-key="dpl-url"]', self.other.url("/"))
        b.click('[data-key="dpl-private"]', what="On a private network")
        b.click('[data-key="dpl-save"]', what="Follow it")
        self.toast("Following production", "the deployment followed")
        b.wait(f"!!{card('production')}", "the new card")
        self.fits_and_named()
        self.step("check now while it answers 503")
        self.other.status = 503
        b.click('[data-key="dpl-check:production"]', what="Check now on production")
        self.toast("production: failed", "the reading")
        heal_wiring.sweep(self.factory)
        self.open_destinations()
        b.wait(f"{card('production')}?.dataset.state === 'failing'", "production failing")
        b.wait("!!document.querySelector('[data-key=\"dpl-inv:production\"]')", "Investigate on the failing card")
        self.fits_and_named()
        self.step("what changed")
        b.click('[data-key="dpl-changes:production"]', what="What changed on production")
        b.wait("!document.querySelector('#dpl-drawer-production').hidden && "
               "document.querySelector('#dpl-drawer-production').textContent.includes('drift')", "what changed, read")
        self.step("light and narrow")
        self.theme("light", "Light")
        b.cmd("Emulation.setDeviceMetricsOverride",
              {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
        b.wait("window.innerWidth === 390", "the narrow screen")
        time.sleep(0.3)
        self.fits_and_named()
        self.assertEqual(b.eval("new Set([...document.querySelectorAll('.dpl-card')]"
                                ".map((c) => c.getBoundingClientRect().left)).size"), 1)            # one column
        self.step("stop following, narrow")
        b.click('[data-key="dpl-unfollow:production"]', what="Stop following production")
        b.click('[data-key="dpl-unfollow:production"]', what="Confirm: stop following")
        self.toast("Stopped following production", "stopped")
        b.wait(f"!{card('production')}", "the card gone")
        self.assertIsNone(deploy_follow.get(self.project, "production"))
        said = [r["event"]["payload"] for r in self.project.ledger().of_kind("deployment_unfollowed")]
        self.assertEqual((said[-1]["deployment"], said[-1]["person"]), ("production", PERSON))
        self.fits_and_named()
        self.check()


if __name__ == "__main__":
    unittest.main()
