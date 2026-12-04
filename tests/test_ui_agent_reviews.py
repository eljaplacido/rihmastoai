"""FR-ARV2-AC-9 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

A business owner opens a project's Agent reviews, starts a review by codex, opens its hand-off brief (the review's
section, the CI's test command, no Run-it button), pastes a Markdown findings report (one evidence missing, one a
link), sees the findings ranked with their evidence verdicts, chooses the critical and high ones and accepts them into
change cards, dismisses one with a reason, and files a mis-filed defect card as a review. On a fresh page Ask Rihma's
"what did RW-0001 find?" proposes accepting before the view was ever opened. Dark at 1440 px, then light at 390 px;
after every step no console error, failed request or CSP violation, every control named, nothing wider than the
screen. Nothing connects anywhere. Skipped when Chrome is not installed.
"""

import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import agent_review_fakes as fx  # noqa: E402
import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from factory_fakes import isolated_routing  # noqa: E402
from test_ui_asks import has  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import agent_review as ar  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.change import submit, triage  # noqa: E402
from kernel.store import Factory, write_json  # noqa: E402

SPEC = {"requirements": [{"id": "FR-2", "statement": "A customer is refunded when an order is cancelled",
                          "provenance": "customer-confirmed", "acceptance": []}]}


class AgentReviewsUiTest(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-arv-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        self.factory = Factory(self.tmp / "home")
        self.project = fx.repo_project(self.factory)
        write_json(self.project.path("spec.json"), SPEC)
        card = submit(self.project, persona="business_owner", person=shaped.PERSON, kind_hint="defect",
                      text="Please audit the refund flow for SQL injection")
        triage(self.project, card["id"], model=None)
        self.misfiled = card["id"]
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def view(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.project.pid}/agent_reviews"})
        b.wait("!!document.querySelector('#arv-text')", "the Agent reviews view")

    def ask(self, question: str) -> None:
        b = self.browser
        if not b.eval("!document.querySelector('#assistant').hidden"):
            narrow = b.eval("window.innerWidth < 600")      # the bottom bar's Ask stands in for the button, narrow
            b.click("#bb-ask" if narrow else "#assistant-fab", what="Ask Rihma")
        b.eval("document.querySelector('#as-q').value = ''; true")
        b.type("#as-q", question)
        b.click("#as-send", what="Send")

    def start_and_hand_off(self) -> None:
        b = self.browser
        b.type("#arv-text", "Audit the refund flow for swallowed errors and secrets in logs")
        b.eval("(() => { const s = document.querySelector('#arv-to'); s.value = 'codex';"
               " s.dispatchEvent(new Event('change', {bubbles: true})); return true; })()")
        b.click('[data-key="arv:start"]', what="Hand it to the agent")
        b.wait(has("[data-control=\"agent_reviews_list\"]", "RW-0001"), "the review, started")
        self.assertEqual([r["id"] for r in ar.listed(self.project)], ["RW-0001"])
        self.step("the brief, dark, 1440")
        b.click('[data-key="arv-hand:RW-0001"]', what="Hand off")
        b.wait("(document.querySelector('#ho-brief') || {}).textContent?.includes('## The review RW-0001')",
               "the brief with the review's section")
        brief = b.eval("document.querySelector('#ho-brief').textContent")
        self.assertIn("`pytest -q` in api", brief)
        self.assertIn("read-only", brief)
        b.wait("!!document.querySelector('[data-key=\"ho-copy\"]')", "the brief's buttons")
        self.assertFalse(b.eval("!!document.querySelector('[data-key=\"ho-run\"]')"))
        b.key("Escape", 27)

    def report_and_decide(self) -> None:
        b = self.browser
        self.step("the report, dark, 1440")
        b.eval("document.querySelector('.arv-report').open = true; true")
        b.type("#arv-report-RW-0001", fx.REPORT_MD)
        b.click('[data-key="arv-paste:RW-0001"]', what="File the findings report")
        b.wait("document.querySelectorAll('.arv-f').length === 4", "the four findings")
        order = b.eval("[...document.querySelectorAll('.arv-f')].map((x) => x.dataset.severity)")
        self.assertEqual(order, ["critical", "high", "medium", "low"])
        self.assertIn("not found",
                      b.eval("document.querySelector('[data-key=\"arv-finding:RW-0001:F2\"]').textContent"))
        self.assertIn("not measured",
                      b.eval("document.querySelector('[data-key=\"arv-finding:RW-0001:F4\"]').textContent"))
        self.step("accept critical and high, dark, 1440")
        b.click('[data-key="arv-high:RW-0001"]', what="Choose critical and high")
        b.click('[data-key="arv-accept:RW-0001"]', what="Accept selected")
        b.wait(has('[data-key="arv-finding:RW-0001:F2"]', "accepted as C-"), "the critical one accepted")
        b.wait(has('[data-key="arv-finding:RW-0001:F1"]', "accepted as C-"), "the high one accepted")
        origins = [c["payload"].get("origin", {}).get("review") for c in Canon(self.project).cards(kind="change")]
        self.assertEqual(origins.count("RW-0001"), 2)
        self.step("dismiss one, dark, 1440")
        b.eval("document.querySelector('#arv-f-RW-0001-F3').checked = true; true")
        b.type("#arv-reason-RW-0001", "the README is out of scope for this audit")
        b.click('[data-key="arv-dismiss:RW-0001"]', what="Dismiss selected")
        b.wait(has('[data-key="arv-finding:RW-0001:F3"]', "dismissed"), "the low one dismissed")

    def test_FR_ARV2_AC_9_reviews_findings_and_decisions_in_chrome_dark_wide_and_light_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("business_owner")
        self.theme("dark", "Dark")
        self.step("start a review, dark, 1440")
        self.view()
        self.start_and_hand_off()
        self.report_and_decide()
        self.step("refile a mis-filed defect, dark, 1440")
        b.wait(f"!!document.querySelector('[data-key=\"arv-suggest:{self.misfiled}\"]')",
               "Filed as a defect by mistake?")              # the card's id names its heading (arv-suggest-h)
        b.click(f'[data-key="arv-refile:{self.misfiled}"]', what="File as a review instead")
        b.wait(has("[data-control=\"agent_reviews_list\"]", "RW-0002"), "the second review")
        self.assertEqual(Canon(self.project).get_card(self.misfiled)["state"], "withdrawn")
        self.step("Ask Rihma on a fresh page, light, 390")
        self.theme("light", "Light")
        self.narrow()
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.project.pid}/overview"})
        b.wait("(document.querySelector('main') || {}).textContent?.includes('Webshop')",
               "the project's overview")    # a project's overview has no widget grid
        self.ask("what did RW-0001 find?")
        b.wait(has("#as-log", "4 findings"), "the findings, said")
        self.step("the view, light, 390")
        self.view()
        b.wait(has("[data-control=\"agent_reviews_list\"]", "RW-0001"), "the reviews, narrow")
        self.step("done")
        self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
