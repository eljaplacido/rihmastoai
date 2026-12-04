"""The Square's one flow, in a real browser (FR-SIG1-AC-4; M-171).

One flow strip and no count-only lanes; Said back filters the stream to the signals told, the line under the strip
says the median days to fixed (or not measured), fixed outside Rihmasto and fixed not said back yet, and that link
shows exactly those. Checked at 1440 and 390 pixels: nothing sideways, every control named, no console error, failed
request or CSP violation.

Written for the integrator; skipped when Chrome or git is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_tools import SquareToolsUi  # noqa: E402


class SquareFlowUiTest(SquareToolsUi):
    def test_FR_SIG1_AC_4_one_flow_strip_and_the_told_and_untold_links_filter(self):
        b = self.browser
        self.sign_in()
        self.square()
        self.assertEqual(b.eval("document.querySelectorAll('.sqs-flow').length"), 1)
        self.assertFalse(b.eval("!!document.querySelector('.sq-lanes')"))
        more = b.eval("document.querySelector('[data-control=\"square_flow\"].sqs-flow-more').textContent")
        self.assertIn("Median days", more)
        self.assertIn("Fixed outside Rihmasto", more)
        b.click('[data-key="sq-flow:told"]', what="Said back")
        b.wait("location.hash.includes('state=told')", "the told filter")
        self.check("the square filtered to told")
        if b.eval("!!document.querySelector('[data-key=\"sq-flow-untold\"]')"):
            b.click('[data-key="sq-flow-untold"]', what="fixed, not said back yet")
            b.wait("location.hash.includes('state=untold')", "the untold filter")
        self.phone("the square's flow")


if __name__ == "__main__":
    unittest.main()
