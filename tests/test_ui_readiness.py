"""FR-RDY1 in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

Tool loans' Overview carries "Readiness: now vs should": six rows (tests, CI, deploy, docs, security, structure), each
with its level now or not measured with why (never 0), what it should have, why (its kind and maturity) and where that
is set. Change what this project should have: docs to strict for this project, with a reason, previewed first, then
Set it (signed): the docs row says it is set for this project. Undo puts it back. Dark at 1440 px, then light at
390 px; no console error, failed request or CSP violation, every control named, nothing wider than the screen.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from pru_ui_base import PruUiCase  # noqa: E402

from kernel import readiness_override as ro  # noqa: E402

CARD = '[data-id="readiness"]'
ALL_CARD = '[data-id="readiness_all"]'
DOCS_ROW = f"document.querySelector('{CARD} tr[data-area=\"docs\"]')"


class ReadinessUiTest(PruUiCase):
    def test_FR_RDY1_AC_4_readiness_rows_and_a_signed_change_with_preview_and_undo_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("six rows, dark and wide")
        self.open_view(pid, "overview", f'{CARD} [data-area="docs"]', "the Readiness card")
        self.assertEqual(b.eval(f"document.querySelectorAll('{CARD} tr[data-area]').length"), 6)
        card = self.text(CARD)
        self.assertIn("not measured", card)
        self.assertIn("shipped default", card)
        self.fits()
        self.step("preview, then set docs to strict for this project")
        b.click(f"{CARD} .rdy-change summary", what="Change what this project should have")
        self.choose('[data-key="rdy-area"]', "docs")
        self.choose('[data-key="rdy-level"]', "strict")
        b.type('[data-key="rdy-reason"]', "owners and the security policy are named")
        b.click('[data-key="rdy-preview"]', what="Preview")
        b.wait("!!document.querySelector('[data-key=\"rdy-said\"]')", "the preview")
        self.assertIn("Docs:", self.text('[data-key="rdy-said"]'))
        self.assertEqual(ro.levels(self.factory, self.factory.project(pid)), {})      # a preview records nothing
        b.click('[data-key="rdy-set"]', what="Set it")
        self.toast("Recorded:", "the change recorded")
        b.wait(f"({DOCS_ROW} || {{}}).textContent.includes('this project')", "docs set for this project")
        self.assertEqual(ro.levels(self.factory, self.factory.project(pid))["docs"]["level"], "strict")
        self.step("undo, light and narrow")
        self.light_and_narrow()
        b.click('[data-key="rdy-undo:project"]', what="Undo this project's last change")
        self.toast("back to", "the change undone")
        b.wait(f"({DOCS_ROW} || {{}}).textContent.includes('shipped default')", "docs back to the shipped default")
        b.wait("!document.querySelector('[data-key=\"rdy-undo:project\"]')", "undo button hidden after undo")
        self.fits()
        self.step("platform-wide readiness card on Projects")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/projects"})
        b.wait(f"!!document.querySelector('{ALL_CARD} [data-area=\"docs\"]')", "the platform-wide Readiness card")
        b.click(f"{ALL_CARD} .rdy-change summary", what="Change what every project should have")
        self.choose('[data-key="rdy-all-area"]', "docs")
        self.choose('[data-key="rdy-all-level"]', "solid")
        b.type('[data-key="rdy-all-reason"]', "every project has docs")
        b.click('[data-key="rdy-all-preview"]', what="Preview")
        b.wait("!!document.querySelector('[data-key=\"rdy-all-said\"]')", "the platform-wide preview")
        b.click('[data-key="rdy-all-set"]', what="Set it")
        self.toast("Recorded:", "platform-wide change recorded")
        b.wait(f"!!document.querySelector('{ALL_CARD} [data-key=\"rdy-undo:home\"]')", "platform-wide undo shown")
        b.click(f'{ALL_CARD} [data-key="rdy-undo:home"]', what="Undo every project's last change")
        self.toast("back to", "platform-wide change undone")
        b.wait(f"!document.querySelector('{ALL_CARD} [data-key=\"rdy-undo:home\"]')", "platform-wide undo hidden")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
