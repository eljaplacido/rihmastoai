"""Model drift comes back as a retrain proposal a person approves; nothing retrains on its own (FR-MLO3, D-0020)."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from smc_fakes import PERSON, in_production  # noqa: E402

from kernel import model_drift  # noqa: E402
from kernel import model_versions as mv
from kernel.canon import Canon  # noqa: E402


def feedback(pid, n, at="2026-11-23T00:00:00Z"):
    return [{"id": f"S-{i:03d}", "project": pid, "at": at, "state": "routed", "text": "the scores feel wrong"}
            for i in range(1, n + 1)]


class ReadTest(FactoryTestCase):
    def test_FR_MLO3_AC_1_drift_is_read_by_rule_and_with_nothing_to_read_it_is_not_measured(self):
        p = self.new(title="Churn model")
        got = model_drift.read(self.factory, p)
        self.assertEqual((got["measured"], got["drifting"]), (False, None))       # no version in production
        in_production(p, 1)
        got = model_drift.read(self.factory, p)
        self.assertEqual((got["measured"], got["drifting"], got["version"]), (False, None, 1))
        self.assertIn("nothing re-measured and no feedback", got["why"])
        self.clock.advance(days=7)
        mv.measure(p, 1, 0.86, person=PERSON, persona="operations")                # holds: 0.86 >= 0.8
        got = model_drift.read(self.factory, p)
        self.assertEqual((got["measured"], got["drifting"]), (True, False))
        self.clock.advance(days=7)
        mv.measure(p, 1, 0.74, person=PERSON, persona="operations")                # a fake eval history falling
        got = model_drift.read(self.factory, p)
        self.assertTrue(got["drifting"])
        self.assertIn("fell to 0.74", got["reasons"][0])
        self.assertEqual([e["value"] for e in got["evals"]], [0.86, 0.74])

    def test_FR_MLO3_AC_1_end_user_feedback_that_repeats_is_drift_too(self):
        p = self.new(title="Churn model")
        in_production(p, 1)
        with mock.patch("kernel.signals.signals", return_value=feedback(p.pid, 2)):
            self.assertFalse(model_drift.read(self.factory, p)["drifting"])
        with mock.patch("kernel.signals.signals", return_value=feedback(p.pid, 3)):
            got = model_drift.read(self.factory, p)
        self.assertTrue(got["drifting"])
        self.assertIn("3 end-user feedback items", got["why"])
        old = feedback(p.pid, 5, at="2026-01-01T00:00:00Z")                         # before it went to production
        with mock.patch("kernel.signals.signals", return_value=old):
            self.assertFalse(model_drift.read(self.factory, p)["measured"])


class CheckTest(FactoryTestCase):
    def test_FR_MLO3_AC_2_a_drift_check_files_one_retrain_proposal_a_person_decides(self):
        p = self.new(title="Churn model")
        in_production(p, 1)
        with self.assertRaises(mv.ModelVersionRefused):
            model_drift.check(self.factory, p, person=PERSON, persona="compliance")
        out = model_drift.check(self.factory, p, person=PERSON, persona="operations")
        self.assertEqual((out["card"], out["measured"]), (None, False))             # not measured: nothing filed
        mv.measure(p, 1, 0.7, person=PERSON, persona="operations")
        out = model_drift.check(self.factory, p, person=PERSON, persona="operations")
        card = next(c for c in Canon(p).cards(kind="update") if c["id"] == out["card"])
        self.assertEqual((card["payload"]["kind"], card["payload"]["replaces"]), ("retrain", 1))
        self.assertIn("replace version 1", card["body"])
        self.assertEqual(card["state"], "open")                                     # waits on a person
        again = model_drift.check(self.factory, p, person=PERSON, persona="operations")
        self.assertEqual((again["card"], again["existing"]), (None, out["card"]))   # one proposal, not two
        self.assertEqual(mv.in_production(p)["version"], 1)                         # nothing retrained or promoted
        self.assertEqual(len(mv.versions(p)), 1)
        logged = [r["event"]["payload"] for r in p.ledger().of_kind("model_drift_checked")]
        self.assertEqual([x["card"] for x in logged], [None, out["card"], None])


class AutomationTest(FactoryTestCase):
    def test_FR_MLO3_AC_4_the_weekly_drift_check_is_an_automation_template_run_by_its_owner(self):
        from kernel import automations, automations_actions, automations_text, model_drift_hook

        self.assertIn("model_drift_check", automations.ACTIONS)
        self.assertIs(automations_actions.HANDLERS["model_drift_check"], model_drift_hook.run)
        template = next(t for t in automations_text.TEMPLATES if t["id"] == "model_drift_weekly")
        self.assertEqual(template["draft"]["action"], {"kind": "model_drift_check"})
        self.assertEqual(template["draft"]["trigger"]["kind"], "schedule")
        p = self.new(title="Churn model")
        a = {"id": "A-1", "name": "Model drift, every week", "owner": {"person": PERSON, "persona": "operations"}}
        self.assertEqual(model_drift_hook.run(self.factory, a, {"project": p.pid}, None)["outcome"], "nothing")
        in_production(p, 1)
        mv.measure(p, 1, 0.5, person=PERSON, persona="operations")
        out = model_drift_hook.run(self.factory, a, {"project": p.pid}, None)
        self.assertEqual((out["outcome"], out["verdict"]), ("done", "failed"))
        self.assertIn("retrain proposal", out["detail"])
        with self.assertRaises(ValueError):
            model_drift_hook.run(self.factory, a, {}, None)


if __name__ == "__main__":
    unittest.main()
