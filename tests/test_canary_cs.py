"""The canary's anytime-valid confidence sequence, read at every look and recorded in shadow (FR-CAU2)."""

import random
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import canary_cs, operate  # noqa: E402


class ReadingTest(unittest.TestCase):
    def test_FR_CAU2_AC_1_a_reading_is_promote_abort_or_continue_with_its_interval(self):
        self.assertEqual(canary_cs.reading(0, 0)["decision"], "continue")            # nothing seen: not measured
        self.assertIn("not measured", canary_cs.reading(0, 0)["why"])
        clean = canary_cs.reading(0, 10000, 0, 10000)       # bounded, so wide: thousands a side
        self.assertEqual(clean["decision"], "promote")
        self.assertLessEqual(clean["interval"][1], 0.02)
        bad = canary_cs.reading(800, 2000, 20, 2000)                                  # 40 % against 1 %
        self.assertEqual(bad["decision"], "abort")
        self.assertGreater(bad["interval"][0], 0.02)
        early = canary_cs.reading(1, 10, 0, 10)
        self.assertEqual(early["decision"], "continue")                              # too early to say either way
        self.assertLess(early["interval"][0], 0.02)
        self.assertGreater(early["interval"][1], 0.02)
        self.assertEqual(canary_cs.reading(0, 4000)["current_n"], 0)                   # no current: held against 0
        self.assertGreater(canary_cs.half_width(10, 0.05), canary_cs.half_width(1000, 0.05))
        looks = canary_cs.sequence([(0, 10, 0, 10), (0, 100, 0, 100), (0, 10000, 0, 10000)])
        self.assertEqual([r["decision"] for r in looks], ["continue", "continue", "promote"])

    def test_FR_CAU2_AC_2_over_many_looks_the_sequence_claims_wrongly_at_most_alpha_of_the_time(self):
        rnd = random.Random(20261203)
        streams, looks_each, step, rate = 200, 40, 25, 0.05
        false_aborts = false_promotes = 0
        for _ in range(streams):
            ce = be = n = 0
            aborted = promoted = False
            for _ in range(looks_each):
                ce += sum(rnd.random() < rate for _ in range(step))
                be += sum(rnd.random() < rate for _ in range(step))
                n += step
                got = canary_cs.reading(ce, n, be, n, tolerance=0.0)                 # the truth: a difference of 0
                aborted = aborted or got["decision"] == "abort"
                promoted = promoted or got["decision"] == "promote"
            false_aborts += aborted
            false_promotes += promoted
        self.assertLessEqual(false_aborts / streams, canary_cs.ALPHA)               # stopped at any look, still alpha
        self.assertLessEqual(false_promotes / streams, canary_cs.ALPHA)


class ShadowTest(FactoryTestCase):
    def test_FR_CAU2_AC_3_the_canary_records_the_sequence_beside_its_own_decision_and_changes_nothing(self):
        p = self.new(maturity="production")
        states = {"candidate": {"release": 2, "base_url": "http://candidate", "rev12": "c2"},
                  "current": {"release": 1, "base_url": "http://current", "rev12": "c1"}}
        rounds = {"http://candidate": {"checks": 5, "failed": 1}, "http://current": {"checks": 5, "failed": 0}}
        with mock.patch.object(operate, "slot_state", lambda project, env, slot: states.get(slot)), \
                mock.patch.object(operate, "load_scenarios", lambda project, kinds: []), \
                mock.patch.object(operate, "_probe_round", lambda url, rev, scenarios: dict(rounds[url])):
            out = operate.canary(p, "production", shadow_report={"entries": []}, tolerance=0.02, min_sample=5)
        self.assertEqual(out["decision"], "abort")                                    # the fixed-sample rule's
        seq = out["canary_sequence"]
        self.assertEqual((seq["mode"], seq["scope"], seq["decided"]), ("shadow", "platform default", False))
        self.assertEqual(seq["decision"], "continue")                                 # 10 looks: too few to claim
        self.assertEqual(seq["canary_decision"], "abort")
        self.assertTrue(seq["agrees"])                                                # continue never contradicts
        saved = p.read("ops/canary/2.json")
        self.assertEqual(saved["canary_sequence"]["interval"], seq["interval"])
        from kernel.maintain_stage import canary_records

        self.assertEqual([r["release"] for r in canary_records(p)], [2])
        self.assertEqual(canary_cs.mode(p), {"mode": "shadow", "scope": "platform default", "decides": False})


if __name__ == "__main__":
    unittest.main()
