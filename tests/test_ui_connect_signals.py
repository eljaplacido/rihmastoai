"""The Square's sources on Connections, in a real browser (FR-CNX1-AC-8, FR-CNX1-AC-9; M-247).

The game's collected reports are a connection of the kind Feedback sources (the Square): Test reads it now, its
drawer has Stop collecting and Open on the Square; the Telegram group that needs IT is listed as waiting. Stop
collecting asks first, then the source reads off. Checked at 1440 and 390 pixels: nothing sideways, every control
named, no console error, failed request or CSP violation.

Written for the integrator; skipped when Chrome or git is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_acts import DRAWER  # noqa: E402
from ui_square_tools import IT, SquareToolsUi  # noqa: E402


class ConnectSignalsUiTest(SquareToolsUi):
    def connections(self, sid: str) -> None:
        b = self.browser
        self.sign_in(persona="it", person=IT["person"])
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/connections"})
        b.wait(f"!!document.querySelector('[data-key=\"cn-test:{sid}\"]')", "the Square's source on Connections", 60)

    def test_FR_CNX1_AC_8_a_square_source_is_a_connection_with_test_and_stop_collecting(self):
        b = self.browser
        sid = f"signal:{self.game.pid}:SS-1"
        self.connections(sid)
        self.assertIn("Feedback sources (the Square)", b.eval("document.querySelector('#main').textContent"))
        b.click(f'[data-key="cn-test:{sid}"]', what="Test")
        self.toast("signals read")
        b.wait(f"!!document.querySelector('[data-key=\"cn-test:{sid}\"]')", "the Square's source after Test")
        b.eval(f"(() => {{ const t = document.querySelector('[data-key=\"cn-test:{sid}\"]'); const box = "
               "t.closest('li') || t.parentElement; const name = Array.from(box.querySelectorAll('button'))"
               ".find((x) => x !== t && !x.dataset.key); (name || box.querySelector('button')).click(); return true; })()")
        text = b.wait(DRAWER, "the source's drawer")
        self.assertIn("Stop collecting", text)
        self.assertIn("Open on the Square", text)
        self.check("the square source's drawer")
        self.close_drawer()
        b.click(f'[data-key="cn-off:{sid}"]', what="Stop collecting")
        b.click(f'[data-key="cn-off-ok:{sid}"]', what="Yes, stop collecting")
        self.toast("Stopped collecting")
        self.phone("connections after stop collecting")

    def test_FR_CNX1_AC_9_a_place_that_needs_it_is_waiting_with_why(self):
        b = self.browser
        self.connections(f"signal:{self.game.pid}:SS-1")
        b.wait("document.querySelector('#main').textContent.includes('a Telegram group')", "the waiting Telegram group")
        self.check("connections with a waiting place")


if __name__ == "__main__":
    unittest.main()
