"""FR-DAT2-AC-7 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py): reading a
stale source again is confirmed first, and every table row opens what is behind it, with its fix.

On an adopted project whose code moved on since its folder map was read, a developer opens the folder map's drawer
on the project's Context view and presses Read again: a dialog names what is read, from where, what is written and
that nothing is sent to a model, before anything is sent; Confirm reads it again, signed, and the source is fresh.
A decision row on the project's ledger opens by Enter with What fixes it, and Escape gives the focus back to the row;
a Kept on disk row and a Context health row open their drawers. Dark at 1440 px and light at 390 px; after every
step no console error, failed request or CSP violation, every control named, nothing wider than the screen.
Skipped without Chrome. The builder does not run it (the integrator does).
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

from kernel import data_sources, modules  # noqa: E402
from kernel.canon import Canon  # noqa: E402

DRAWER = "document.querySelector('#td-drawer[open]')"


class DataRereadUiTest(ParityUiCase):
    def home(self, factory):
        modules.set_modules(factory, person=PERSON, persona="it", preset="full")   # chosen: no first-run dialog
        self.p = adopted(self)
        a = self.p.read("adopted.json", {})                 # the code synced since the folder map was read
        a["last_sync"] = {"at": factory.clock.stamp(), "upstream": "f" * 40, "new_commits": 3}
        self.p.write("adopted.json", a)
        canon = Canon(self.p)
        card = canon.card("change", "Show overdue loans first")["id"]
        canon.decide(card, "accept", person=PERSON, persona="product_owner", reason="the desk asked for it")

    def scanned(self) -> int:
        return len(self.p.ledger().of_kind("material_scanned"))

    def drawer_text(self, has: str, what: str) -> str:
        return self.browser.wait(f"(() => {{ const d = {DRAWER}; const t = d ? d.textContent : '';"
                                 f" return t.includes({json.dumps(has)}) && t; }})()", what)

    def test_FR_DAT2_AC_7_read_again_is_confirmed_first_and_rows_open_with_their_fix(self):
        b, pid = self.browser, self.p.pid
        for mode, label, narrow in (("dark", "Dark", False), ("light", "Light", True)):
            self.step(f"sign in as a developer, {mode}")
            self.sign_in("developer")
            self.theme(mode, label)
            if narrow:
                self.narrow()

            self.step(f"the folder map's drawer, {mode}")
            self.open(f"#/p/{pid}/context?source=material",
                      "!!document.querySelector('[data-key=\"td:dv-reread:material\"]')",
                      "the folder map's drawer with Read again")
            before = self.scanned()
            b.click('[data-key="td:dv-reread:material"]', what="Read again")
            b.wait("!!document.querySelector('#modal[open] [data-control=\"data_reread\"]')", "the confirmation")
            said = b.eval("document.querySelector('#modal[open]').textContent")
            for words in ("Reads", "From", "Writes", "Nothing is sent to a model"):
                self.assertIn(words, said)
            self.assertEqual(self.scanned(), before, "nothing is read again before Confirm")

            self.step(f"confirm, {mode}")
            b.click('#modal[open] [data-key="dv-reread-confirm"]', what="Confirm")
            end = time.monotonic() + 15
            while time.monotonic() < end and self.scanned() <= before:
                time.sleep(0.2)
            self.assertEqual(self.scanned(), before + 1, "Confirm reads the folder map again, once")
            rec = self.p.ledger().of_kind("material_scanned")[-1]["event"]["payload"]
            self.assertEqual(rec.get("person"), PERSON)
            b.wait("!document.querySelector('#modal[open]')", "the confirmation closed")
            self.assertEqual(data_sources.one(self.p, "material")["state"], "ok", "the row turns fresh")

            self.step(f"a decision row by Enter, {mode}")
            self.open(f"#/p/{pid}/ledger", "!!document.querySelector('tr.tr-drill[data-id]')", "the decisions")
            b.eval("document.querySelector('tr.tr-drill[data-id]').focus(); true")
            b.key("Enter", 13)
            self.drawer_text("What fixes it", "the decision's drawer with What fixes it")
            b.key("Escape", 27)
            b.wait(f"!{DRAWER} && document.activeElement && document.activeElement.matches('tr.tr-drill')",
                   "the focus back on the row")

            self.step(f"a Kept on disk row, {mode}")
            kept = 'section[aria-labelledby="cx-kept-h"] tr.tr-drill'
            self.open(f"#/p/{pid}/context", f"!!document.querySelector({kept!r})", "Kept on disk")
            b.click(kept, what="a Kept on disk row")
            self.drawer_text("Open it on Data and context", "the store's drawer")
            b.key("Escape", 27)
            b.wait(f"!{DRAWER}", "the drawer closed")

            self.step(f"a Context health row, {mode}")
            self.open("#/data", "!!document.querySelector('tr.tr-drill[data-control=\"context_health_role\"]')",
                      "Context health")
            b.click('tr.tr-drill[data-control="context_health_role"]', what="a Context health row")
            b.wait(f"!!({DRAWER} && {DRAWER}.querySelector('[data-control=\"context_health_role\"]'))",
                   "every project's size for the role")
            b.key("Escape", 27)
            b.wait(f"!{DRAWER}", "the drawer closed")

            a = self.p.read("adopted.json", {})            # behind again for the next pass
            a["last_sync"] = {"at": self.factory.clock.stamp(), "upstream": "e" * 40, "new_commits": 1}
            self.p.write("adopted.json", a)
        self.step("done")


if __name__ == "__main__":
    unittest.main()
