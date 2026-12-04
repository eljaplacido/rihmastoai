"""Model versions: a register per project, a person's promotion through an eval gate and a one-step rollback
(FR-MLO1, D-0020)."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from smc_fakes import PERSON, cli, in_production, record, sha  # noqa: E402
from test_brief_m import _payloads as kinds  # noqa: E402  (a project's records of one kind)
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import model_versions as mv  # noqa: E402

Refused = mv.ModelVersionRefused


class RegisterTest(FactoryTestCase):
    def test_FR_MLO1_AC_1_a_version_is_registered_with_its_hashes_data_cards_run_and_evaluation(self):
        p = self.new(title="Churn model")
        for bad, why in ((record(datasets=[]), "datasets"),
                         (record(weights_sha256="not-a-hash"), "sha256"),
                         (record(run={"config_sha256": sha("c"), "seed": "7", "command": "x"}), "seed"),
                         (record(evaluation={**record()["evaluation"], "holdout": "0.93"}), "holdout"),
                         (record(model_card=""), "model card")):
            with self.subTest(why=why), self.assertRaises(Refused) as caught:
                mv.register(p, bad, person=PERSON, persona="developer")
            self.assertIn(why, str(caught.exception))
        no_card = record()
        no_card["datasets"][0]["card"].pop("personal_data")
        with self.assertRaises(Refused) as caught:                                  # a dataset without its card
            mv.register(p, no_card, person=PERSON, persona="developer")
        self.assertIn("personal_data", str(caught.exception))
        with self.assertRaises(Refused):
            mv.register(p, record(), person=PERSON, persona="business_owner")      # not a registrar
        with self.assertRaises(Refused):
            mv.register(p, record(), person="assistant", persona="developer")      # not a person
        self.assertEqual(mv.versions(p), [])
        first = mv.register(p, record(0.9), person=PERSON, persona="developer")
        second = mv.register(p, record(0.85, weights_sha256=sha("w2")), person=PERSON, persona="ai_architect")
        self.assertEqual((first["version"], first["stage"], second["version"]), (1, "candidate", 2))
        self.assertEqual(first["datasets"][0]["card"]["licence"], "CC0-1.0")
        self.assertEqual(second["evaluation"]["regression"], {"vs_base": 0.35, "vs_previous": -0.05, "previous": 1})
        logged = kinds(p, "model_version_registered")
        self.assertEqual([x["version"] for x in logged], [1, 2])
        self.assertEqual(logged[0]["datasets"], [sha("train rows")])
        self.assertTrue(first["gate"]["holds"])


class PromoteTest(FactoryTestCase):
    def test_FR_MLO1_AC_2_a_person_promotes_one_step_at_a_time_only_when_the_eval_gate_holds(self):
        p = self.new(title="Churn model")
        v = mv.register(p, record(0.9), person=PERSON, persona="developer")["version"]
        with self.assertRaises(Refused):                                            # one step at a time
            mv.promote(p, v, "production", person=PERSON, persona="product_owner", reason="skip it")
        with self.assertRaises(Refused):                                            # a reason, always
            mv.promote(p, v, "staging", person=PERSON, persona="developer", reason=" ")
        mv.promote(p, v, "staging", person=PERSON, persona="developer", reason="it holds")
        with self.assertRaises(Refused):                                            # production is narrower
            mv.promote(p, v, "production", person=PERSON, persona="developer", reason="go")
        out = mv.promote(p, v, "production", person=PERSON, persona="product_owner", reason="it holds")
        self.assertEqual((out["stage"], mv.in_production(p)["version"]), ("production", 1))
        self.assertEqual([(h["from"], h["to"]) for h in out["history"]], [("candidate", "staging"),
                                                                          ("staging", "production")])
        self.assertEqual([x["to"] for x in kinds(p, "model_version_promoted")], ["staging", "production"])

    def test_FR_MLO1_AC_2_not_measured_blocks_with_its_reason_and_never_passes(self):
        p = self.new(title="Churn model")
        cases = {
            "no value": (record(evaluation={**record()["evaluation"], "value": None}), "not measured: no value"),
            "no threshold": (record(threshold=None), "not measured: no threshold"),
            "under": (record(0.7, threshold=0.8), "does not meet its threshold"),
            "holdout failed": (record(holdout="failed"), "the holdout failed"),
            "holdout unread": (record(holdout="not measured"), "the holdout is not measured"),
        }
        for name, (rec, why) in cases.items():
            with self.subTest(name=name):
                v = mv.register(p, rec, person=PERSON, persona="developer")
                self.assertFalse(v["gate"]["holds"])
                self.assertTrue(any(why in w for w in v["gate"]["why"]), v["gate"]["why"])
                with self.assertRaises(Refused) as caught:
                    mv.promote(p, v["version"], "staging", person=PERSON, persona="developer", reason="try")
                self.assertIn(why, str(caught.exception))

    def test_FR_MLO1_AC_2_a_regression_against_the_version_in_production_blocks(self):
        p = self.new(title="Churn model")
        in_production(p, 1)                                                         # version 1 at 0.9
        worse = mv.register(p, record(0.85, threshold=0.8), person=PERSON, persona="developer")
        self.assertIn("regresses against version 1", " ".join(worse["gate"]["why"]))
        better = mv.register(p, record(0.95), person=PERSON, persona="developer")
        self.assertTrue(better["gate"]["holds"])                                    # better than 0.9 in production


class RollbackTest(FactoryTestCase):
    def test_FR_MLO1_AC_3_a_rollback_puts_the_previous_production_version_back_in_one_step(self):
        p = self.new(title="Churn model")
        with self.assertRaises(Refused):
            mv.rollback(p, person=PERSON, persona="operations", reason="no model yet")
        in_production(p, 1)
        with self.assertRaises(Refused) as caught:
            mv.rollback(p, person=PERSON, persona="operations", reason="nothing before")
        self.assertIn("no earlier production version", str(caught.exception))
        in_production(p, 1)                                                         # version 2 supersedes 1
        self.assertEqual([v["stage"] for v in mv.versions(p)], ["superseded", "production"])
        with self.assertRaises(Refused):
            mv.rollback(p, person=PERSON, persona="compliance", reason="no")
        out = mv.rollback(p, person=PERSON, persona="operations", reason="version 2 drifts")
        self.assertEqual((out["from"], out["to"]), (2, 1))
        self.assertEqual([v["stage"] for v in mv.versions(p)], ["production", "rolled_back"])
        self.assertEqual(kinds(p, "model_rolled_back")[-1]["reason"], "version 2 drifts")
        self.assertIsNone(mv.previous_production(p))                                # rolled-back v2 is not offered back
        self.assertIsNone(mv.view(p)["rollback_to"])
        with self.assertRaises(Refused):
            mv.rollback(p, person=PERSON, persona="operations", reason="cannot go back to rolled-back v2")

    def test_FR_MLO1_AC_3_rolling_back_twice_walks_back_to_earlier_superseded_versions_not_rolled_back(self):
        p = self.new(title="Churn model")
        in_production(p, 3)                                                         # v1 -> v2 -> v3
        first = mv.rollback(p, person=PERSON, persona="operations", reason="v3 drifts")
        self.assertEqual((first["from"], first["to"]), (3, 2))
        self.assertEqual(mv.previous_production(p)["version"], 1)                   # v1, not rolled-back v3
        second = mv.rollback(p, person=PERSON, persona="operations", reason="v2 drifts too")
        self.assertEqual((second["from"], second["to"]), (2, 1))
        self.assertEqual([v["stage"] for v in mv.versions(p)], ["production", "rolled_back", "rolled_back"])
        self.assertIsNone(mv.previous_production(p))


class MeasureTest(FactoryTestCase):
    def test_FR_MLO1_AC_4_a_re_measurement_is_recorded_signed_and_feeds_the_view_and_the_eval_trend(self):
        p = self.new(title="Churn model")
        self.assertEqual(mv.trend(self.factory)["measured"], False)                 # not measured, never 0
        in_production(p, 1)
        with self.assertRaises(Refused):
            mv.measure(p, 1, None, person=PERSON, persona="developer")              # no value is no measurement
        with self.assertRaises(Refused):
            mv.measure(p, 1, 0.8, person=PERSON, persona="business_owner")
        with self.assertRaises(mv.NoSuchVersion):
            mv.measure(p, 9, 0.8, person=PERSON, persona="developer")
        out = mv.measure(p, 1, 0.82, person=PERSON, persona="operations", source="weekly eval")
        self.assertEqual((out["evals"][-1]["value"], out["gate"]["value"]), (0.82, 0.82))
        from kernel import model_drift

        view = mv.view(p)
        self.assertEqual((view["production"], view["rollback_to"], view["scope"]), (1, None, "project"))
        self.assertEqual(view["checkers"], list(model_drift.CHECKERS))
        trend = mv.trend(self.factory)
        self.assertTrue(trend["measured"])
        self.assertEqual(trend["rows"][0]["values"], [0.9, 0.82])
        self.assertEqual(kinds(p, "model_eval_measured")[-1]["source"], "weekly eval")


class RoutesTest(CockpitTestCase):
    def test_FR_MLO1_AC_6_the_register_reads_without_approval_and_its_writes_are_signed_through_the_routes(self):
        p = self.new(title="Churn model")
        base = f"/api/projects/{p.pid}/model-versions"
        status, view, _ = self.call("GET", base)
        self.assertEqual((status, view["versions"], view["drift"]["measured"]), (200, [], False))
        status, body, _ = self.call("POST", base + "/register", {"record": "x", "person": PERSON,
                                                                   "persona": "developer"})
        self.assertEqual(status, 400)
        status, body, _ = self.call("POST", base + "/register", {"record": record(), "person": PERSON,
                                                                   "persona": "developer"})
        self.assertEqual((status, body["version"]), (201, 1))
        status, body, _ = self.call("POST", base + "/1/promote", {"to": "staging", "reason": "holds",
                                                                    "person": PERSON, "persona": "developer"})
        self.assertEqual((status, body["stage"]), (200, "staging"))
        status, body, _ = self.call("POST", base + "/1/promote", {"to": "production", "reason": "holds",
                                                                    "person": PERSON, "persona": "developer"})
        self.assertGreaterEqual(status, 400)
        status, body, _ = self.call("POST", base + "/1/measure", {"value": 0.88, "person": PERSON,
                                                                    "persona": "developer"})
        self.assertEqual(status, 200)
        status, body, _ = self.call("POST", base + "/rollback", {"reason": "x", "person": PERSON,
                                                                   "persona": "operations"})
        self.assertGreaterEqual(status, 400)                                         # nothing in production
        status, body, _ = self.call("POST", base + "/drift-check", {"person": PERSON, "persona": "developer"})
        self.assertEqual((status, body["measured"]), (200, False))
        status, dash, _ = self.call("GET", "/api/dashboard")
        self.assertEqual((status, dash["eval_trend"]["measured"]), (200, False))     # none in production yet
        self.call("POST", base + "/1/promote", {"to": "production", "reason": "holds", "person": PERSON,
                                                "persona": "product_owner"})
        status, dash, _ = self.call("GET", "/api/dashboard")
        self.assertEqual(dash["eval_trend"]["rows"][0]["values"], [0.9, 0.88])     # the eval_trend widget reads it


class CliTest(FactoryTestCase):
    def run_cli(self, *argv):
        return cli(self.factory, *argv)

    def test_FR_MLO1_AC_6_rihmasto_model_version_registers_promotes_measures_and_rolls_back(self):
        p = self.new(title="Churn model")
        who = ["--person", PERSON]
        rec = self.tmp / "run-record.json"
        rec.write_text(json.dumps(record()), encoding="utf-8")
        code, out, _ = self.run_cli("model-version", "list", p.pid)
        self.assertEqual((code, out.strip()), (0, "No model version registered yet."))
        self.assertEqual(self.run_cli("model-version", "register", p.pid, "--record", str(rec), *who,
                                      "--persona", "developer")[0], 0)
        for to, persona in (("staging", "developer"), ("production", "product_owner")):
            self.assertEqual(self.run_cli("model-version", "promote", p.pid, "1", "--to", to, "--reason", "holds",
                                          *who, "--persona", persona)[0], 0)
        code, _, err = self.run_cli("model-version", "rollback", p.pid, "--reason", "x", *who, "--persona", "it")
        self.assertEqual(code, 2)
        self.assertIn("no earlier production version", err)
        code, out, _ = self.run_cli("model-version", "measure", p.pid, "1", "--value", "0.5", *who,
                                    "--persona", "operations")
        self.assertEqual(code, 0)
        code, out, _ = self.run_cli("model-version", "drift", p.pid, *who, "--persona", "operations")
        self.assertEqual(code, 0)
        self.assertIn("retrain proposal", out)
        code, out, _ = self.run_cli("model-version", "list", p.pid, "--json")
        self.assertTrue(json.loads(out)["drift"]["drifting"])


if __name__ == "__main__":
    unittest.main()
