"""Ask Rihma on what Rihmasto understood, for the asker's role (FR-ASK1-AC-41): in a project the persona's lens with its
next steps, across projects one line per project in that lens with its biggest gap and route; compliance before an
assessment says "not assessed" and never 0 findings. The Projects page's card reads the same summary."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_cockpit import CockpitTestCase  # noqa: E402
from test_understanding_roles import adopted  # noqa: E402

from kernel import understanding_chat  # noqa: E402
from kernel.assistant import ask  # noqa: E402


class UnderstoodChatTest(CockpitTestCase):
    def test_FR_ASK1_AC_41_each_persona_reads_its_lens_in_a_project(self):
        project = adopted(self)
        dev = ask(self.factory, "What have you captured?", persona="developer", project_id=project.pid)
        self.assertEqual((dev["by"], dev["lens"]), ("rule", "dev"))
        self.assertIn("Takes orders from shops.", dev["answer"])            # what it understood, then the lens
        self.assertIn("as a developer", dev["answer"])
        comp = ask(self.factory, "Summarise this for me", persona="compliance", project_id=project.pid)
        self.assertEqual(comp["lens"], "risk")
        self.assertIn("not assessed yet", comp["answer"])
        self.assertNotIn("0 findings of", comp["answer"])
        biz = ask(self.factory, "What did Rihmasto understand?", persona="business_owner", project_id=project.pid)
        self.assertEqual(biz["lens"], "biz")
        self.assertIn("Goal", biz["answer"])
        self.assertIsNone(understanding_chat.answer(self.factory, project, "How many tests pass?", "developer"))

    def test_FR_ASK1_AC_41_across_projects_one_line_each_in_the_lens_with_its_gap_and_route(self):
        none = ask(self.factory, "What have you captured?", persona="developer")
        self.assertEqual(none["navigate"]["control"], "adopt_project")
        project = adopted(self)
        self.new(title="Loans")                                              # never adopted: said, last
        out = ask(self.factory, "What have you captured?", persona="compliance")
        self.assertEqual((out["by"], out["matches"]), ("rule", ["understood_all"]))
        self.assertIn("Orders: not assessed yet", out["answer"])
        self.assertIn("Loans: nothing was read of it yet", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{project.pid}/assessment")
        status, got, _ = self.call("GET", "/api/understood?persona=business_owner")
        self.assertEqual((status, got["lens"], got["total"]), (200, "biz", 2))
        self.assertEqual([r["understood"] for r in got["projects"]], [True, False])
        self.assertEqual(got["projects"][0]["gap"], "no business goal set")


if __name__ == "__main__":
    unittest.main()
