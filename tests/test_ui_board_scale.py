"""FR-OBD1-AC-4 in a real browser (headless Chrome over the DevTools protocol): a Board of thousands of cards.

A project whose kept scan holds 3,500 invented cards over 40 parts (more than the Board's cap of 3,000). The Board
says it shows 3,000 of 3,500, is compact, folds a large Done cell to its count and shows "+N more" per cell; the
person's choices (group, more) are kept on the server, so a reload keeps them, and the note says where they are
kept. Dark at 1440 px, then light at 390 px; after every step no console error, failed request or CSP violation,
every control named, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import board_fakes as bf  # noqa: E402
from board_ui_base import BoardUiCase  # noqa: E402
from test_organic_board_scale import N, many  # noqa: E402


class BoardScaleUiTest(BoardUiCase):
    scanned = False

    @classmethod
    def prepare(cls):
        cls.large = cls.factory.new_project("Large", mode="mixed", maturity="demo")
        bf.scan_doc(cls.large, many(), number=1, cards_found=N)
        p = mock.patch("kernel.fixes_hub.suggest", return_value=[])
        p.start()
        cls.patches.append(p)

    def test_FR_OBD1_AC_4_a_capped_board_stays_usable_and_keeps_the_persons_choices_dark_light_wide_narrow(self):
        b, pid = self.browser, self.large.pid
        self.start()
        self.step("the large Board, dark and wide")
        started = time.monotonic()
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/board"})
        b.wait("!!document.querySelector('.ob-card')", "the large Board's cards")
        self.assertLess(time.monotonic() - started, 10)
        summary = b.eval("document.querySelector('.ob-sum').textContent")
        self.assertIn(f"showing 3000 of {N}", summary)
        self.assertTrue(b.eval("!!document.querySelector('.ob-card.compact')"))          # compact over 30 cards
        b.wait("!!document.querySelector('[data-key^=\"ob-done:\"]')", "a Done cell folded to its count")
        prefs = b.eval("document.querySelector('[data-key=\"ob-prefs\"]').textContent")
        self.assertIn("Kept for you on any browser", prefs)
        self.fits()
        self.step("choices kept on the server")
        self.choose('[data-control="board_group"]', "owner")
        b.wait("!!document.querySelector('.ob-lane[data-group=\"owner-3\"]')", "a swimlane per owner")
        b.eval("document.querySelector('[data-key^=\"ob-more:\"]').click() || true")
        time.sleep(1.0)                                                                  # the save waits 600 ms
        saved = list((Path(self.server.layouts_dir).parent / "board_prefs").glob("*.json"))
        self.assertEqual(len(saved), 1)
        self.step("a reload keeps them, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.eval("window.__beforeReload = 1; true")
        b.cmd("Page.reload", {})
        b.wait("!window.__beforeReload && !!document.querySelector('.ob-lane[data-group=\"owner-3\"]')"
               " && !!document.querySelector('[data-control=\"board_group\"]')", "the owner swimlanes again")
        self.assertEqual(b.eval("document.querySelector('[data-control=\"board_group\"]').value"), "owner")
        self.fits()
        self.check()

    def test_FR_OBD1_AC_4_lane_choices_an_earlier_version_kept_in_this_browser_still_draw_the_board(self):
        """An earlier version kept the open Done cells as a map in "rihma.ob.<pid>"; with no person chosen the Board
        reads that copy in the current shape and still draws (never "could not be read")."""
        b, pid = self.browser, self.large.pid
        key = json.dumps("rihma.ob." + pid)
        self.step("signed in, no person chosen, an earlier version's choices in this browser")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.server.issue_link(600)}"})
        b.wait("!document.documentElement.classList.contains('signed-out')"
               " && !!document.querySelector('#grid .widget')", "the signed-in dashboard")
        old = {"by": "owner", "open": {"owner-3|done": True, "owner-1|done": False}}
        b.eval(f"sessionStorage.removeItem('gf.person'); localStorage.setItem({key}, {json.dumps(json.dumps(old))});"
               " true")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/board"})
        b.wait("!!document.querySelector('.ob-lane[data-group=\"owner-3\"]')", "the owner swimlanes kept earlier")
        self.assertNotIn("could not be read", b.eval("document.body.textContent"))
        self.assertFalse(b.eval("!!document.querySelector('[data-key=\"ob-done:owner-3\"]')"))   # kept open
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"ob-done:owner-1\"]')"))    # folded
        prefs = b.eval("document.querySelector('[data-key=\"ob-prefs\"]').textContent")
        self.assertIn("Kept in this browser only", prefs)
        self.step("opening another Done cell keeps the current shape")
        b.click('[data-key="ob-done:owner-1"]', what="the folded Done cell of owner-1")
        b.wait("!document.querySelector('[data-key=\"ob-done:owner-1\"]')", "the Done cell open")
        kept = json.loads(b.eval(f"localStorage.getItem({key})"))
        self.assertEqual(sorted(kept["open"]), ["owner-1|done", "owner-3|done"])
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
