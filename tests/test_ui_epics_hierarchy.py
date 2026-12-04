"""FR-S2-AC-4..6 in the browser: one linked work hierarchy on the Board, on a copy of the demo home whose scan found
the project's own epic CHECKOUT (planning/epics.json line 3) and items under it and under none.

- the Board's Epics shows the canon's epics and, under them, the project's own epic with its file and line, its items
  and "Linked to no epic"; Link links it to E-1, signed, and it reads "Linked to E-1";
- the epic_links convention is shown with its level and where to change it;
- E-1 (every criterion verified) shows its criteria and Accept accepts it; E-2 (nothing measured) asks why, accepted
  with gaps once a reason is given; Reopen takes it back;
- Ask Rihma's "accept E-1" proposes the same signed accept.

No step leaves a console error, a failed request or a CSP violation. Skipped when Chrome or git is missing.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_roles_base import READY, RolesUiCase  # noqa: E402

from kernel import epics  # noqa: E402

PO = {"person": "Pia Product", "persona": "product_owner"}
EPICS = READY.format(v="board") + " && !!document.querySelector('.ep-card')"


class UiEpicsHierarchyTest(RolesUiCase):
    def setUp(self):
        super().setUp()
        epics.add(self.project, title="Incoming stock is right", requirements=["R-1", "R-2"], **PO)
        epics.add(self.project, title="Alerts", **PO)

    def test_FR_S2_AC_4_the_project_s_own_epic_is_in_the_tree_and_is_linked_signed(self):
        b = self.browser
        self.step("the Board's epics with the project's own")
        self.sign_in("product_owner")
        pid = self.webhook
        self.go(f"#/p/{pid}/board", EPICS, "the Board")
        b.wait("!!document.querySelector('.ep-own[data-own=\"CHECKOUT\"]')", "the own epic CHECKOUT")
        own = self.text('.ep-own[data-own="CHECKOUT"]')
        for said in ("planning/epics.json:3", "Linked to no epic", "S-1"):
            self.assertIn(said, own)
        self.assertIn("Work belongs to an epic", self.text('[data-key="ep-links-level"]'))
        self.step("link it to E-1")
        b.click('[data-key="ep-own-link:CHECKOUT"]', what="Link CHECKOUT")
        b.wait("!!document.querySelector('#ep-own-target')", "the link dialog")
        b.eval("document.querySelector('#ep-own-target').value = 'E-1'; true")
        b.click('[data-key="ep-own-save"]', what="Link")
        b.wait("(document.querySelector('.ep-own[data-own=\"CHECKOUT\"]') || {}).textContent"
               " && document.querySelector('.ep-own[data-own=\"CHECKOUT\"]').textContent.includes('Linked to E-1')",
               "CHECKOUT linked to E-1")
        logged = self.project.ledger().of_kind("epic_linked")[-1]["event"]["payload"]
        self.assertEqual((logged["own"], logged["person"]), ("CHECKOUT", "Pia Product"))
        self.step("done")

    def test_FR_S2_AC_6_accept_reopen_and_accept_with_gaps_on_the_board(self):
        b = self.browser
        self.step("E-1 shows its criteria and is accepted")
        self.sign_in("product_owner")
        pid = self.webhook
        self.go(f"#/p/{pid}/board", EPICS, "the Board")
        b.wait("!!document.querySelector('[data-key=\"ep-crit:E-1\"]')", "E-1's criteria")
        self.assertIn("2 verified", self.text('[data-key="ep-crit:E-1"]'))
        self.assertIn("not measured", self.text('[data-key="ep-crit:E-2"]'))
        b.click('[data-key="ep-accept:E-1"]', what="Accept E-1")
        b.wait("!!document.querySelector('[data-key=\"ep-accept-save\"]')", "the accept dialog")
        b.click('[data-key="ep-accept-save"]', what="Accept")
        b.wait("!!document.querySelector('[data-key=\"ep-accepted:E-1\"]')", "E-1 accepted")
        self.assertIn("by Pia Product", self.text('[data-key="ep-accepted:E-1"]'))
        self.step("E-2 needs a reason, then is accepted with gaps")
        b.click('[data-key="ep-accept:E-2"]', what="Accept E-2")
        b.wait("!!document.querySelector('[data-key=\"ep-accept-save\"]')", "the accept dialog")
        self.assertIn("Accept with gaps", self.text('[data-key="ep-accept-save"]'))
        b.type("#ep-accept-reason", "the warehouse signed it off on paper")
        b.click('[data-key="ep-accept-save"]', what="Accept with gaps")
        b.wait("!!document.querySelector('[data-key=\"ep-accepted:E-2\"]')", "E-2 accepted with gaps")
        self.assertIn("with gaps", self.text('[data-key="ep-accepted:E-2"]'))
        self.step("reopen E-2")
        b.click('[data-key="ep-reopen:E-2"]', what="Reopen E-2")
        b.wait("!!document.querySelector('[data-key=\"ep-accept:E-2\"]')", "E-2 open again")
        self.step("ask Rihma to accept E-1 again after reopening it")
        b.click('[data-key="ep-reopen:E-1"]', what="Reopen E-1")
        b.wait("!!document.querySelector('[data-key=\"ep-accept:E-1\"]')", "E-1 open again")
        self.assertIn("E-1", self.ask("accept E-1"))
        b.wait("!!document.querySelector('#as-log .prop button')", "the proposal")
        b.click("#as-log .prop button", text="Confirm", what="Confirm")
        b.wait("!!document.querySelector('[data-key=\"ep-accepted:E-1\"]')"
               " || document.querySelector('#as-log').textContent.includes('Accepted')", "E-1 accepted from the chat")
        self.assertEqual(self.project.ledger().of_kind("epic_accepted")[-1]["event"]["payload"]["id"], "E-1")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
