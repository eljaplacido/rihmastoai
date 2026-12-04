"""Compression findings grouped and filed on Rihmasto, in a real browser (FR-CTX1-AC-10, M-216;
cockpit/static/context_findings.js).

Two planned projects give the same finding on the same pack. A developer opens one project's Context view: the
Compression findings card lists the group (count times kind on the pack, the code that builds it, samples, the
proposal) with File as a change on Rihmasto; filing it (signed) says Filed as C-xxxx, and the Data page's Context
health card shows the same group filed. Dark and light at 1440 and 390 pixels; no console error, failed request or
CSP violation at any step.

Not run by the builder: the integrator runs it (tests/ui_context_graph_base.py).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_context import planned  # noqa: E402
from ui_context_graph_base import UiCase  # noqa: E402

GROUPS = 'section[aria-labelledby="cx-findings-h"] .cf-groups'


class FindingsUiTest(UiCase):
    folder = "rihma-ui-findings-"

    @classmethod
    def build(cls):
        cls.one = planned(cls.case, title="One")
        planned(cls.case, title="Two")

    def test_FR_CTX1_AC_10_a_group_is_filed_once_as_a_change_on_rihmasto_from_the_context_view(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("developer")

        self.step("the grouped findings")
        self.go(f"#/p/{self.one.pid}/context", f"!!document.querySelector('{GROUPS} .cf-group')",
                "the grouped findings")
        first = b.eval(f"document.querySelector('{GROUPS} .cf-group').dataset.key")
        self.assertTrue(first.startswith("cf-group:CF-"), first)
        gid = first.split(":", 1)[1]
        self.assertIn("1 project", b.eval(f"document.querySelector('{GROUPS} .cf-group').textContent"))

        self.step("file it")
        b.click(f'{GROUPS} [data-key="cf-file:{gid}"]', what="File as a change on Rihmasto")
        self.toast("Filed as C-")
        b.wait(f"!!document.querySelector('{GROUPS} [data-key^=\"cf-card:\"]')", "Filed as C-xxxx")

        self.step("the Data page shows it filed")
        self.go("#/data", f"!!document.querySelector('[data-key=\"cf-group:{gid}\"] [data-key^=\"cf-card:\"]')",
                "the group filed on Data and context")
        self.assertIn("2 projects", b.eval(f"document.querySelector('[data-key=\"cf-group:{gid}\"]').textContent"))

        self.every_look(f"#/p/{self.one.pid}/context", f"!!document.querySelector('{GROUPS}')", "the findings")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
