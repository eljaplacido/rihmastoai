"""FR-ROL1 in the browser: Priorities and Product on a copy of the demo home with the project's own epics.

- Priorities (#/p/<pid>/priorities) shows Do now, Schedule, Delegate and Drop; an assumption due tomorrow is in Do now
  for a product owner and in Delegate after switching the matrix to a developer; the own items with no date are under
  Not measured; an item opens the thing itself;
- a product owner lands on Product: the goals with their roll-up, an epic with nothing measured says Not measured,
  E-1 waits on the product owner to be accepted (its link opens the Board's Epics, and E-1 has Accept on Product
  too), and a suggested link puts R-2 under E-1 with one click, signed;
- Ask Rihma's "what should I do first?" and "how are we doing against our goals?" answer and open the same views;
- at 390 px both views fit the screen.

No step leaves a console error, a failed request or a CSP violation. Skipped when Chrome or git is missing.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_roles_base import READY, RolesUiCase  # noqa: E402

from kernel import epics  # noqa: E402
from kernel.canon import Canon  # noqa: E402

PO = {"person": "Pia Product", "persona": "product_owner"}


class UiRolesViewsTest(RolesUiCase):
    def setUp(self):
        super().setUp()
        self.a = Canon(self.project).add_assumption("Warehouse staff scan every pallet on arrival", "business",
                                                    due_days=1)
        epics.add(self.project, title="Incoming stock is right", goal="Warehouse trusts the stock numbers",
                  requirements=["R-1"], **PO)
        epics.add(self.project, title="Alerts", goal="Warehouse trusts the stock numbers", **PO)

    def test_FR_ROL1_AC_1_priorities_puts_the_work_in_four_quadrants_per_persona(self):
        b = self.browser
        self.step("sign in as a product owner and open Priorities")
        self.sign_in("product_owner")
        pid = self.webhook
        self.go(f"#/p/{pid}/priorities", READY.format(v="priorities") + " && !!document.querySelector('.mx-grid')",
                "Priorities")
        for q in ("do", "schedule", "delegate", "drop"):
            self.assertTrue(self.has(f'.mx-q[data-quadrant="{q}"]'), q)
        self.assertTrue(self.has(f'.mx-q[data-quadrant="do"] [data-item="{self.a["id"]}"]'))
        self.assertTrue(self.has('.mx-nm [data-item="own-s-3"]'))
        self.assertIn("Not measured", self.text(".mx-nm summary"))
        self.step("switch the matrix to a developer")
        b.eval("(() => { const s = document.querySelector('#mx-persona'); s.value = 'developer';"
               " s.dispatchEvent(new Event('change')); return true; })()")
        b.wait(f"!!document.querySelector('.mx-grid[data-persona=\"developer\"] .mx-q[data-quadrant=\"delegate\"]"
               f" [data-item=\"{self.a['id']}\"]')", "the assumption under Delegate for a developer")
        self.step("an item opens the thing itself")
        b.click(f'[data-key="mx-item:{self.a["id"]}"]', what="the assumption")
        b.wait("location.hash.endsWith('/assumptions')", "the Assumptions view")
        self.step("ask Rihma what to do first")
        self.go(f"#/p/{pid}/priorities", READY.format(v="priorities"), "Priorities again")
        self.assertIn("do these first", self.ask("What should I do first?"))
        self.step("at 390 px")
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1,
                                                     "mobile": True})
        self.go(f"#/p/{pid}/priorities", READY.format(v="priorities") + " && !!document.querySelector('.mx-grid')",
                "Priorities at 390 px")
        self.assertLessEqual(b.eval("document.documentElement.scrollWidth"), 391)
        self.step("done")

    def test_FR_ROL1_AC_2_a_product_owner_lands_on_product_and_links_a_suggestion(self):
        b = self.browser
        self.step("a product owner lands on Product")
        self.sign_in("product_owner")
        pid = self.webhook
        self.go(f"#/p/{pid}", READY.format(v="product") + " && !!document.querySelector('.pv-grid')", "Product")
        self.assertIn("Warehouse trusts the stock numbers", self.text(".pv-goals"))
        self.assertIn("1 verified", self.text('[data-key="pv-roll:E-1"]'))
        self.assertIn("Not measured", self.text('[data-key="pv-roll:E-2"]'))
        self.assertIn("accept E-1", self.text('[data-key="pv-waits"]'))
        self.assertTrue(b.eval("document.querySelector('[data-key=\"pv-wait:E-1\"]').getAttribute('href')")
                        .endswith("/board"))                                  # to the Board's Epics, with Accept
        self.assertTrue(self.has('[data-epic="E-1"] [data-key="ep-accept:E-1"]'))    # and Accept on Product too
        self.step("link a suggested requirement")
        b.wait("!!document.querySelector('[data-key=\"pv-link:R-2\"]')", "the suggested link for R-2")
        b.click('[data-key="pv-link:R-2"]', what="Link R-2 under E-1")
        b.wait("!!document.querySelector('[data-epic=\"E-1\"] [data-req=\"R-2\"]')", "R-2 under E-1")
        kept = [e for e in epics.epics(self.project) if e["id"] == "E-1"][0]
        self.assertEqual(kept["requirements"], ["R-1", "R-2"])
        self.step("ask Rihma about the goals")
        self.assertIn("Against the goals", self.ask("How are we doing against our goals?"))
        self.step("at 390 px")
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1,
                                                     "mobile": True})
        self.go(f"#/p/{pid}/product", READY.format(v="product") + " && !!document.querySelector('.pv-grid')",
                "Product at 390 px")
        self.assertLessEqual(b.eval("document.documentElement.scrollWidth"), 391)
        self.step("done")


if __name__ == "__main__":
    unittest.main()
