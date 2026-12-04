"""What Rihmasto captured, in a real browser (FR-CAP1-AC-6, M-085; cockpit/static/capture.js, alignment.js).

An attached repository with CI, quality tools, an AI tool's instructions and team channel links. A developer opens
its Context view: What was captured lists every area of the checklist with its state (word and icon; not measured
before a scan) and one next step. Read the repository (signed) scans it; the areas it found say proposed, and the
Alignment view shows the Context group with Accept and Reject. Dark and light at 1440 and 390 pixels; no console
error, failed request or CSP violation at any step.

Not run by the builder: the integrator runs it (tests/ui_context_graph_base.py).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from alignment_fixture import git, make_repo, write  # noqa: E402
from test_capture_context import CHANNELS  # noqa: E402
from ui_context_graph_base import UiCase  # noqa: E402

from kernel import capture_checklist  # noqa: E402
from kernel.attach import attach  # noqa: E402

CARD = 'section[aria-labelledby="cx-capture-h"]'
AREAS = f"[...document.querySelectorAll('{CARD} .cap-area')]"


class CaptureUiTest(UiCase):
    folder = "rihma-ui-capture-"

    @classmethod
    def build(cls):
        repo = make_repo(cls.tmp / "loans")
        write(repo, CHANNELS)
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "Channels", when="2026-03-02T10:00:00+00:00")
        cls.p = attach(cls.factory, "Loans", repo=repo, person="Aino Example", persona="developer")

    def open(self):
        self.go(f"#/p/{self.p.pid}/context", f"{AREAS}.length > 0", "What was captured")

    def test_FR_CAP1_AC_6_every_area_with_its_state_and_next_step_and_the_context_group_in_alignment(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("developer")

        self.step("before a scan")
        self.open()
        self.assertEqual(b.eval(f"{AREAS}.length"), len(capture_checklist.AREAS))
        self.assertTrue(b.eval(f"{AREAS}.some((x) => x.classList.contains('cap-not_measured'))"),
                        "not measured before a scan")
        self.assertTrue(b.eval(f"{AREAS}.every((x) => !!x.querySelector('.chip'))"), "a state without its chip")

        self.step("read the repository")
        b.click(f'{CARD} [data-key^="cap-next:"]', what="the first next step")
        self.toast("The checklist reads it again")
        b.wait(f"{AREAS}.some((x) => x.classList.contains('cap-proposed'))", "an area proposed after the scan")

        self.step("the Context group on the Alignment view")
        self.go(f"#/p/{self.p.pid}/align", "document.querySelector('#main').textContent"
                ".includes('Context (CI, infrastructure, IDE, channels)')", "the Context group")
        self.assertTrue(b.eval("!!document.querySelector('#main [data-control=\"align_decide\"]')"), "no Accept")

        self.every_look(f"#/p/{self.p.pid}/context", f"{AREAS}.length > 0", "What was captured")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
