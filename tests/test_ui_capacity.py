"""The Capacity panel in a real browser (FR-F1-AC-1, FR-F1-AC-2, FR-QTA1-AC-2; the yield scheduler and shared quotas).

On Agent operations the Capacity panel reads the lanes: with no agent run through Rihmasto's lanes in the window it
says not measured, never 0, and shows the mode in force (shadow, the default). As IT, Shadow or applied sets the
mode platform-wide, signed (capacity_mode_set in Rihmasto's own ledger), and the panel then says applied ·
platform-wide; Shared quota sets two slots of a GPU box in a shared folder, signed, and the panel says who holds
what. A tester sees both settings disabled with whose they are. Checked at 1440 and 390 pixels: nothing sideways,
every control named, no console error, failed request or CSP violation. Skipped when Chrome or git is not
installed. Written for the integrator; never run by the building wave.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from insights_capacity_ui import CapacityUiCase  # noqa: E402

from kernel.learn import factory_project  # noqa: E402

PANEL = "[data-control=capacity_panel]"
READY = f"!!document.querySelector('{PANEL} .card-head')"


def toast(pattern: str) -> str:
    return f"(() => {{ const t = document.querySelector('#status .toast'); return t && /{pattern}/.test(t.textContent); }})()"


class CapacityUiTest(CapacityUiCase):
    def test_FR_F1_AC_2_it_sets_shadow_or_applied_and_the_shared_quota_signed_on_agent_operations(self):
        b = self.browser
        self.sign_in("it")
        self.go("#/agentops", READY, "the Capacity panel on Agent operations")
        said = self.text(PANEL)
        self.assertIn("Not measured", said, "no lane run yet is not measured, never 0")
        self.assertIn("shadow", said)
        self.check("capacity 1440")

        b.click('[data-key="cap-mode-open"]', what="Shadow or applied")
        b.wait("!!document.querySelector('#cap-mode')", "the mode dialog")
        b.eval("document.querySelector('#cap-mode').value = 'applied'")
        b.click('[data-key="cap-mode-set"]', what="Set it, signed")
        b.wait(toast("applied"), "the mode set")
        rec = factory_project(self.factory).ledger().of_kind("capacity_mode_set")[-1]["event"]["payload"]
        self.assertEqual((rec["mode"], rec["scope"], rec["person"]), ("applied", "platform", "Aino Virtanen"))
        b.wait(f"/applied · platform-wide/.test(document.querySelector('{PANEL} .card-head').innerText)",
               "the panel says applied platform-wide")

        folder = str(self.tmp / "shared-quota").replace("\\", "/")
        b.click('[data-key="cap-quota-open"]', what="Shared quota")
        b.wait("!!document.querySelector('#cap-slots')", "the quota dialog")
        b.eval(f"document.querySelector('#cap-folder').value = {folder!r}")
        b.eval("document.querySelector('#cap-slots').value = '2'")
        b.click('[data-key="cap-quota-set"]', what="Set it, signed")
        b.wait(toast("gpu-box|slot"), "the quota set")
        b.wait(f"/of 2 slots/.test(document.querySelector('{PANEL}').innerText)", "who holds what")

        self.sign_in("end_user")
        self.go("#/agentops", READY, "the panel as a tester")
        self.assertTrue(b.eval("document.querySelector('[data-key=cap-mode-open]').disabled"),
                        "the mode is IT's setting")
        self.narrow()
        self.go("#/agentops", READY, "the panel at 390")
        self.check("capacity 390")


if __name__ == "__main__":
    unittest.main()
