"""Ask Rihma about a project in service, and the Maintain view's routes (FR-STG8, FR-CAU1, FR-CAU2, FR-G9).

Every answer is by rule from the records: stage-8 health in words with the next steps, Move to maintain and Retire
proposed as the signed operations the Maintain view sends, a persona that may not told whose act it is. Nothing is
written before Confirm; Confirm goes through the same routes, signed and ledgered. Reads need no approval."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from smc_fakes import PERSON, in_service  # noqa: E402
from test_choices_chat import acts  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import incidents, project_archive  # noqa: E402
from kernel.assistant import ask  # noqa: E402


class MaintainChatCase(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(maturity="production", title="Loans desk")

    def ask(self, words, persona="operations", project=None):
        return ask(self.factory, words, persona=persona, project_id=(project or self.p).pid, person=PERSON)

    def confirm(self, proposal, persona="operations"):
        call = proposal["args"]["call"]
        status, body, _ = self.call(call["method"], call["path"], {**call["body"], "person": PERSON,
                                                                   "persona": persona})
        self.assertIn(status, (200, 201), body)
        return body


class AskTest(MaintainChatCase):
    def test_FR_STG8_AC_7_how_is_it_in_service_answers_from_the_records_and_proposes_move_to_maintain(self):
        in_service(self.p, release=2, probe="failed")
        answer = self.ask("how is it doing in production?")
        self.assertIn("at stage 7", answer["answer"])
        self.assertIn("release 2", answer["answer"])
        self.assertIn("no longer holds", answer["answer"])
        self.assertEqual(answer["navigate"]["route"], f"#/p/{self.p.pid}/maintain")
        self.assertNotIn("move_to_maintain", [m["args"]["op"] for m in acts(answer)])   # not measured as passing
        self.clock.advance(minutes=10)
        in_service(self.p, release=2, probe="passed")
        before = len(self.p.ledger().records())
        answer = self.ask("miten palvelu voi")
        made = [m for m in acts(answer) if m["args"]["op"] == "move_to_maintain"]
        self.assertEqual(len(made), 1)
        self.assertEqual(len(self.p.ledger().records()), before, "nothing is written before Confirm")
        self.confirm(made[0])
        self.assertEqual(self.factory.project(self.p.pid).meta["stage"], 8)
        moved = self.p.ledger().of_kind("stage_changed")[-1]["event"]["payload"]
        self.assertEqual((moved["person"], moved["persona"], moved["to"]), (PERSON, "operations", 8))

    def test_FR_STG8_AC_7_move_it_to_maintain_says_whose_act_it_is_and_when_it_cannot(self):
        answer = self.ask("move it to maintain")
        self.assertEqual(acts(answer), [])
        self.assertIn("no release in production", answer["answer"])
        in_service(self.p, release=1)
        answer = self.ask("move it to maintain", persona="compliance")
        self.assertEqual(acts(answer), [])
        self.assertIn("is for the", answer["answer"])
        answer = self.ask("move it to maintain because customers rely on it")
        made = acts(answer)
        self.assertEqual(made[0]["args"]["call"]["body"]["reason"], "customers rely on it")
        self.assertIn("not measured yet", answer["answer"])                      # what the person knew is said

    def test_FR_STG8_AC_7_retire_asks_for_a_reason_then_proposes_and_confirm_archives_it(self):
        answer = self.ask("retire this project because it was replaced")
        self.assertIn("archive it instead", answer["answer"])                   # not in service
        in_service(self.p, release=3, probe="passed")
        answer = self.ask("retire this project", persona="business_owner")
        self.assertEqual(acts(answer), [])
        self.assertIn("Say why it is retired", answer["answer"])
        answer = self.ask("retire this project", persona="developer")
        self.assertIn("is for the", answer["answer"])
        made = acts(self.ask("retire this project because the new desk replaced it", persona="business_owner"))
        self.assertEqual([m["args"]["op"] for m in made], ["retire_project"])
        self.confirm(made[0], persona="business_owner")
        self.assertTrue(project_archive.is_archived(self.factory.project(self.p.pid)))
        self.assertEqual(self.p.ledger().of_kind("project_retired")[-1]["event"]["payload"]["reason"],
                         "the new desk replaced it")

    def test_FR_STG8_AC_7_outside_a_project_it_says_to_open_one(self):
        answer = ask(self.factory, "how is it in service", persona="operations", project_id=None, person=PERSON)
        self.assertIn("open the project", answer["answer"])

    def test_FR_STG8_AC_7_how_is_it_in_service_only_proposes_automations_the_persona_may_accept(self):
        in_service(self.p, release=2, probe="passed")
        for who in ("end_user", "compliance"):
            with self.subTest(persona=who):
                answer = self.ask("how is it in service?", persona=who)
                proposed = [m for m in acts(answer) if m["args"]["op"] == "accept_suggestion"]
                self.assertNotIn("probe_production", [m["args"].get("suggestion") for m in proposed])
                for m in proposed:
                    self.confirm(m, persona=who)


class RoutesTest(MaintainChatCase):
    def test_FR_STG8_AC_8_the_maintain_reads_need_no_approval_and_its_writes_are_signed_and_ledgered(self):
        in_service(self.p, release=2, probe="passed")
        before = len(self.p.ledger().records())
        status, health, _ = self.call("GET", f"/api/projects/{self.p.pid}/maintain")
        self.assertEqual((status, health["stage"], health["release"]["evidence"]), (200, 7, "holds"))
        status, effect, _ = self.call("GET", f"/api/projects/{self.p.pid}/effect")
        self.assertEqual((status, effect["ladder"]["rung"]), (200, "measure first"))
        status, canary, _ = self.call("GET", f"/api/projects/{self.p.pid}/canary")
        self.assertEqual((status, canary["rows"], canary["mode"]["mode"]), (200, [], "shadow"))
        self.assertEqual(len(self.p.ledger().records()), before, "a read writes nothing")
        status, body, _ = self.call("POST", f"/api/projects/{self.p.pid}/maintain/enter",
                                    {"reason": "it runs", "person": PERSON, "persona": "compliance"})
        self.assertGreaterEqual(status, 400)
        status, body, _ = self.call("POST", f"/api/projects/{self.p.pid}/maintain/enter",
                                    {"reason": "it runs", "person": PERSON, "persona": "operations"})
        self.assertEqual((status, body["stage"]), (200, 8))
        status, body, _ = self.call("POST", f"/api/projects/{self.p.pid}/retire",
                                    {"reason": "", "person": PERSON, "persona": "it"})
        self.assertGreaterEqual(status, 400)
        status, body, _ = self.call("POST", f"/api/projects/{self.p.pid}/retire",
                                    {"reason": "replaced", "person": PERSON, "persona": "it"})
        self.assertEqual((status, body["retired"]), (200, True))


class CauseTest(MaintainChatCase):
    def test_FR_CAU2_AC_4_a_cause_of_one_incident_is_recorded_only_as_a_hypothesis(self):
        iid = incidents.open_incident(self.factory, kind="server_error", where="/api/loans", message="boom",
                                      project=self.p.pid)["id"]
        with self.assertRaises(incidents.IncidentRefused):
            incidents.state_cause(self.factory, iid, cause="a missing index", person=PERSON, persona="developer",
                                  status="established")
        answer = self.ask(f"the cause of {iid} is a missing index on the loans table", persona="developer")
        made = acts(answer)
        self.assertEqual([m["args"]["op"] for m in made], ["state_incident_cause"])
        self.assertIn("hypothesis", answer["answer"])
        body = self.confirm(made[0], persona="developer")
        self.assertEqual(body["cause_hypothesis"]["status"], "hypothesis")
        self.assertEqual(incidents.get(self.factory, iid)["cause_hypothesis"]["text"],
                         "a missing index on the loans table")
        status, _, _ = self.call("POST", f"/api/incidents/{iid}/cause", {"cause": " ", "person": PERSON,
                                                                          "persona": "developer"})
        self.assertGreaterEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
