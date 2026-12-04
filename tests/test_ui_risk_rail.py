"""The risk matrix, the pipeline rail and Telegram replies, in a real browser (FR-ITR1 AC-1, AC-2, AC-6; M-012).

A fixture home holds one project with a recorded assessment (tests/test_assess.py's poor repository, assessed by rule
without the scanner), an enabled check that failed, a failed production release, and an open ask put to the developer
with a Telegram reply naming it. A developer opens:

- the Assessment view: the risk matrix is a table with a caption; a non-zero cell is a button, and pressing it leaves
  only that cell's perspective shown;
- the Releases view: the pipeline rail's five stops come from the records (Health failing, Production failing);
- People in the loop: the ask says 1 Telegram reply, and Accept as answer answers it, signed (the toast says so and
  the ask reads answered via telegram).

Checked at 1440 and 390 pixels: nothing sideways, every control named, no console error, failed request or CSP
violation. Skipped when Chrome is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import contextlib
import json
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_assess import fixture_repo, mirrored, no_scanner  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402
from ui_square_acts import SquareActsUi  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import assess, hitl, telegram_threads  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Example"

class RiskRailUiTest(unittest.TestCase):
    check = SquareActsUi.check
    sign_in = SquareActsUi.sign_in
    toast = SquareActsUi.toast
    phone = SquareActsUi.phone

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-itr-ui-")).resolve()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock("2026-12-03T12:00:00Z"))
        cls.p = mirrored(cls.factory, "Orders", fixture_repo("poor", cls.tmp / "src"))
        cls.p.update_meta(maturity="production")
        assess.assess(cls.p, person="Pia", persona="product_owner", which=no_scanner)
        cls.p.write("checks.json", {"enabled": {"ci": {"kind": "ci"}}})
        cls.p.write("checks/results.json", {"ci": [{"at": "2026-12-03T10:00:00Z", "verdict": "failed"}]})
        cls.p.path("releases").mkdir(parents=True, exist_ok=True)
        (cls.p.path("releases") / "1.json").write_text(json.dumps(
            {"release": 1, "maturity": "production", "state": "failed", "failed_step": "deploy:production",
             "revision": "abc1234", "steps": []}), encoding="utf-8")
        cls.ask = hitl.ask(cls.p, text="Is the export ready for review?", to_persona="developer", person="Pia",
                           persona="product_owner")["id"]
        telegram_threads.on_message(cls.factory, cls.p, {"chat": {"id": -1001234567890}}, "@rita",
                                    f"{cls.ask} yes, it reads well")
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-data")
        self.addCleanup(self.browser.close)

    def go(self, route: str, ready: str, what: str) -> None:
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        self.browser.wait(ready, what, 40)

    def test_FR_ITR1_AC_1_the_matrix_cell_lists_only_its_findings(self):
        self.sign_in(persona="developer", person=PERSON)
        pid = self.p.pid
        self.go(f"#/p/{pid}/assessment", "!!document.querySelector('[data-key=\"as-risk-matrix\"]')", "the matrix")
        b = self.browser
        self.assertTrue(b.eval("!!document.querySelector('.as-matrix caption')"), "the table has a caption")
        key = b.eval("document.querySelector('[data-control=\"as_risk_cell\"]').dataset.key")
        persp = key.split(":")[2]
        b.click(f'[data-key="{key}"]', what="a non-zero cell of the matrix")
        b.wait(f"[...document.querySelectorAll('.as-persp')].every((c) => c.hidden === (c.id !== 'as-p-{persp}'))",
               "only that perspective shown")
        self.check("the Assessment view with one cell's findings")
        b.click('[data-key="as-risk-all"]', what="Show all findings")
        self.phone("the Assessment view's risk matrix")

    def test_FR_ITR1_AC_2_the_rail_reads_the_records(self):
        self.sign_in(persona="developer", person=PERSON)
        self.go(f"#/p/{self.p.pid}/releases", "!!document.querySelector('[data-key=\"rail:production\"]')", "the rail")
        b = self.browser
        self.assertEqual(b.eval("document.querySelector('[data-key=\"rail:health\"]').dataset.state"), "failing")
        self.assertEqual(b.eval("document.querySelector('[data-key=\"rail:production\"]').dataset.state"), "failing")
        self.check("the Releases view's pipeline rail")
        self.phone("the Releases view's pipeline rail")

    def test_FR_ITR1_AC_6_a_telegram_reply_is_accepted_as_the_answer_signed(self):
        self.sign_in(persona="developer", person=PERSON)
        self.go(f"#/p/{self.p.pid}/loop", f"!!document.querySelector('[data-key=\"tg-replies:{self.ask}\"] button')",
                "the Telegram reply on the ask")
        self.check("People in the loop with a Telegram reply")
        self.browser.click('[data-control="telegram_reply_accept"]', what="Accept as answer")
        self.toast("answered")
        item = hitl.get(self.p, self.ask)
        self.assertEqual((item["state"], item["answers"][-1]["via"], item["answers"][-1]["person"]),
                         ("answered", "telegram", PERSON))
        self.phone("People in the loop after accepting")


if __name__ == "__main__":
    unittest.main()
