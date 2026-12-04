"""FR-SET1-AC-13 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

A project's Set up checklist offers the seven more items by one click: as a product owner, dark at 1440 px, the
posture item says which posture is recommended and what it does, and its button applies it, signed; the outputs item
chooses the proposed outputs; Gnomon audits are turned on by a developer. Light at 390 px each of those items reads
"set up". A step whose own path refuses the persona (operations: the posture, the outputs, the agent hub mapping)
says whose it is instead of a button. After every step no console error, failed request or CSP violation, every control named, nothing wider than
the screen. Skipped without Chrome.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from alignment_fixture import make_repo  # noqa: E402
from ui_parity_base import ParityUiCase  # noqa: E402

from kernel.attach import attach  # noqa: E402

ROW = "document.querySelector('[data-key=\"setup-item:{iid}\"]')"
ITEM = "(" + ROW + " || {{textContent: ''}}).textContent"


class SetupMoreUiTest(ParityUiCase):
    def home(self, factory):
        repo = self.tmp / "loans"
        make_repo(repo)
        self.p = attach(factory, "Loans of the tool store", repo=repo, person="Aino Example", persona="developer")

    def item(self, iid: str) -> str:
        return self.browser.eval(ITEM.format(iid=iid))

    def do(self, iid: str) -> None:
        self.browser.click(f'[data-key="setup:{iid}"]', what=f"the {iid} item's button")
        self.browser.wait(f"({ROW.format(iid=iid)} || {{dataset: {{}}}}).dataset.state === 'set_up'", f"{iid} set up")

    def test_FR_SET1_AC_13_the_seven_more_items_are_done_by_one_click_in_chrome(self):
        self.step("sign in as a product owner, dark, 1440")
        self.sign_in("product_owner")
        self.theme("dark", "Dark")
        self.open(f"#/p/{self.p.pid}/overview", "!!" + ROW.format(iid="posture"), "Set up")
        self.assertIn("recommended", self.item("posture"))
        self.step("apply the posture")
        self.do("posture")
        self.assertTrue(self.records(self.p, "posture_changed"))
        self.step("choose the outputs")
        self.do("outputs")
        self.step("gnomon audits, as a developer")
        self.persona("developer")
        self.do("gnomon_audits")
        self.step("light, 390")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{self.p.pid}/overview", "!!" + ROW.format(iid="posture"), "Set up")
        for iid in ("posture", "outputs", "gnomon_audits"):
            self.assertEqual(self.browser.eval(f"{ROW.format(iid=iid)}.dataset.state"), "set_up", iid)
        self.step("done")

    def test_FR_SET1_AC_13_a_step_its_path_refuses_says_whose_it_is_instead_of_a_button(self):
        self.step("sign in as operations")
        self.sign_in("operations")
        self.open(f"#/p/{self.p.pid}/overview", "!!" + ROW.format(iid="posture"), "Set up")
        for iid in ("posture", "outputs", "agent_observability"):
            self.assertFalse(self.browser.eval(f"!!document.querySelector('[data-key=\"setup:{iid}\"]')"), iid)
            self.assertIn("persona", self.browser.eval(
                f"(document.querySelector('[data-setup-may=\"{iid}\"]') || {{textContent: ''}}).textContent"), iid)
        self.step("as a product owner the posture is a button again")
        self.persona("product_owner")
        self.open(f"#/p/{self.p.pid}/overview", "!!document.querySelector('[data-key=\"setup:posture\"]')",
                  "the posture button")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
