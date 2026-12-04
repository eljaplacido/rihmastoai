"""FR-AUM1-AC-16 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

On the fixture home of tests/automation_fixture.py, with Loans' automation's reads and Rooms read over ssh: the
"Where it runs" card draws the lines under its bands, the reads dashed and the acts solid, each line a focusable
button whose name says it in words; Enter on a line opens the drawer with the things on it, and an item there opens
its own drawer; the Table toggle shows the same lines as a table; at 390px the figure is a grouped list. After every
step: no console error, failed request or CSP violation, nothing wider than the screen. Skipped without Chrome or git.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_automation_map as mapped  # noqa: E402  (a module: its own test class is not run from here)

from kernel import automation_map as amap  # noqa: E402


class AutomationLinksUiTest(unittest.TestCase):
    UI = mapped.AutomationMapUiTest
    setUpClass = classmethod(UI.setUpClass.__func__)
    setUp, open, drawer, close_drawer = UI.setUp, UI.open, UI.drawer, UI.close_drawer
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    def test_FR_AUM1_AC_16_the_lines_are_drawn_named_and_open_their_things_by_keyboard_in_chrome(self):
        b = self.browser
        amap.clear_cache()
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.step("the lines under the bands")
        self.open("#/automations", "!!document.querySelector('.amp-grid') && !!document.querySelector('.aml-svg')",
                  "the Automations page with its lines")
        names = b.eval("[...document.querySelectorAll('.aml-link')].map((l) => l.getAttribute('aria-label'))")
        self.assertTrue(any("read GitHub example/loans" in n or "reads GitHub example/loans" in n for n in names), names)
        self.assertTrue(b.eval("[...document.querySelectorAll('.aml-link.reads .aml-path')]"
                               ".every((p) => getComputedStyle(p).strokeDasharray !== 'none')"), "reads are dashed")
        self.assertTrue(b.eval("[...document.querySelectorAll('.aml-link.acts .aml-path')]"
                               ".every((p) => getComputedStyle(p).strokeDasharray === 'none')"), "acts are solid")
        self.assertEqual(b.eval("document.querySelectorAll('.aml [style]').length"), 0)     # classes only
        self.check()
        self.step("Enter on a line opens its things")
        b.eval("(document.querySelector('.aml-link.reads[data-from=\"this\"]')"
               " || document.querySelector('.aml-link.reads')).focus(); true")
        b.key("Enter", 13)
        self.drawer("The things on this line", "the line's drawer")
        b.click('#td-drawer .btn', text="Open Material added: look again", what="the automation on the line")
        self.drawer("Why it exists", "the automation's own drawer")
        self.close_drawer()
        self.check()
        self.step("the table twin")
        b.click('[data-key="aml-table"]', what="Table")
        rows = b.eval("document.querySelectorAll('.aml-table tbody tr').length")
        self.assertEqual(rows, b.eval("document.querySelectorAll('.aml-link').length"))
        self.check()
        for scheme, label in (("dark", "Dark"), ("light", "Light")):
            self.theme(scheme, label)
            self.check()
        self.step("a phone: a grouped list")
        self.narrow()
        self.assertTrue(b.eval("getComputedStyle(document.querySelector('.aml-list')).display !== 'none'"))
        self.assertEqual(b.eval("getComputedStyle(document.querySelector('.aml-fig')).display"), "none")
        self.assertLessEqual(b.eval("document.documentElement.scrollWidth - innerWidth"), 0)
        self.check()


if __name__ == "__main__":
    unittest.main()
