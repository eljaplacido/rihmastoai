"""FR-WLK2-AC-4 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py): an area tour
started from Ask Rihma.

On an adopted project, a developer asks Ask Rihma "why is health red?", presses the walkthrough offered beside the
answer, and walks the Health tour: each stop says "n of N", opens its place (the project's Health) with its control
on the page, and the last stop carries the fix as a proposal; nothing is written before Confirm, and Confirm applies
it through its own route, signed with the person's name, and says so. Every area tour's button is in the
Walkthroughs panel. Dark at 1440 px and light at 390 px; after every step no console error, failed request or CSP
violation, every control named, nothing wider than the screen. Skipped without Chrome. The builder does not run it
(the integrator does).
"""

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from data_fixture import adopted  # noqa: E402
from test_ui_shape_models import PERSON  # noqa: E402
from ui_parity_base import ParityUiCase  # noqa: E402

from kernel import modules  # noqa: E402
from kernel.walkthrough_areas_more import FLOWS  # noqa: E402

LAST = ("(() => { const m = [...document.querySelectorAll('#as-log .msg.bot')].pop();"
        " return m ? m.textContent : ''; })()")


class AreaToursUiTest(ParityUiCase):
    def home(self, factory):
        modules.set_modules(factory, person=PERSON, persona="it", preset="full")   # chosen: no first-run dialog
        self.p = adopted(self)

    def says(self, text: str, timeout: float = 20.0) -> str:
        return self.browser.wait(f"(() => {{ const t = {LAST}; return t.includes({json.dumps(text)}) && t; }})()",
                                 f"Rihma saying {text}", timeout)

    def signed(self) -> int:
        return sum(1 for r in self.p.ledger().records() if PERSON in json.dumps(r["event"].get("payload") or {}))

    def test_FR_WLK2_AC_4_the_health_tour_from_ask_rihma_opens_each_stop_and_confirms_its_fix(self):
        b, pid = self.browser, self.p.pid
        for mode, label, narrow in (("dark", "Dark", False), ("light", "Light", True)):
            self.step(f"sign in as a developer, {mode}")
            self.sign_in("developer")
            self.theme(mode, label)
            if narrow:
                self.narrow()
            self.open(f"#/p/{pid}/overview", "!!document.querySelector('#grid, #main .card')", "the project")

            self.step(f"every area tour in the panel, {mode}")
            if b.eval("document.querySelector('#assistant').hidden"):
                if b.eval("!!(document.querySelector('#assistant-fab')?.getClientRects().length)"):
                    b.click("#assistant-fab", what="Ask Rihma")
                else:
                    b.click("#bottombar button", what="Ask Rihma")
            b.click("#as-walk", what="Walkthroughs in the chat's header")
            for f in FLOWS.values():
                b.wait(f"!!document.querySelector('#as-log [data-control=\"{f.control}\"]')", f"{f.label} listed")

            self.step(f"ask why Health is red, {mode}")
            self.ask("why is health red?")
            b.wait("!!document.querySelector('[data-key=\"wk-offer:health\"]')", "the Health tour offered")
            b.click('[data-key="wk-offer:health"]', what="Walk me through it: Why is Health red?")
            self.says("1 of 2")
            b.wait(f"location.hash.startsWith('#/p/{pid}/checks')", "the project's Health, the first stop")
            b.wait("!!document.querySelector('[data-control=\"health_run\"]')", "its control on the page")

            self.step(f"the fix stop, {mode}")
            sel = '#as-log .msg.bot:last-of-type [data-key$=":opt:next"]'
            b.wait(f"!!document.querySelector({json.dumps(sel)})", "Next")
            b.click(sel, what="Next")
            self.says("2 of 2")
            confirm = '#as-log [data-key$=":confirm"]'
            b.wait(f"!!document.querySelector({json.dumps(confirm)})", "the fix's Confirm")
            before = self.signed()
            time.sleep(0.5)
            self.assertEqual(self.signed(), before, "nothing is written before Confirm")

            if mode != "dark":             # applied once, in the first pass: the second checks the stops only
                b.eval("document.querySelector('#as-close') && document.querySelector('#as-close').click(); true")
                continue
            self.step(f"confirm the fix, {mode}")
            b.click(confirm, what="Confirm the fix")
            self.says("signed with your name")
            end = time.monotonic() + 10
            while time.monotonic() < end and self.signed() <= before:
                time.sleep(0.2)
            self.assertGreater(self.signed(), before, "the fix is applied, signed with the person's name")
            b.eval("document.querySelector('#as-close') && document.querySelector('#as-close').click(); true")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
