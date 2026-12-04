"""The causal layer's core: a paired effect with its interval, the decision ladder, and the effects read from the
records (FR-CAU1). Pure functions on fixed data; the same inputs give the same answer."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from smc_fakes import in_service  # noqa: E402

from kernel import causal_core as cc  # noqa: E402
from kernel.causal_effects import release_effect  # noqa: E402


class PairedEffectTest(unittest.TestCase):
    def test_FR_CAU1_AC_1_the_paired_effect_is_the_mean_difference_with_its_95_percent_t_interval(self):
        got = cc.paired_effect([0.30, 0.20, 0.40, 0.25], [0.10, 0.05, 0.20, 0.10])
        self.assertTrue(got["measured"])
        self.assertEqual(got["n"], 4)
        self.assertAlmostEqual(got["effect"], -0.175, places=6)
        # differences -0.20, -0.15, -0.20, -0.15: sd 0.028868, half-width 3.182 * sd / 2 = 0.045928
        self.assertAlmostEqual(got["interval"][0], -0.220928, places=5)
        self.assertAlmostEqual(got["interval"][1], -0.129072, places=5)
        self.assertEqual(cc.paired_effect([0.30, 0.20, 0.40, 0.25], [0.10, 0.05, 0.20, 0.10]), got)   # pure

    def test_FR_CAU1_AC_1_too_few_pairs_is_not_measured_and_never_an_effect_of_zero(self):
        got = cc.paired_effect([0.1, None, 0.3], [0.1, 0.2, None])                # one pair measured on both sides
        self.assertEqual((got["measured"], got["n"], got["effect"], got["interval"]), (False, 1, None, None))
        self.assertIn("not measured", got["why"])
        with self.assertRaises(ValueError):
            cc.paired_effect([1, 2], [1])


class LadderTest(unittest.TestCase):
    def test_FR_CAU1_AC_2_the_ladder_reads_act_act_with_approval_experiment_refuse_and_measure_first(self):
        better = cc.paired_effect([0.3, 0.2, 0.4, 0.25], [0.1, 0.05, 0.2, 0.1])  # failure rate down, clearly
        worse = cc.paired_effect([0.1, 0.05, 0.2, 0.1], [0.3, 0.2, 0.4, 0.25])
        unclear = cc.paired_effect([0.2, 0.1, 0.3, 0.2], [0.1, 0.2, 0.25, 0.22])
        self.assertEqual(cc.ladder(better, "low")["rung"], "act")
        high = cc.ladder(better, "high")
        self.assertEqual(high["rung"], "act with approval")
        self.assertIn("a person approves first", high["why"])
        self.assertEqual(cc.ladder(worse)["rung"], "refuse")
        self.assertEqual(cc.ladder(better, better="higher")["rung"], "refuse")       # direction matters
        exp = cc.ladder(unclear)
        self.assertEqual(exp["rung"], "experiment")
        self.assertEqual(exp["trial"]["pairs"], cc.trial_size(unclear["sd"], unclear["effect"]))
        self.assertGreater(exp["trial"]["pairs"], unclear["n"])                      # sized to see the effect
        nm = cc.ladder(cc.paired_effect([0.1], [0.2]))
        self.assertEqual((nm["rung"], nm["trial"]), ("measure first", {"pairs": 3, "have": 1}))
        self.assertIsNone(cc.trial_size(0.1, 0))
        with self.assertRaises(ValueError):
            cc.ladder(better, better="sideways")

    def test_FR_CAU1_AC_2_production_or_a_regulated_posture_is_high_risk(self):
        class P:
            def __init__(self, **meta):
                self.meta = meta

        self.assertEqual(cc.risk_of(P(maturity="production")), "high")
        self.assertEqual(cc.risk_of(P(maturity="demo", posture={"name": "regulated"})), "high")
        self.assertEqual(cc.risk_of(P(maturity="pilot")), "low")


def probe(project, release, health_ok, criteria, at):
    row = {"environment": "production", "slot": "current", "release": release, "at": at, "verdict": "passed",
           "health": {"ok": health_ok}, "scenarios": [{"criterion": c, "verdict": v} for c, v in criteria.items()]}
    folder = project.path("ops")
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "probes.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


class FromRecordsTest(FactoryTestCase):
    def test_FR_CAU1_AC_3_a_releases_effect_is_paired_over_the_production_probes_checks(self):
        p = self.new(maturity="pilot")
        got = release_effect(p)
        self.assertEqual((got["effect"]["measured"], got["ladder"]["rung"]), (False, "measure first"))
        self.assertIn("no production probe has run", got["effect"]["why"])
        failing = {"R-1-AC-1": "failed", "R-1-AC-2": "failed", "R-2-AC-1": "passed"}
        for i in range(4):
            probe(p, 1, i % 2 == 0, failing, f"2026-11-22T0{i}:00:00Z")
        self.assertIn("no release before 1", release_effect(p)["effect"]["why"])
        self.assertIn("release 2 has no production probe round", release_effect(p, 2)["effect"]["why"])
        fixed = {"R-1-AC-1": "passed", "R-1-AC-2": "passed", "R-2-AC-1": "passed"}
        for i in range(4):
            probe(p, 2, True, fixed, f"2026-11-23T0{i}:00:00Z")
        got = release_effect(p)
        self.assertEqual((got["release"], got["before"], got["metric"]), (2, 1, "failure rate"))
        self.assertEqual([u["unit"] for u in got["units"]], ["/health", "R-1-AC-1", "R-1-AC-2", "R-2-AC-1"])
        self.assertEqual([u["before"] for u in got["units"]], [0.5, 1.0, 1.0, 0.0])
        self.assertEqual(got["effect"]["n"], 4)
        self.assertAlmostEqual(got["effect"]["effect"], -0.625)
        self.assertEqual(got["ladder"]["rung"], "experiment")                       # 4 checks: the interval holds 0

    def test_FR_CAU1_AC_3_a_recurring_lessons_default_check_proposal_carries_its_paired_effect(self):
        from kernel import causal_effects

        got = causal_effects.lesson_effect(self.factory, {"class": "x", "projects": ["nope"]})
        self.assertEqual((got["effect"]["measured"], got["ladder"]["rung"], got["metric"]),
                         (False, "measure first", "gate failure rate"))
        import inspect

        from kernel import learn

        self.assertIn("lesson_effect(factory, entry)", inspect.getsource(learn.propose))
        self.assertIn('"effect": effect', inspect.getsource(learn.propose))


class EffectChatTest(FactoryTestCase):
    def test_FR_CAU1_AC_4_did_this_change_help_answers_with_the_effect_its_rung_and_the_next_step(self):
        from kernel import automation_suggest
        from kernel.assistant import ask

        def ops(answer):
            return [x["args"]["op"] for x in answer.get("propose") or [] if x.get("action") == "act"]

        demo = self.new(maturity="demo", title="Demo desk")
        demo_ans = ask(self.factory, "did this change help?", persona="operations", project_id=demo.pid, person="Aino")
        self.assertEqual(ops(demo_ans), [])                                         # no probe_production on demo

        p = self.new(maturity="production", title="Loans desk")
        in_service(p, release=1)
        answer = ask(self.factory, "did this change help?", persona="operations", project_id=p.pid, person="Aino")
        self.assertIn("not measured", answer["answer"])
        self.assertIn("Ladder: measure first", answer["answer"])
        self.assertEqual(answer["effect"]["ladder"]["rung"], "measure first")
        self.assertEqual(ops(answer), ["accept_suggestion"])
        for who in ("compliance", "end_user"):
            denied = ask(self.factory, "did this change help?", persona=who, project_id=p.pid, person="Aino")
            self.assertEqual(ops(denied), [], who)                                  # unauthorized persona
        automation_suggest.accept(self.factory, p.pid, "probe_production", person="Aino Example", persona="operations")
        already = ask(self.factory, "did this change help?", persona="operations", project_id=p.pid, person="Aino")
        self.assertEqual(ops(already), [])                                          # already accepted
        answer = ask(self.factory, "auttoiko muutos", persona="operations", project_id=p.pid, person="Aino")
        self.assertIn("Ladder:", answer["answer"])
        answer = ask(self.factory, "did release 7 help", persona="operations", project_id=p.pid, person="Aino")
        self.assertIn("release 7", answer["answer"])


if __name__ == "__main__":
    unittest.main()
