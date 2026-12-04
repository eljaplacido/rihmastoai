"""Development now in a real browser (FR-DEV3-AC-10): headless Chrome over the DevTools protocol, as
tests/test_ui_drive.py drives it.

A developer opens the top page Development now: the machines strip names this computer and build-server (read over a
fake ssh, never connecting anywhere), the sessions, the window choice; IT issues a relay token (shown once, then never
again), maps an unattributed folder to the project, and the project's Development tab shows the session read there
with "Ask the agent there". A business owner reads the same page in plain words, without tokens or the intake. Dark
and light, 1440 and 390 pixels wide, nothing scrolls sideways and no step leaves a console error, a failed request or
a CSP violation.

Skipped when Chrome is not installed (``RIHMA_CHROME`` names another browser binary).
"""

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

import test_ui_agentobs as obs  # noqa: E402  (the module, so its TestCase is not collected here again)
from devlive_fakes import REMOTE_CWD, ProbeHere, machine, remote_home  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import devlive, devlive_reading, devlive_remote, devlive_tokens  # noqa: E402
from kernel.learn import factory_project  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

READY = ("!!document.querySelector('.dl-view[data-id=\"{v}\"]') && "
         "!(document.querySelector('.dl-body') || {{}}).textContent.includes('Reading development')")


class UiDevliveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-devlive-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.tmp / "person"), "RIHMA_NO_DEVPULL": "1"})
        env.start()
        self.addCleanup(env.stop)
        devlive.clear_cache()
        self.factory = Factory(self.tmp / "home", clock=FixedClock())
        self.p = self.factory.new_project("Shop", mode="mixed", maturity="demo")
        machine(self.factory)
        devlive_reading.set_reading(self.factory, "build-server", on=True, person="Aino", persona="it")
        remote = self.tmp / "remote"
        remote_home(remote, pending_tool=True)
        remote_home(remote, cwd="/home/dev/elsewhere", sid="bbbb0000-0000-4000-8000-000000000001")
        devlive_reading.map_folder(self.p, machine="build-server", path=REMOTE_CWD, person="Aino", persona="it")
        devlive_remote.pull(self.factory, "build-server", runner=ProbeHere(remote), force=True)
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)

    sign_in = obs.UiAgentObsTest.sign_in
    persona = obs.UiAgentObsTest.persona

    def step(self, name: str) -> None:
        if self.browser.step != "start":
            self.check()
        self.browser.step = name

    def check(self) -> None:
        b = self.browser
        b.eval("1")
        time.sleep(0.3)
        self.assertEqual(b.problems, [], f"console errors or failed requests during '{b.step}'")
        self.assertEqual(b.violations(), [], f"CSP violations during '{b.step}'")
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            b.screenshot(self.shots / f"devlive-{b.step.replace(' ', '-')}.png")

    def open_top(self) -> None:
        b = self.browser
        b.eval("location.hash = '#/devlive'; true")
        b.wait(READY.format(v="devlive_all"), "Development now", timeout=30)

    def fits(self, scheme: str, width: int) -> None:
        b = self.browser
        b.eval("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
        self.assertLessEqual(b.eval("document.documentElement.scrollWidth - innerWidth"), 0, (scheme, width))
        spills = b.eval("[...document.querySelectorAll('.dl-view .card, .dl-row, .dl-machine')]"
                        ".filter((c) => c.scrollWidth > c.clientWidth + 1).map((c) => c.className)")
        self.assertEqual(spills, [], (scheme, width))

    def test_FR_DEV3_AC_10_developers_and_it_use_development_now_dark_and_light_at_1440_and_390(self):
        b = self.browser
        self.step("open development now")
        self.sign_in("it")
        self.open_top()
        text = b.eval("document.querySelector('.dl-view').textContent")
        self.assertIn("build-server", text)
        self.assertIn("Read over ssh", text)
        self.assertTrue(b.eval("!!document.querySelector('[data-control=\"devlive_window\"]')"))
        self.step("issue a relay token")
        b.click('[data-key="dl-token-new"]', what="New token")
        b.wait("!!document.querySelector('#modal[open] [data-key=\"dl-token-issue\"]')", "the token dialog")
        b.click('#modal [data-key="dl-token-issue"]', what="Issue the token")
        shown = b.wait("(document.querySelector('#modal[open] .dl-token') || {}).textContent", "the token, once")
        self.assertIn("dr_", shown)
        self.assertTrue(devlive_tokens.listed(self.factory))
        b.eval("document.querySelector('#modal[open]') && document.querySelector('#modal').close(); true")
        self.open_top()
        self.assertNotIn("dr_", b.eval("document.querySelector('.dl-view').textContent"))   # never again
        self.step("map an unattributed folder")
        b.wait("!!document.querySelector('.dl-unattr [data-control=\"devlive_folder\"]')", "the unattributed card")
        b.eval(f"(() => {{ const s = document.querySelector('.dl-unattr select'); s.value = {self.p.pid!r};"
               f" s.dispatchEvent(new Event('change')); return true; }})()")
        b.click('.dl-unattr [data-control="devlive_folder"]', what="This is the project")
        b.wait("!document.querySelector('.dl-unattr') || !document.querySelector('.dl-unattr').textContent"
               ".includes('elsewhere')", "the folder mapped")
        logged = factory_project(self.factory).ledger().records() + self.p.ledger().records()
        self.assertTrue([r for r in logged if r["event"]["kind"] == devlive_reading.MAPPED])
        self.step("the project's development tab")
        b.eval(f"location.hash = '#/p/{self.p.pid}/devlive'; true")
        b.wait(READY.format(v="devlive"), "the project's Development now", timeout=30)
        self.assertTrue(b.eval("!!document.querySelector('[data-control=\"ask_put\"]')"))
        for scheme in ("dark", "light"):
            for width in (1440, 390):
                self.step(f"{scheme} {width}")
                b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": scheme}]})
                b.cmd("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1,
                                                             "mobile": width < 500})
                b.eval("location.reload(); true")
                time.sleep(0.5)
                b.wait(READY.format(v="devlive"), "the page", timeout=30)
                self.assertEqual(b.eval("document.documentElement.dataset.theme"), scheme)
                self.fits(scheme, width)
        self.check()

    def test_FR_DEV3_AC_10_a_business_owner_reads_it_in_plain_words(self):
        b = self.browser
        self.step("a business owner opens development now")
        self.sign_in("business_owner")
        self.open_top()
        self.assertFalse(b.eval("!!document.querySelector('.dl-tokens, .dl-intake')"))
        self.assertIn("build-server", b.eval("document.querySelector('.dl-view').textContent"))
        self.check()


if __name__ == "__main__":
    unittest.main()
