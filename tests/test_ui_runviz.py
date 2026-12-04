"""FR-VIZ3 in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

Tool loans' Ledger shows its activity as a figure: the chain's verdict on top, records per day stacked by kind, and
the decisions as lanes per accountable person; the Table toggle shows the same as a table, and a decision's mark
opens the drill drawer. Health's Audits & evals shows one tile per audit (not run yet says so, never a line from one
point). Dark at 1440 px, then light at 390 px; no console error, failed request or CSP violation, every control named.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pru_ui_base import PruUiCase  # noqa: E402

from kernel.canon import Canon  # noqa: E402

FIG = '[data-figure="ledger"]'


class RunVizUiTest(PruUiCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        c = Canon(cls.project)
        card = c.card("change", "Show overdue loans first", refs={})
        c.decide(card["id"], "accept", person="Aino Example", persona="product_owner", reason="agreed in review")

    def test_FR_VIZ3_AC_2_the_ledger_and_the_audits_as_figures_with_their_tables_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the ledger's activity, dark and wide")
        self.open_view(pid, "ledger", FIG + " .viz.columns", "the ledger's columns")
        self.assertIn("chain intact", self.text(FIG))
        b.click(FIG + " details.viz-twin summary", what="Table")
        b.wait(f"!!document.querySelector('{FIG} details.viz-twin[open] table')", "the table twin")
        b.click(FIG + " .tl-m", what="a decision's mark")
        self.drawer_open("the decision's drawer")
        self.drawer_closed()
        self.fits()
        self.step("Audits & evals, light and narrow")
        self.light_and_narrow()
        self.open_view(pid, "checks", '[data-figure="evals"] .smx', "the audits' tiles")
        self.assertTrue(b.eval("document.querySelectorAll('[data-figure=\"evals\"] .smx-t').length >= 1"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
