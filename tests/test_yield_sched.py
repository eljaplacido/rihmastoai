"""The yield scheduler in shadow first (FR-F1): yield per lane from verified progress per euro, a Beta-Binomial
reliability that says not measured under five gated runs, an AIMD proposal, the mode platform-wide or per project set
by IT signed and recorded, the pool untouched in shadow, and Ask Rihma's answers."""

import datetime as dt
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import yield_chat, yield_sched  # noqa: E402
from kernel.learn import factory_project  # noqa: E402
from kernel.store import FixedClock  # noqa: E402

AINO = "Aino Example"


def runs(project, model, passed, failed, amount=0.01, priced=True):
    """Builder rounds on ``model``, each with its gate."""
    n = 0
    for verdict in ["passed"] * passed + ["failed"] * failed:
        n += 1
        task = f"T-{model[:3]}{n}"
        cost = {"measured": True, "kind": "local" if amount == 0 else "cloud", "amount": amount} if priced else {
            "measured": False}
        project.log("gnomon_run", {"task": task, "round": 1, "role": "builder", "model": model, "runner": "gnomon",
                                   "cost": cost})
        project.log("gate", {"task": task, "round": 1, "verdict": verdict})


class YieldTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.clock = FixedClock(dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.factory.clock = self.clock
        self.shop = self.new(title="Shop")
        self.env = mock.patch.dict(os.environ, {"GF_LANES_SIZE": "3"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_FR_F1_AC_1_belief_is_not_measured_under_five_gated_runs(self):
        self.assertFalse(yield_sched.belief(2, 1)["measured"])
        b = yield_sched.belief(9, 1)
        self.assertTrue(b["measured"])
        self.assertTrue(b["low"] <= b["mean"] <= b["high"])
        self.assertAlmostEqual(b["mean"], 10 / 12, places=3)

    def test_FR_F1_AC_1_lanes_yield_and_aimd_proposal(self):
        runs(self.shop, "good-model", 9, 1)
        runs(self.shop, "weak-model", 1, 5, amount=0.05)
        got = yield_sched.read(self.factory)
        by = {r["model"]: r for r in got["lanes"]}
        self.assertEqual(by["good-model"]["proposed"], 2, by["good-model"])
        self.assertEqual(by["weak-model"]["proposed"], 1)
        self.assertIn("shrink", by["weak-model"]["why"])
        self.assertGreater(by["good-model"]["yield"], by["weak-model"]["yield"])
        self.assertEqual(got["setting"]["mode"], "shadow")
        self.assertEqual(yield_sched.read(self.factory)["lanes"], got["lanes"], "reading writes nothing")

    def test_FR_F1_AC_1_nothing_run_is_not_measured_never_zero(self):
        got = yield_sched.read(self.factory)
        self.assertEqual(got["lanes"], [])
        self.assertIn("Not measured", got["line"])

    def test_FR_F1_AC_1_free_local_lane_is_not_penalized_against_priced_cloud_yield(self):
        runs(self.shop, "local-free", 9, 1, amount=0.0)
        runs(self.shop, "cloud-paid", 9, 1, amount=0.01)
        runs(self.shop, "unpriced-model", 9, 1, priced=False)
        got = yield_sched.read(self.factory)
        by = {r["model"]: r for r in got["lanes"]}
        self.assertEqual(by["local-free"]["proposed"], 2, by["local-free"])
        self.assertTrue(by["local-free"]["why"].startswith("grow"), by["local-free"])
        self.assertEqual(by["cloud-paid"]["proposed"], 2, by["cloud-paid"])
        self.assertEqual(by["unpriced-model"]["proposed"], 2, by["unpriced-model"])
        self.assertNotIn("median", by["unpriced-model"]["why"], by["unpriced-model"])

    def test_FR_F1_AC_2_mode_is_set_by_it_signed_and_recorded_platform_or_project(self):
        from kernel import teams

        with mock.patch.object(teams, "is_solo", return_value=False):
            with self.assertRaises(yield_sched.CapacityRefused):
                yield_sched.set_mode(self.factory, "applied", person=AINO, persona="developer")
            with self.assertRaises(yield_sched.CapacityRefused):
                yield_sched.set_mode(self.factory, "applied", person="agent", persona="it")
            yield_sched.set_mode(self.factory, "applied", person=AINO, persona="it", project=self.shop.pid)
        self.assertEqual(yield_sched.mode_for(self.factory, self.shop.pid), ("applied", "project"))
        self.assertEqual(yield_sched.mode_for(self.factory, "other"), ("shadow", "default"))
        led = factory_project(self.factory).ledger()
        self.assertTrue(led.of_kind("capacity_mode_set"))
        self.assertTrue(led.of_kind("capacity_proposed"))

    def test_FR_F1_AC_2_shadow_keeps_the_pool_applied_takes_the_proposal_bounded(self):
        runs(self.shop, "good-model", 9, 1)
        with mock.patch.dict(os.environ, {"RIHMASTO_HOME": str(self.factory.home), "GF_LANES_MAX": "4"}):
            self.assertEqual(yield_sched.pool_size(), 3)
            yield_sched.set_mode(self.factory, "applied", person=AINO, persona="it")
            self.assertEqual(yield_sched.pool_size(), 4)
            self.assertEqual(yield_sched.pool_size(), 4, "bounded by GF_LANES_MAX")
            self.assertEqual(yield_sched.read(self.factory)["pool"]["current"], 4)

    def test_FR_F1_AC_2_applied_shrinks_the_pool_for_unreliable_lanes(self):
        runs(self.shop, "weak-model", 1, 5, amount=0.05)
        with mock.patch.dict(os.environ, {"RIHMASTO_HOME": str(self.factory.home)}):
            yield_sched.set_mode(self.factory, "applied", person=AINO, persona="it")
            self.assertLess(yield_sched.pool_size(), 3)

    def test_FR_F1_AC_2_applied_follows_the_latest_yield(self):
        runs(self.shop, "good-model", 9, 1)
        with mock.patch.dict(os.environ, {"RIHMASTO_HOME": str(self.factory.home), "GF_LANES_MAX": "6"}):
            yield_sched.set_mode(self.factory, "applied", person=AINO, persona="it")
            self.assertEqual(yield_sched.pool_size(), 4)
            self.assertEqual(yield_sched.pool_size(), 4, "no new evidence: no new step")
            runs(self.shop, "next-model", 9, 1)
            self.assertEqual(yield_sched.pool_size(), 5, "new verified progress: one more lane")
            for bad in ("bad-a", "bad-b", "bad-c"):
                runs(self.shop, bad, 1, 5, amount=0.05)
            self.assertEqual(yield_sched.pool_size(), 2, "more lanes would shrink than grow: halved")
            led = factory_project(self.factory).ledger().of_kind("capacity_proposed")
            self.assertEqual(led[-1]["event"]["payload"]["person"], AINO, "under IT's standing setting")

    def test_FR_F1_AC_2_applied_for_one_project_sizes_only_its_lanes(self):
        runs(self.shop, "good-model", 9, 1)
        other = self.new(title="Garden")
        with mock.patch.dict(os.environ, {"RIHMASTO_HOME": str(self.factory.home), "GF_LANES_MAX": "4"}):
            yield_sched.set_mode(self.factory, "applied", person=AINO, persona="it", project=self.shop.pid)
            self.assertEqual(yield_sched.pool_size(self.shop.pid), 4)
            self.assertEqual(yield_sched.pool_size(other.pid), 3)
            self.assertEqual(yield_sched.pool_size(), 3)
            from kernel.lanes import Lanes

            self.assertEqual(Lanes(self.tmp / "lanes", project=self.shop.pid).size, 4)

    def test_FR_F1_AC_3_ask_rihma_reads_and_proposes_to_it_only(self):
        runs(self.shop, "good-model", 9, 1)
        got = yield_chat.answer(self.factory, "how is capacity shared?", None, "ai_architect")
        self.assertEqual(got["by"], "rule")
        self.assertIn("good-model", got["answer"])
        rel = yield_chat.answer(self.factory, "which model is most reliable?", None, "developer")
        self.assertIn("% of gates passed", rel["answer"])
        builders = yield_chat.answer(self.factory, "which model is reliable for builders?", None, "developer")
        self.assertIn("good-model", builders["answer"])
        none = yield_chat.answer(self.factory, "which model is reliable for verifiers?", None, "developer")
        self.assertIn("Not measured", none["answer"])
        from kernel import teams

        with mock.patch.object(teams, "is_solo", return_value=False):
            no = yield_chat.answer(self.factory, "switch capacity to applied", None, "developer")
            self.assertFalse([p for p in no["propose"] if p["action"] == "act"])
            yes = yield_chat.answer(self.factory, "switch capacity to applied", None, "it")
        act = [p for p in yes["propose"] if p["action"] == "act"]
        self.assertEqual(act[0]["args"]["op"], "set_capacity_mode")
        self.assertEqual(act[0]["args"]["call"]["path"], "/api/capacity/mode")
        self.assertEqual(act[0]["scope"], "platform")

    def test_FR_F1_AC_3_an_unknown_project_is_said_never_platform_wide(self):
        got = yield_chat.answer(self.factory, "switch capacity to applied for Nowhere Project", None, "it")
        self.assertFalse([p for p in got["propose"] if p["action"] == "act"])
        self.assertIn("No project called Nowhere Project", got["answer"])
        self.assertNotIn("platform-wide.", got["answer"].split(";")[0])
        shop = yield_chat.answer(self.factory, "switch capacity to applied for Shop", None, "it")
        act = [p for p in shop["propose"] if p["action"] == "act"]
        self.assertEqual(act[0]["args"]["call"]["body"], {"mode": "applied", "project": self.shop.pid})


if __name__ == "__main__":
    unittest.main()
