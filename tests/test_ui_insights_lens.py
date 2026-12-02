"""Insights per persona in a real browser (FR-INS2-AC-6; FB-0017, FB-0022, FB-0014 for Insights, Home and Projects).

A fixture home holds a small game adopted from a local repository (its parts, a multiplayer server, Terraform
environments, an open issue at the ford) and a project built here with no code. A developer opens Insights on the
tester's lens: every project is answered, the play-test map of the game puts the ford first, a row opens its
behaviours and issues in the drill drawer, and a play-test is recorded, signed. The project with no source says how
to map one. On IT's lens the game's parts are listed with whether a check watches them, and "Set it up for me"
applies the fix that builds its IT checks from what it runs. The Projects page has a strip per project, Home and the
Overview show now vs should. Checked at 1440 and 390 pixels: nothing scrolls sideways, every control has a name, no
console error, failed request or CSP violation.

Skipped when Chrome or git is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import contextlib
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Virtanen"
FITS = "document.documentElement.scrollWidth <= window.innerWidth"
NAMED = ("(() => { const bad = []; document.querySelectorAll('#main button, #main a[href], #main summary,"
         " #td-drawer[open] button, #td-drawer[open] a[href]').forEach((el) => {"
         " if (!el.getClientRects().length) return;"
         " const name = el.getAttribute('aria-label') || el.textContent.trim() || el.title;"
         " if (!name) bad.push(el.outerHTML.slice(0, 90)); }); return bad; })()")
DRAWER = "(() => { const d = document.querySelector('#td-drawer[open]'); return d ? d.innerText : ''; })()"
CARDS = "Array.from(document.querySelectorAll('.lq')).map((x) => x.dataset.question)"


class InsightsLensUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome or git is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-lens-ui-")).resolve()
        cls.lanes_env = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")
        fx.clear()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        cls.game = fx.game(cls)
        cls.plain = fx.plain(cls)
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        fx.clear()
        if cls.lanes_env is None:
            os.environ.pop("GF_LANES", None)
        else:
            os.environ["GF_LANES"] = cls.lanes_env
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-lens")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def check(self, where: str) -> None:
        b = self.browser
        b.eval("1")
        time.sleep(0.3)
        self.assertEqual(b.problems, [], f"console errors or failed requests during {where}")
        self.assertEqual(b.violations(), [], f"CSP violations during {where}")
        self.assertTrue(b.eval(FITS), f"{where} scrolls sideways")
        self.assertEqual(b.eval(NAMED), [], f"{where}: a control without a name")
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            b.screenshot(self.shots / f"lens-{where.replace(' ', '-')}.png")

    def go(self, route: str, ready: str, what: str) -> None:
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        self.browser.wait(ready, what)

    def drawer(self, needle: str, what: str) -> str:
        return self.browser.wait(f"(() => {{ const t = {DRAWER}; return t.includes({needle!r}) ? t : ''; }})()", what)

    def close_drawer(self) -> None:
        self.browser.eval("document.querySelector('#td-drawer').close()")

    def toast(self, pattern: str, what: str) -> str:
        return self.browser.wait(f"(() => {{ const t = document.querySelector('#status .toast');"
                                 f" return t && /{pattern}/.test(t.textContent) ? t.textContent : ''; }})()", what)

    def test_FR_INS2_AC_6_lenses_answer_every_project_drill_to_records_record_a_play_test_and_set_it_up(self):
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-developer"]', what="the developer persona")
        b.click("#pp-done", what="Done")

        # the tester's lens across projects: its three questions, the game first, now vs should for both projects
        self.go("#/insights?lens=end_user", "document.querySelectorAll('.lq').length === 3 && "
                "document.querySelectorAll('.lq-nvs .nvs-row').length === 2", "the tester's lens")
        self.assertEqual(b.eval(CARDS), ["play", "open_issues", "build"])
        play = b.eval("document.querySelector('[data-question=play]').innerText")
        self.assertIn(fx.TITLE, play)
        self.assertIn("ford", play)
        rows = b.eval("Array.from(document.querySelectorAll('.lq-nvs .nvs-row')).map((x) => x.textContent)")
        self.assertEqual(sorted(rows), sorted([fx.TITLE, fx.PLAIN]))
        b.click("[data-question=play] .lq-row", what="the game's row")
        self.drawer("Open its records", "the row's drawer")
        self.check("the tester lens 1440")
        self.close_drawer()

        # the game's play-test map: the ford first, its behaviours and issue in the drawer, a play-test recorded
        self.go(f"#/p/{self.game.pid}/insights?lens=end_user", "!!document.querySelector('.pt-row[data-part=ford]')",
                "the play-test map")
        self.assertEqual(b.eval("document.querySelector('.pt-table .pt-row[data-part]').dataset.part"), "ford")
        b.click(".pt-row[data-part=ford]", what="the ford")
        text = self.drawer("Two followers keep up", "the ford's drawer")
        self.assertIn("Followers get stuck at the ford gate", text)
        self.check("the ford's drawer")
        b.click('[data-key="td:pt-row-record"]', what="Record a play-test of it")
        b.wait("!!document.querySelector('#pt-notes')", "the record dialog")
        b.click('[data-key="pt-v:failed"]', what="Failed in play")
        b.type("#pt-notes", "followers stuck at the gate")
        b.click('[data-key="pt-record"]', what="Record it")
        self.toast("recorded", "the play-test recorded")
        rec = self.game.ledger().of_kind("playtest_recorded")[-1]["event"]["payload"]
        self.assertEqual((rec["subsystem"], rec["verdict"], rec["person"]), ("ford", "failed", PERSON))
        b.wait("(() => { const r = document.querySelector('.pt-row[data-part=ford]'); return r && /Failed in play/.test(r.textContent); })()",
               "the ford played since")

        # a project with no source says so and how to map one
        self.go(f"#/p/{self.plain.pid}/insights?lens=end_user", "!!document.querySelector('[data-panel=playtest] .nm-box')",
                "the empty play-test map")
        said = b.eval("document.querySelector('[data-panel=playtest]').innerText")
        self.assertIn("Map where it states its behaviours", said)
        self.check("the empty play-test map")

        # IT's lens on the game: what it runs, a part's drawer, and Set it up for me applying the IT types fix
        self.go(f"#/p/{self.game.pid}/insights?lens=it", "!!document.querySelector('.ifr-row') && "
                "!!document.querySelector('[data-key=lq-setup]')", "IT's lens on the game")
        parts = b.eval("Array.from(document.querySelectorAll('.ifr-row')).map((x) => x.innerText).join(' | ')")
        self.assertIn("Nakama", parts)
        self.assertIn("dev · prod · test", parts)
        b.eval("Array.from(document.querySelectorAll('.ifr-row')).find((x) => /Nakama/.test(x.innerText)).click()")
        self.drawer("Container runs as root", "the server's drawer")
        self.check("the server's drawer")
        self.close_drawer()
        b.click('[data-key="lq-setup"]', what="Set it up for me")
        b.wait("!!document.querySelector('[data-key=\"nvs-pick:insights.infra.types\"]')", "the batch dialog")
        b.eval("document.querySelectorAll('input[name=nvs-pick]').forEach((x) => { x.checked = x.value === 'insights.infra.types'; })")
        b.click('[data-key="nvs-confirm"]', what="Set it up")
        self.toast("1 applied", "the fix applied")
        self.assertEqual(self.game.read("itops.json")["types"], ["database", "game", "web_service"])

        # the Projects page, Home and the Overview carry now vs should
        self.go("#/projects", "document.querySelectorAll('.nvs-prow').length === 2", "a strip per project")
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"nvs-setup:" + self.game.pid + "\"]')"))
        self.check("the projects strips")
        self.go("#/home", "!!document.querySelector('.nvs-home .nvs-area')", "now vs should on Home")
        self.go(f"#/p/{self.game.pid}/overview", "!!document.querySelector('.nvs-ov .nvs-prow')", "the Overview strip")
        b.eval("document.querySelector('.nvs-ov .nvs-cell').click()")
        self.drawer("Open its records", "a cell's drawer")
        self.close_drawer()

        # a phone: the same, nothing sideways
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 800, "deviceScaleFactor": 1,
                                                                "mobile": True})
        self.go(f"#/p/{self.game.pid}/insights?lens=end_user", "!!document.querySelector('.pt-row[data-part=ford]')",
                "the play-test map at 390")
        self.check("the play-test map 390")


if __name__ == "__main__":
    unittest.main()
