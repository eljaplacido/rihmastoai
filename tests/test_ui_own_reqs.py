"""A project's own requirements against the contract, in a real browser (FR-SRC1-AC-11, M-249;
cockpit/static/own_reqs.js, alignment.js).

A rules engine attached with its own requirements source mapped (tests/native_fixture.py: four rules, each naming
its test). A developer opens its Alignment view: the card Its own requirements vs the contract shows the funnel
(each stage with its glyph and word), the requirements not in the contract with their file and line and why, and
Import them (4); importing (signed) says they are in the contract now and the funnel shows 4 in the contract. Dark
and light at 1440 and 390 pixels; no console error, failed request or CSP violation at any step.

Not run by the builder: the integrator runs it (tests/ui_context_graph_base.py).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import native_fixture as fx  # noqa: E402
from ui_context_graph_base import UiCase  # noqa: E402

from kernel import native_apply, native_sources  # noqa: E402
from kernel.attach import attach  # noqa: E402

CARD = 'section[aria-labelledby="al-own-reqs-h"]'
WHO = {"person": "Aino Example", "persona": "developer"}


class OwnReqsUiTest(UiCase):
    folder = "rihma-ui-own-reqs-"

    @classmethod
    def build(cls):
        cls.p = attach(cls.factory, "Board engine", repo=fx.make_repo(cls.tmp / "repo"), **WHO)
        key = next(d["key"] for d in native_apply.view(cls.p)["detected"] if d["kind"] == "requirements")
        native_sources.map_source(cls.p, key=key, **WHO)

    def open(self, ready: str = f"!!document.querySelector('{CARD} .or-funnel')"):
        self.go(f"#/p/{self.p.pid}/align", ready, "its own requirements vs the contract")

    def test_FR_SRC1_AC_11_import_them_brings_its_own_requirements_into_the_contract_signed(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("developer")

        self.step("the comparison")
        self.open()
        self.assertEqual(b.eval(f"document.querySelectorAll('{CARD} .or-stage').length"), 5)
        self.assertTrue(b.eval(f"[...document.querySelectorAll('{CARD} .or-stage')]"
                               ".every((x) => !!x.querySelector('.chip'))"))
        self.assertEqual(b.eval(f"document.querySelectorAll('{CARD} .or-table tbody tr').length"), 4)
        self.assertIn("Import them (4)",
                      b.eval(f"document.querySelector('{CARD} [data-key=\"or-import\"]').textContent"))

        self.step("import them")
        b.click(f'{CARD} [data-key="or-import"]', what="Import them (4)")
        self.toast("in the contract now")
        b.wait(f"document.querySelector('{CARD} .or-in_contract').textContent.includes('4')", "4 in the contract")

        self.every_look(f"#/p/{self.p.pid}/align", f"!!document.querySelector('{CARD} .or-funnel')",
                        "its own requirements vs the contract")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
