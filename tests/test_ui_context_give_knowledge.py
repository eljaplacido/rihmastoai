"""Give missing knowledge to an agent, in a real browser (FR-CTX1-AC-9, M-213; cockpit/static/context_knowledge.js).

A developer opens a project's Context view whose material holds "pier crew" in no agent's pack. On the card What the
team told agents, Do the agents know this term? says not known and where it is held; Give it to the agents fills the
note from that record, the preview shows the hand-off brief's section, and giving it (signed) lists K-1 as given; the
check then says the hand-off brief carries it. Retire takes it back, said retired. Dark and light at 1440 and 390
pixels; no console error, failed request or CSP violation at any step.

Not run by the builder: the integrator runs it (tests/ui_context_graph_base.py).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_context import planned  # noqa: E402
from ui_context_graph_base import UiCase  # noqa: E402

TERM = "pier crew"
MATERIAL = {"files": [], "note": "The pier crew signs out the drills at dawn. The night crew only borrows laptops."}
CARD = 'section[aria-labelledby="cx-knowledge-h"]'


class GiveKnowledgeUiTest(UiCase):
    folder = "rihma-ui-knowledge-"

    @classmethod
    def build(cls):
        cls.p = planned(cls.case)
        cls.p.write("material.json", MATERIAL)

    def open(self):
        self.go(f"#/p/{self.p.pid}/context", f"!!document.querySelector('{CARD} .ck-form')", "the knowledge card")

    def test_FR_CTX1_AC_9_a_developer_checks_a_term_gives_it_to_the_agents_and_retires_it(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("developer")

        self.step("check the term")
        self.open()
        b.type(f'{CARD} [data-key="ck-check-term"]', TERM)
        b.click(f'{CARD} [data-key="ck-check"]', what="Check")
        b.wait(f"document.querySelector('{CARD} .ck-check-out').textContent.includes('not known')", "not known")
        self.assertIn("the material map", b.eval(f"document.querySelector('{CARD} .ck-check-out').textContent"))

        self.step("give it to the agents")
        b.click(f'{CARD} [data-key="ck-check-give"]', what="Give it to the agents (from the check)")
        b.wait(f"document.querySelector('{CARD} [data-key=\"ck-text\"]').value.includes('pier crew')",
               "the drafted note")
        self.assertIn("What the team told agents", b.eval(f"document.querySelector('{CARD} .ck-preview').textContent"))
        b.click(f'{CARD} [data-key="ck-give"]', what="Give it to the agents")
        self.toast("the agents get")
        b.wait(f"!!document.querySelector('{CARD} [data-key=\"ck-note:K-1\"]')", "K-1 listed")

        self.step("the hand-off brief carries it")
        b.type(f'{CARD} [data-key="ck-check-term"]', TERM)
        b.click(f'{CARD} [data-key="ck-check"]', what="Check")
        b.wait(f"document.querySelector('{CARD} .ck-check-out').textContent.includes('Hand-off brief')", "given")

        self.step("retire it")
        b.click(f'{CARD} [data-key="ck-retire:K-1"]', what="Retire K-1")
        self.toast("no longer given")
        b.wait(f"!!document.querySelector('{CARD} .ck-retired')", "K-1 said retired")

        self.every_look(f"#/p/{self.p.pid}/context", f"!!document.querySelector('{CARD} .ck-form')", "the card")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
