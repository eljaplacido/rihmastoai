"""What maintain and evolve means for a project in service: its health, retiring it, adoption to maintain and the
command line (FR-STG8, D-0021)."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from smc_fakes import PERSON, cli, in_production, in_service  # noqa: E402

from kernel import incidents, maintain_stage, project_archive, stage8  # noqa: E402
from kernel.canon import Canon  # noqa: E402


class HealthTest(FactoryTestCase):
    def test_FR_STG8_AC_4_stage_8_health_is_read_from_the_records_and_not_measured_is_never_0(self):
        p = self.new(maturity="production", title="Loans desk")
        h = stage8.maintain_health(self.factory, p)
        self.assertEqual((h["stage"], h["in_maintain"], h["scope"]), (1, False, "project"))
        self.assertEqual((h["release"]["state"], h["release"]["release"]), ("not measured", None))
        in_service(p, release=2)
        h = stage8.maintain_health(self.factory, p)
        self.assertEqual((h["release"]["release"], h["release"]["evidence"]), (2, "not measured"))   # no probe yet
        self.assertIn("no production probe has run", h["release"]["why"])
        self.assertEqual([n["step"] for n in h["next"]][:1], ["measure"])                         # due says why
        self.clock.advance(days=3)
        in_service(p, release=2, probe="passed")
        maintain_stage.enter_if_due(p)
        Canon(p).card("incident", "Production probe failed on /health", refs={"release": 2})
        Canon(p).card("update", "A dependency has a fix")
        Canon(p).card("change", "Add an export")
        own = incidents.open_incident(self.factory, kind="server_error", where="/api/x", message="boom",
                                      project=p.pid)["id"]
        self.clock.advance(days=2)
        h = stage8.maintain_health(self.factory, p)
        self.assertTrue(h["in_maintain"])
        self.assertEqual(h["entered"]["by"], "rule")
        self.assertEqual((h["incidents"]["count"], h["updates"]["count"], h["changes"]["count"]), (2, 1, 1))
        self.assertIn(own, [i["id"] for i in h["incidents"]["items"]])
        self.assertEqual((h["release"]["evidence"], h["release"]["age_days"]), ("holds", 2.0))
        steps = [n["step"] for n in h["next"]]
        self.assertEqual(steps[:2], ["incidents", "updates"])                                    # most urgent first
        self.assertEqual(h["automations"]["state"], "measured")

    def test_FR_STG8_AC_4_a_part_that_cannot_be_read_says_not_measured_with_why(self):
        p = self.new(maturity="production")
        in_service(p, release=1, probe="failed")
        from unittest import mock

        with mock.patch.object(stage8, "_cards", side_effect=OSError("the canon is locked")):
            h = stage8.maintain_health(self.factory, p)
        for key in ("changes", "incidents", "updates"):
            self.assertEqual((h[key]["state"], h[key]["count"]), ("not measured", None), key)
            self.assertIn("the canon is locked", h[key]["why"], key)
        with mock.patch.object(stage8, "_heal", side_effect=OSError("incidents unreadable")):
            h_inc = stage8.maintain_health(self.factory, p)
        self.assertEqual((h_inc["incidents"]["state"], h_inc["incidents"]["count"]), ("not measured", None))
        self.assertIn("incidents unreadable", h_inc["incidents"]["why"])
        with mock.patch.object(stage8, "_models_waiting", side_effect=OSError("models unreadable")):
            h_upd = stage8.maintain_health(self.factory, p)
        self.assertEqual((h_upd["updates"]["state"], h_upd["updates"]["count"]), ("not measured", None))
        self.assertIn("models unreadable", h_upd["updates"]["why"])
        self.assertEqual(h["release"]["evidence"], "no longer holds")
        self.assertIn("incidents", [n["step"] for n in h["next"]])

    def test_FR_STG8_AC_4_waiting_model_versions_count_as_updates(self):
        p = self.new(maturity="production")
        in_service(p, release=1, probe="passed")
        in_production(p, 1)
        from smc_fakes import record

        from kernel import model_versions

        model_versions.register(p, record(0.95), person=PERSON, persona="developer")
        h = stage8.maintain_health(self.factory, p)
        self.assertEqual(h["updates"]["count"], 1)
        self.assertEqual(h["updates"]["items"][0]["id"], "v2")


class RetireTest(FactoryTestCase):
    def test_FR_STG8_AC_5_retiring_is_signed_recorded_then_archived_with_its_records_kept_and_restorable(self):
        p = self.new(maturity="production", title="Old desk")
        refused = stage8.RetireRefused
        with self.assertRaises(refused):                                                   # not in service
            stage8.retire(self.factory, p, person=PERSON, persona="business_owner", reason="replaced")
        in_service(p, release=4, probe="passed")
        maintain_stage.enter_if_due(p)
        for person, persona, reason in (("assistant", "business_owner", "replaced"), (PERSON, "developer", "replaced"),
                                        (PERSON, "business_owner", " ")):
            with self.assertRaises(refused):
                stage8.retire(self.factory, p, person=person, persona=persona, reason=reason)
        self.assertFalse(p.meta.get("archived"))
        before = len(p.ledger().records())
        out = stage8.retire(self.factory, p, person=PERSON, persona="business_owner", reason="replaced by the new desk")
        self.assertEqual((out["retired"], out["release"], out["stage"]), (True, 4, 8))
        kinds = [r["event"]["kind"] for r in p.ledger().records()[before:]]
        self.assertEqual(kinds[:2], ["project_retired", "project_archived"])           # recorded first, then archived
        again = self.factory.project(p.pid)
        self.assertTrue(project_archive.is_archived(again))
        self.assertIn("retired: replaced by the new desk", again.meta["archived"]["reason"])
        self.assertGreaterEqual(len(again.ledger().records()), before + 2)                # its records kept
        with self.assertRaises(refused):
            stage8.retire(self.factory, again, person=PERSON, persona="business_owner", reason="twice")
        project_archive.restore(self.factory, p.pid, person=PERSON, persona="business_owner")
        self.assertFalse(project_archive.is_archived(self.factory.project(p.pid)))


class AdoptedTest(FactoryTestCase):
    def test_FR_STG8_AC_6_a_project_adopted_to_be_maintained_starts_in_maintain_and_evolve(self):
        from kernel.adopt import _stage

        for intent, stage in (("maintain", 8), ("improve", 5), ("monitor", 7)):
            p = self.factory.new_project(f"Adopted {intent}", mode="assume", maturity="production")
            _stage(p, {"requirements": []}, SimpleNamespace(intent=intent, base_url=None))
            self.assertEqual(p.meta["stage"], stage, intent)
            staged = p.ledger().of_kind("adoption_staged")[-1]["event"]["payload"]
            if intent == "maintain":
                self.assertIn("stage 8", staged["why"])
                from kernel import adopted_state

                p.update_meta(source_kind="adopted", intent="maintain")
                p.write("adopted.json", {"intent": "maintain", "took": "commit"})
                self.assertIn("Adopted, maintaining (stage 8, maintain and evolve)", adopted_state.state(p)["line"])


class CliTest(FactoryTestCase):
    def run_cli(self, *argv):
        return cli(self.factory, *argv)

    def test_FR_STG8_AC_9_rihmasto_maintain_shows_enters_retires_and_reads_the_effect(self):
        p = self.new(maturity="production", title="Cli desk")
        in_service(p, release=2)
        code, out, _ = self.run_cli("maintain", "show", p.pid, "--json")
        self.assertEqual((code, json.loads(out)["stage"]), (0, 7))
        code, out, _ = self.run_cli("maintain", "show", p.pid)
        self.assertIn("incidents open", out)
        code, _, err = self.run_cli("maintain", "enter", p.pid, "--reason", "it runs", "--person", PERSON,
                                    "--persona", "compliance")
        self.assertEqual(code, 2)
        self.assertIn("may not move", err)
        code, out, _ = self.run_cli("maintain", "enter", p.pid, "--reason", "it runs", "--person", PERSON,
                                    "--persona", "operations")
        self.assertEqual(code, 0)
        self.assertIn("stage 8", out)
        self.assertEqual(self.factory.project(p.pid).meta["stage"], 8)
        code, out, _ = self.run_cli("maintain", "effect", p.pid, "--json")
        self.assertEqual((code, json.loads(out)["ladder"]["rung"]), (0, "measure first"))
        code, out, _ = self.run_cli("maintain", "retire", p.pid, "--reason", "replaced", "--person", PERSON,
                                    "--persona", "it")
        self.assertEqual(code, 0)
        self.assertTrue(project_archive.is_archived(self.factory.project(p.pid)))


if __name__ == "__main__":
    unittest.main()
