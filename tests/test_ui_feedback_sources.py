"""Webhook sources in the cockpit, in a real browser (FR-SIG1-AC-16; M-175).

As IT, Connections has the Webhook sources card: Add the webhook source (an id, its scheme, the variable its secret
is in and the project that collects it), Bind it to a second project and Remove it, each answered in words; the card
says platform-wide, bound per project, and never takes a secret's value. A product owner reads the list and is told
adding is IT's. Checked dark at 1440 and light at 390 pixels: nothing sideways, every control named, no console
error, failed request or CSP violation.

Written for the integrator; skipped when Chrome or git is not installed.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_tools import IT, SquareToolsUi  # noqa: E402


def pick(selector: str, value: str) -> str:
    return (f"(() => {{ const s = document.querySelector('{selector}'); s.value = '{value}';"
            " s.dispatchEvent(new Event('change')); return true; })()")


class FeedbackSourcesUiTest(SquareToolsUi):
    def test_FR_SIG1_AC_16_it_adds_binds_and_removes_a_webhook_source(self):
        b = self.browser
        self.sign_in()
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/connections"})
        card = b.wait("(() => { const c = document.querySelector('#cn-hooks-h'); const t = c ? "
                      "c.closest('.card').textContent : ''; return t.includes('ask IT') ? t : ''; })()",
                      "the Webhook sources card, read only", 60)
        self.assertIn("platform-wide", card.lower())
        self.sign_in(persona="it", person=IT["person"])
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/connections"})
        b.wait("!!document.querySelector('[data-key=\"hk-add\"]')", "the add form for IT", 60)
        self.dark()
        b.type('[data-key="hk-add-id"]', "tracker")
        b.type('[data-key="hk-add-env"]', "TRACKER_WEBHOOK_SECRET")
        b.eval(pick('[data-key="hk-add-project"]', self.game.pid))
        b.click('[data-key="hk-add"]', what="Add the webhook source")
        self.toast("is added at /hooks/tracker")
        b.wait("!!document.querySelector('[data-key=\"hk-bind:tracker\"]')", "the new source's Bind")
        self.check("the webhook sources card")
        b.eval(pick('[data-key="hk-bind-to:tracker"]', self.ferry.pid))
        b.click('[data-key="hk-bind:tracker"]', what="Bind")
        self.toast("is bound to")
        b.click('[data-key="hk-remove:tracker"]', what="Remove")
        self.toast("is removed")
        b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"}]})
        self.phone("the webhook sources card")


if __name__ == "__main__":
    unittest.main()
