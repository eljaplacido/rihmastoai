"""The fix queue per persona in a real browser (FR-FIX1-AC-9; M-198).

On the Insights fixture (a game that runs a multiplayer server and Terraform environments with no IT checks, and a
project with no code), IT's lens shows "Fix queue · IT" under the lens questions: the fixes ranked by impact,
grouped Set up measurement and Fix in the project, each with its impact bar and who confirms it; IT's own carry
Apply, which opens the fix hub's signed confirmation. The tester's lens lists the same fixes as others' to confirm,
with no Apply, and says whose they are. Checked at 1440 and 390 pixels: nothing sideways, every control named, no
console error, failed request or CSP violation. Skipped when Chrome or git is not installed. Written for the
integrator; never run by the building wave.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from insights_capacity_ui import CapacityUiCase  # noqa: E402

QUEUE = "[data-control=fix_queue]"
READY = f"!!document.querySelector('{QUEUE} .card-head') && !document.querySelector('{QUEUE} > p.muted')"


class FixQueueUiTest(CapacityUiCase):
    def test_FR_FIX1_AC_9_the_lens_fix_queue_ranks_by_impact_yours_first_and_apply_is_signed(self):
        b = self.browser
        self.sign_in("it")
        self.go(f"#/p/{self.game.pid}/insights?lens=it", READY + " && !!document.querySelector('.lq')",
                "IT's lens with its fix queue")
        order = b.eval("Array.from(document.querySelectorAll('.lq-grid, [data-control=fix_queue]'))"
                       ".map((x) => x.matches('.lq-grid') ? 'questions' : 'queue')")
        self.assertEqual(order, ["questions", "queue"], "the queue sits under the lens questions")
        self.assertIn("Fix queue · IT", self.text(f"{QUEUE} .card-t"))
        self.assertRegex(self.text(f"{QUEUE} .fq-row"), r"\bP[123]\b", "priority chip on each row")
        heads = b.eval(f"Array.from(document.querySelectorAll('{QUEUE} .fq-gh')).map((x) => x.textContent)")
        self.assertTrue(heads, "the queue is grouped")
        self.assertTrue(all(h.startswith(("Set up measurement", "Fix in the project")) for h in heads), heads)
        groups = b.eval(f"Array.from(document.querySelectorAll('{QUEUE} .fq-group')).map((g) =>"
                        " Array.from(g.querySelectorAll('.fq-rank')).map((x) => Number(x.textContent)))")
        self.assertTrue(groups, "grouped rows exist")
        for ranks in groups:
            self.assertEqual(ranks, sorted(ranks), "ranked within each group")
        self.assertTrue(b.eval(f"!!document.querySelector('{QUEUE} .fq-row.mine [data-control=fixes_apply]')"),
                        "IT's own fix carries Apply")
        self.check("fix queue it 1440")
        b.eval(f"document.querySelector('{QUEUE} .fq-row.mine [data-control=fixes_apply]').click()")
        b.wait("!!document.querySelector('[data-key=fx-confirm]')", "the signed confirmation")
        b.click("#modal .modal-head .icon-btn", what="Close the confirmation")

        self.sign_in("end_user")
        self.go(f"#/p/{self.game.pid}/insights?lens=end_user", READY, "the tester's fix queue")
        said = self.text(QUEUE)
        self.assertRegex(said, r"for (others|IT|the IT|developer)", "the others' fixes say whose they are")
        self.assertFalse(b.eval(f"!!document.querySelector('{QUEUE} .fq-row:not(.mine) [data-control=fixes_apply]')"),
                         "no Apply on a fix someone else confirms")
        self.assertTrue(b.eval(f"!!document.querySelector('{QUEUE} .fq-row:not(.mine) button')"),
                        "Switch to persona or Ask Rihma action on others' rows")

        self.narrow()
        self.go(f"#/p/{self.game.pid}/insights?lens=it", READY, "IT's fix queue at 390")
        self.check("fix queue it 390")


if __name__ == "__main__":
    unittest.main()
