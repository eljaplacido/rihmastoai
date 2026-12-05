"""Stage 8, maintain and evolve: the eighth stage, entering it by rule and by a person (FR-STG8, D-0021)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from smc_fakes import PERSON, in_service  # noqa: E402

from kernel import maintain_stage  # noqa: E402
from kernel.dashboard import BANDS as DASH_BANDS  # noqa: E402
from kernel.store import STAGES  # noqa: E402


def stage_moves(project):
    return [r["event"]["payload"] for r in project.ledger().of_kind("stage_changed")]


class EightStagesTest(unittest.TestCase):
    def test_FR_STG8_AC_1_there_are_eight_stages_and_the_run_band_and_production_maturity_end_at_maintain(self):
        from cockpit.server import BANDS, MATURITY_LAST_STAGE

        self.assertEqual(list(STAGES), [1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(STAGES[8], "maintain and evolve")
        self.assertEqual(dict((k, v) for k, _, v in BANDS)["run"], (7, 8))
        self.assertEqual(dict(DASH_BANDS)["Run"], (7, 8))
        self.assertEqual(MATURITY_LAST_STAGE["production"], 8)
        self.assertEqual(MATURITY_LAST_STAGE["pilot"], 6)                 # the other maturities stop where they did
        words = (Path(__file__).parent.parent / "cockpit" / "static" / "words.js").read_text(encoding="utf-8")
        self.assertIn('8: ["In service", "Maintain and evolve"]', words)
        core = (Path(__file__).parent.parent / "cockpit" / "static" / "core.js").read_text(encoding="utf-8")
        self.assertIn("export const STAGE_COUNT = 8;", core)
        self.assertIn('8: "maintain"', core)                             # the stepper's stage 8 opens Maintain


class EnterByRuleTest(FactoryTestCase):
    def test_FR_STG8_AC_2_the_first_passing_production_probe_after_a_promotion_moves_it_to_maintain_by_rule(self):
        p = self.new(maturity="production", title="Loans desk")
        self.assertIsNone(maintain_stage.enter_if_due(p))                   # stage 1: nothing to do
        self.assertIn("stage 1", maintain_stage.due(p))
        in_service(p, release=2)                                            # promoted: lands at 7
        self.assertEqual(p.meta["stage"], 7)
        self.assertIn("not measured yet", maintain_stage.due(p))
        self.assertIsNone(maintain_stage.enter_if_due(p))
        self.assertEqual(stage_moves(p), [])
        self.clock.advance(minutes=5)
        in_service(p, release=2, probe="not measured")                      # a round that could not measure
        self.assertIsNone(maintain_stage.enter_if_due(p))
        self.clock.advance(minutes=5)
        in_service(p, release=2, probe="failed")
        self.assertIsNone(maintain_stage.enter_if_due(p))
        self.assertEqual(p.meta["stage"], 7)
        self.clock.advance(minutes=5)
        in_service(p, release=2, probe="passed")
        moved = maintain_stage.enter_if_due(p)
        self.assertEqual((moved["from"], moved["to"], moved["by"], moved["release"]), (7, 8, "rule", 2))
        self.assertIn("probe round", moved["why"])
        self.assertEqual(p.meta["stage"], 8)
        self.assertEqual(len(stage_moves(p)), 1)
        self.assertIsNone(maintain_stage.enter_if_due(p))                   # once: already in maintain
        self.assertEqual(maintain_stage.last_entry(p)["by"], "rule")

    def test_FR_STG8_AC_2_a_probe_round_before_the_promotion_does_not_count(self):
        p = self.new(maturity="production")
        in_service(p, release=1, probe="passed")
        self.clock.advance(hours=1)
        in_service(p, release=2)                                            # a new release promoted after it
        self.assertIsNone(maintain_stage.enter_if_due(p))
        self.assertEqual(p.meta["stage"], 7)

    def test_FR_STG8_AC_2_the_probe_tick_calls_the_rule_after_a_passing_round(self):
        import inspect

        from kernel import operate

        source = inspect.getsource(operate.tick)
        self.assertIn("maintain_stage.enter_if_due(project, res)", source)
        self.assertIn('res.get("verdict") == "passed"', source)


class EnterByPersonTest(FactoryTestCase):
    def test_FR_STG8_AC_3_a_person_moves_it_to_maintain_signed_with_a_reason_and_what_they_knew(self):
        p = self.new(maturity="production")
        refused = maintain_stage.MaintainRefused
        with self.assertRaises(refused):                                    # no release in production
            maintain_stage.enter(p, person=PERSON, persona="operations", reason="it runs")
        in_service(p, release=3)
        for person, persona, reason in (("kernel", "operations", "it runs"), (PERSON, "compliance", "it runs"),
                                        (PERSON, "operations", "  ")):
            with self.assertRaises(refused):
                maintain_stage.enter(p, person=person, persona=persona, reason=reason)
        self.assertEqual(p.meta["stage"], 7)
        moved = maintain_stage.enter(p, person=PERSON, persona="operations", reason="customers use it daily")
        self.assertEqual((moved["to"], moved["by"], moved["person"], moved["persona"], moved["measured"]),
                         (8, "person", PERSON, "operations", False))        # moved before a probe passed: said
        self.assertEqual(stage_moves(p)[-1]["why"], "customers use it daily")
        with self.assertRaises(refused):
            maintain_stage.enter(p, person=PERSON, persona="operations", reason="again")


if __name__ == "__main__":
    unittest.main()
