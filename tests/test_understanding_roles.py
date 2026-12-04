"""What Rihmasto understood, read as each role (FR-UND1): the same project asked "what did you understand" opens on
the asker's lens with next steps proposed, and the goal's impact is measured from Track's figures, or not measured
(never 0) without a goal or a baseline, saying how to set them."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_assess import fixture_repo, mirrored  # noqa: E402

from kernel import track, understanding, understanding_roles  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import Canon  # noqa: E402

GOAL = "Shops order without phoning the warehouse"
INVENTORY = {"languages": [{"language": "Python", "files": 3}],
             "readme": {"file": "README.md", "first_paragraph": "Takes orders from shops."},
             "test_command": {"detected": False}, "dockerfile": {"present": False}, "endpoints": {"scanned": False}}


def adopted(case: FactoryTestCase):
    project = mirrored(case.factory, "Orders", fixture_repo("poor", case.tmp / "src"))
    project.write("inventory.json", INVENTORY)
    return project


class LensTest(FactoryTestCase):
    def test_FR_UND1_AC_1_each_role_reads_its_own_lens_first_with_next_steps(self):
        project = adopted(self)
        firsts, lenses = set(), set()
        for persona in ("developer", "it", "business_owner"):
            out = ask(self.factory, "What did you understand of this project?", persona=persona, project_id=project.pid)
            self.assertEqual(out["by"], "rule", persona)
            self.assertEqual(out["matches"], ["understood_lens"], persona)
            self.assertTrue(out["propose"], persona)                      # a next step, every time
            lenses.add(out["lens"])
            firsts.add(out["answer"].split("\n")[-1].split(":")[0])
        self.assertEqual(lenses, {"dev", "risk", "biz"})
        self.assertEqual(len(firsts), 3)                                   # three different first lines
        risk = understanding_roles.answer(project, "compliance", self.factory)
        self.assertIn("not assessed yet", risk["answer"])
        self.assertIn("not 0 findings", risk["answer"])
        self.assertIn("run_assessment", {(p.get("args") or {}).get("op") or p.get("control") for p in risk["propose"]})
        self.assertEqual(understanding_roles.lens_for("ai_architect"), "dev")
        self.assertEqual(understanding_roles.lens_for("operations"), "risk")
        self.assertEqual(understanding_roles.lens_for("product_owner"), "biz")

    def test_FR_UND1_AC_1_the_business_lens_without_a_goal_proposes_setting_it(self):
        project = adopted(self)
        out = understanding_roles.answer(project, "business_owner", self.factory)
        self.assertIn("Goal impact: not measured", out["answer"])
        self.assertEqual(out["propose"][0]["control"], "project_settings")


class GoalImpactTest(FactoryTestCase):
    def test_FR_UND1_AC_2_goal_impact_is_measured_from_track_or_not_measured_with_how(self):
        p = self.new(title="Loans")
        none = understanding_roles.goal_impact(p, [], False, "")
        self.assertEqual((none["measured"], none["verdict"], none["figures"]), (False, "not measured", []))
        self.assertIn("set the goal", none["how"])
        no_base = understanding_roles.goal_impact(p, [], False, GOAL)
        self.assertFalse(no_base["measured"])
        self.assertEqual(no_base["why"], track.baseline(p)["basis"])
        p.write("contract.json", {"requirements": [], "tasks": [{"id": "T-1"}, {"id": "T-2"}]})
        p.log("contract_compiled", {"revision": "r1"})
        on = understanding_roles.goal_impact(p, [], True, GOAL)
        self.assertEqual((on["measured"], on["verdict"]), (True, "on course"))
        figs = {f["label"]: f for f in on["figures"]}
        self.assertEqual(figs["Progress"]["value"], "0 of 2")
        self.assertEqual(figs["Severe findings"]["value"], 0)              # assessed: a real 0, with its basis
        self.assertIsNone(figs["Time"]["value"])                           # no due date: not measured, never 0
        self.assertIn("no due date", figs["Time"]["basis"])
        Canon(p).card("change", "Decide the loan limit", refs={}, blocking=True)
        risky = understanding_roles.goal_impact(p, [{"id": "F-1", "severity": "high", "title": "SQL injection"}], True,
                                                GOAL)
        self.assertEqual(risky["verdict"], "at risk")
        self.assertIn("F-1", risky["why"])
        self.assertIn("card(s) hold the run", risky["why"])
        unassessed = understanding_roles.goal_impact(p, [], False, GOAL)
        severe = next(f for f in unassessed["figures"] if f["label"] == "Severe findings")
        self.assertIsNone(severe["value"])
        self.assertIn("not assessed yet", severe["basis"])

    def test_FR_UND1_AC_2_the_overview_carries_the_measured_impact(self):
        project = adopted(self)
        (Canon(project).dir / "goal.md").write_text(GOAL + "\n", encoding="utf-8")
        b = understanding.lenses(project, understanding.take(project))["business"]
        self.assertEqual(b["goal"], GOAL)
        self.assertIn(b["impact_measured"]["verdict"], ("not measured", "on course", "at risk", "off course"))


if __name__ == "__main__":
    unittest.main()
