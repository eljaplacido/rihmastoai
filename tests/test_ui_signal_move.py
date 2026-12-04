"""Move a signal to its project, in a real browser (FR-SIG1-AC-14; M-174).

A collected signal's drawer has Move: the project it is about and why; the toast names the target, and the signal
counts on the ferry's Square with "moved from" on its drawer. A need logged by hand has About another project? on its
row on the Square. Checked at 1440 and 390 pixels: nothing sideways, every control named, no console error, failed
request or CSP violation.

Written for the integrator; skipped when Chrome or git is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_acts import DRAWER  # noqa: E402
from ui_square_tools import SquareToolsUi  # noqa: E402

from kernel import signals  # noqa: E402

MAP = "SS-1:r2.map-too-dark"


class SignalMoveUiTest(SquareToolsUi):
    @classmethod
    def seed(cls) -> None:
        super().seed()
        cls.held = signals.receive(cls.factory, "Night departures please", channel="manual", source="a call")

    def test_FR_SIG1_AC_14_move_from_a_drawer_and_from_a_held_needs_row(self):
        b = self.browser
        self.sign_in()
        self.square()
        b.click(f'[data-key="sq-sig:{MAP}"]', what=MAP)
        b.wait(DRAWER, "the signal's drawer")
        b.eval(f"(() => {{ const s = document.querySelector('[data-key=\"sq-move-to:{MAP}\"]'); s.value = "
               f"'{self.ferry.pid}'; s.dispatchEvent(new Event('change')); return true; }})()")
        b.type(f'[data-key="sq-move-why:{MAP}"]', "the dark map is the ferry timetable's map")
        b.click(f'[data-key="sq-move:{MAP}"]', what="Move")
        self.toast("Ferry timetable")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/square?project={self.ferry.pid}"
                                       f"&trace=moved:{self.game.pid}/{MAP}"})
        text = b.wait(DRAWER, "the moved signal's drawer on the ferry")
        self.assertIn("Moved here from", text)
        self.assertIn("moved from Lakeside Village", text)
        self.assertNotIn("the reports testers filed on Try it", text)
        self.check("the moved signal's drawer")
        self.close_drawer()
        b.eval("sessionStorage.removeItem('gf.square.scope'); true")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/square"})
        b.wait(f"!!document.querySelector('[data-key=\"sq-move-to:{self.held['id']}\"]')", "the held need's Move")
        b.eval("document.querySelector('details.sig-move').open = true")
        b.eval(f"(() => {{ const s = document.querySelector('[data-key=\"sq-move-to:{self.held['id']}\"]'); s.value = "
               f"'{self.ferry.pid}'; s.dispatchEvent(new Event('change')); return true; }})()")
        b.type(f'[data-key="sq-move-why:{self.held["id"]}"]', "night ferries")
        b.click(f'[data-key="sq-move:{self.held["id"]}"]', what="Move the held need")
        self.toast("is about Ferry timetable")
        self.phone("the square after the moves")


if __name__ == "__main__":
    unittest.main()
