"""Resolve incidents by cause (FR-HEAL1-AC-14): the open incidents grouped by the cause of the run that opened them
(else by their class), each group with its projects, age and what still fails on its last run, resolved together
with one signature; an incident whose check still fails stays open with why unless closed anyway with a note; the
routes and Ask Rihma's answer and proposal. Generic fixtures: two projects whose automatic checks failed, a reported
problem and a failed job; no network, no model.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant, assistant_ops, incident_causes, incident_causes_chat, project_archive  # noqa: E402
from kernel import incidents as inc  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

AINO = "Aino Example"
CI = "cause.ci_failing"


def ci_run(project, verdict, at="2026-11-22T11:00:00Z"):
    """The CI check's last run, as kernel/checks/store.py keeps it."""
    project.write("checks/results.json", {"ci": [{"at": at, "verdict": verdict, "kind": "ci", "check": "ci",
                                                  "summary": "the latest run on main " + verdict}]})


def ci_incident(factory, project):
    return inc.open_incident(factory, kind="check_failed", where="check:ci", message="failed: the latest run failed",
                             project=project.pid, by="the ledger sweep", cause="ci_failing")


class World:
    def make(self):
        self.shop = self.factory.new_project("Shop")
        self.loans = self.factory.new_project("Loans")
        self.a = ci_incident(self.factory, self.shop)
        self.b = ci_incident(self.factory, self.loans)
        self.r = inc.open_incident(self.factory, kind="report", where="overview", words="the page froze",
                                   project=self.shop.pid, person=AINO, persona="developer", by="a person")
        self.j = inc.open_incident(self.factory, kind="job_failed", where="job:run", message="exit 1",
                                   project=self.loans.pid, by="the job runner")
        for p in (self.shop, self.loans):
            ci_run(p, "passed")


class GroupsTest(World, FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.make()

    def test_FR_HEAL1_AC_14_open_incidents_group_by_cause_then_by_class(self):
        rows = incident_causes.groups(self.factory)
        ci = rows[0]
        self.assertEqual((ci["id"], ci["by"], ci["count"]), (CI, "cause", 2))
        self.assertEqual(ci["title"], "The automatic checks on GitHub are failing")
        self.assertEqual(ci["realness"], "real")
        self.assertEqual({p["project"] for p in ci["projects"]}, {self.shop.pid, self.loans.pid})
        self.assertTrue(ci["resolvable"])
        self.assertEqual(ci["still_failing"], [])
        self.assertTrue(ci["fix"])
        self.assertIn("opened", ci["age_said"])
        classes = {g["id"]: g for g in rows if g["by"] == "class"}
        self.assertIn(f"class.{inc.get(self.factory, self.j['id'])['class']}", classes)
        self.assertEqual(sum(g["count"] for g in rows), 4)
        self.assertEqual([g["id"] for g in incident_causes.groups(self.factory, pid=self.shop.pid)][0], CI)
        self.assertEqual(incident_causes.groups(self.factory, pid=self.shop.pid)[0]["count"], 1)
        self.assertIn("4 open incidents", incident_causes.line(rows))

    def test_FR_HEAL1_AC_14_a_still_failing_incident_is_refused_and_anyway_with_a_note_closes_it(self):
        ci_run(self.loans, "failed")
        g = incident_causes.groups(self.factory)[0]
        self.assertFalse(g["resolvable"])
        self.assertEqual([f["id"] for f in g["still_failing"]], [self.b["id"]])
        out = incident_causes.resolve(self.factory, CI, person=AINO, persona="developer", note="fixed upstream")
        self.assertEqual(out["resolved"], [self.a["id"]])
        self.assertEqual([x["id"] for x in out["left"]], [self.b["id"]])
        self.assertIn("still fails", out["left"][0]["why"])
        self.assertEqual(inc.get(self.factory, self.b["id"])["state"], "open")
        with self.assertRaises(incident_causes.CauseRefused):          # only the failing one is left: refused
            incident_causes.resolve(self.factory, CI, person=AINO, persona="developer")
        with self.assertRaises(incident_causes.CauseRefused):          # anyway needs a note saying why
            incident_causes.resolve(self.factory, CI, person=AINO, persona="developer", anyway=True)
        out = incident_causes.resolve(self.factory, CI, person=AINO, persona="developer", anyway=True,
                                      note="the provider's outage, not ours")
        self.assertEqual(out["resolved"], [self.b["id"]])
        self.assertEqual(inc.get(self.factory, self.b["id"])["state"], "fixed")

    def test_FR_HEAL1_AC_14_one_signature_records_each_resolve_and_one_record_of_the_cause(self):
        out = incident_causes.resolve(self.factory, CI, person=AINO, persona="developer", note="pinned the runner")
        self.assertEqual(sorted(out["resolved"]), sorted([self.a["id"], self.b["id"]]))
        for p, doc in ((self.shop, self.a), (self.loans, self.b)):
            got = [r["event"]["payload"] for r in p.ledger().of_kind("incident_resolved")]
            self.assertEqual([(x["id"], x["person"]) for x in got], [(doc["id"], AINO)])
            self.assertEqual(inc.get(self.factory, doc["id"])["resolution"]["how"]["kind"], "explain")
        rec = factory_project(self.factory).ledger().of_kind(incident_causes.LEDGER_EVENT)
        self.assertEqual(len(rec), 1)
        payload = rec[0]["event"]["payload"]
        self.assertEqual((payload["group"], payload["person"], payload["persona"]), (CI, AINO, "developer"))
        self.assertEqual(sorted(payload["ids"]), sorted(out["resolved"]))
        self.assertNotIn(CI, [g["id"] for g in incident_causes.groups(self.factory)])
        from kernel import immune                                     # one remedy, counted twice
        learned = [r for r in immune.remedies(self.factory) if r["fingerprint"] == self.a["fingerprint"]]
        self.assertEqual(len(learned), 1)

    def test_FR_HEAL1_AC_14_a_non_person_is_refused_and_nothing_changes(self):
        for who, persona in (("assistant", "developer"), (AINO, "wizard")):
            with self.assertRaises(incident_causes.CauseRefused):
                incident_causes.resolve(self.factory, CI, person=who, persona=persona, note="x")
        self.assertEqual(inc.get(self.factory, self.a["id"])["state"], "open")
        with self.assertRaises(LookupError):
            incident_causes.resolve(self.factory, "cause.tests_failing", person=AINO, persona="developer")

    def test_FR_HEAL1_AC_14_an_archived_projects_incidents_are_left_out(self):
        project_archive.archive(self.factory, self.loans.pid, person=AINO, persona="business_owner", reason="done")
        rows = incident_causes.groups(self.factory)
        self.assertEqual(sum(g["count"] for g in rows), 2)
        self.assertEqual(rows[0]["projects"], [{"project": self.shop.pid, "title": "Shop", "ids": [self.a["id"]]}])
        self.assertEqual(incident_causes.groups(self.factory, pid=self.loans.pid), [])

    def test_FR_HEAL1_AC_14_a_resolve_from_one_projects_scope_leaves_the_other_projects_open(self):
        ci_run(self.shop, "failed")
        ci_run(self.loans, "failed")
        out = incident_causes.resolve(self.factory, CI, person=AINO, persona="developer", anyway=True,
                                      note="the provider's outage", project=self.shop.pid)
        self.assertEqual(out["resolved"], [self.a["id"]])                # anyway, and still only Shop's
        self.assertEqual(inc.get(self.factory, self.b["id"])["state"], "open")
        rec = factory_project(self.factory).ledger().of_kind(incident_causes.LEDGER_EVENT)
        self.assertEqual(rec[-1]["event"]["payload"]["project"], self.shop.pid)
        with self.assertRaises(LookupError):                             # Shop has no open CI incident left
            incident_causes.resolve(self.factory, CI, person=AINO, persona="developer", project=self.shop.pid)
        ci_run(self.loans, "passed")
        out = incident_causes.resolve(self.factory, CI, person=AINO, persona="developer", project=self.loans.pid)
        self.assertEqual(out["resolved"], [self.b["id"]])


class AskTest(World, FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.make()

    def test_FR_HEAL1_AC_14_ask_rihma_groups_them_and_proposes_the_resolve_only_when_it_can(self):
        out = incident_causes_chat.answer(self.factory, "Which incidents share a cause?", None, "developer")
        self.assertEqual(out["by"], "rule")
        self.assertIn("The automatic checks on GitHub are failing", out["answer"])
        self.assertIn("2 incidents", out["answer"])
        self.assertIn("Next:", out["answer"])
        self.assertEqual(out["navigate"]["control"], "resolve_cause_incidents")
        act = incident_causes_chat.answer(self.factory, "Resolve the CI incidents", None, "developer")
        p = act["propose"][0]
        self.assertEqual((p["action"], p["args"]["op"], p["args"]["group"]), ("act", "resolve_cause_incidents", CI))
        self.assertEqual(p["args"]["call"]["path"], f"/api/incidents/causes/{CI}/resolve")
        self.assertEqual(p["args"]["call"]["method"], "POST")
        ci_run(self.loans, "failed")
        held = incident_causes_chat.answer(self.factory, "close the incidents of the automatic checks now that it "
                                           "passes", None, "developer")
        self.assertIn(self.b["id"], held["answer"])
        self.assertIn("still fails", held["answer"])
        ops = [x["args"]["op"] for x in held["propose"] if x["action"] == "act"]
        self.assertEqual(ops, ["run_check"])                         # run its check first, never the resolve
        self.assertIsNone(incident_causes_chat.answer(self.factory, "resolve incident I-0001 please", None, "it"))
        self.assertIsNone(incident_causes_chat.answer(self.factory, "what is the weather", None, "it"))
        self.assertIn("resolve_cause_incidents", assistant_ops.OPS)

    def test_FR_HEAL1_AC_14_ask_rihma_reaches_it_through_the_whole_chain(self):
        out = assistant.ask(self.factory, "Which incidents share a cause?", persona="developer")
        self.assertEqual(out.get("matches"), ["incident_causes"], out.get("answer"))
        out = assistant.ask(self.factory, "Resolve the CI incidents", persona="developer")
        self.assertEqual(out["propose"][0]["args"]["op"], "resolve_cause_incidents", out.get("answer"))

    def test_FR_HEAL1_AC_14_inside_a_project_the_proposal_resolves_only_that_projects_incidents(self):
        act = incident_causes_chat.answer(self.factory, "Resolve the CI incidents", self.shop, "developer")
        p = act["propose"][0]
        self.assertEqual((p["args"]["op"], p["args"]["project"], p["project"]),
                         ("resolve_cause_incidents", self.shop.pid, self.shop.pid))
        self.assertEqual(p["args"]["call"]["body"]["project"], self.shop.pid)
        self.assertIn("Resolve 1 incident of", p["args"]["summary"])
        named = incident_causes_chat.answer(self.factory, "resolve the CI incidents of Loans", None, "developer")
        self.assertEqual(named["propose"][0]["args"]["call"]["body"]["project"], self.loans.pid)
        across = incident_causes_chat.answer(self.factory, "Resolve the CI incidents", None, "developer")
        self.assertNotIn("project", across["propose"][0]["args"]["call"]["body"])   # every project's, said so
        self.assertIn("Resolve 2 incidents of", across["propose"][0]["args"]["summary"])

    def test_FR_HEAL1_AC_14_close_the_incidents_with_no_cause_named_still_proposes_a_step(self):
        ci_run(self.shop, "failed")
        for q in ("close the open incidents", "resolve my incidents", "clear the incidents"):
            out = incident_causes_chat.answer(self.factory, q, self.shop, "developer")
            ops = [x["args"]["op"] for x in out["propose"] if x["action"] == "act"]
            self.assertTrue(set(ops) & {"run_check", "resolve_cause_incidents"}, (q, out["answer"]))
            self.assertNotIn("Which cause?", out["answer"])
        out = incident_causes_chat.answer(self.factory, "close all the incidents of Loans", None, "developer")
        acts = [x for x in out["propose"] if x["action"] == "act"]
        self.assertTrue(acts, out["answer"])
        self.assertEqual(acts[0]["project"], self.loans.pid)
        self.assertNotIn("Which cause?", out["answer"])
        whole = assistant.ask(self.factory, "close the open incidents", persona="developer", project_id=self.shop.pid)
        ops = [x["args"]["op"] for x in whole.get("propose") or [] if x["action"] == "act"]
        self.assertTrue(set(ops) & {"run_check", "resolve_cause_incidents"}, whole.get("answer"))


class RoutesTest(CockpitTestCase):
    def test_FR_HEAL1_AC_14_the_routes_group_resolve_and_refuse_with_the_words(self):
        shop = self.factory.new_project("Shop")
        loans = self.factory.new_project("Loans")
        a, b = ci_incident(self.factory, shop), ci_incident(self.factory, loans)
        ci_run(shop, "passed")
        ci_run(loans, "failed")
        status, out, _ = self.call("GET", "/api/incidents/causes")
        self.assertEqual(status, 200, out)
        self.assertEqual((out["groups"][0]["id"], out["groups"][0]["count"]), (CI, 2))
        self.assertTrue(out["line"])
        status, mine, _ = self.call("GET", f"/api/incidents/causes?project={shop.pid}")
        self.assertEqual((status, mine["groups"][0]["count"]), (200, 1))
        body = {"note": "fixed", "person": "assistant", "persona": "developer"}
        self.assertEqual(self.call("POST", f"/api/incidents/causes/{CI}/resolve", body)[0], 403)
        status, out, _ = self.call("POST", f"/api/incidents/causes/{CI}/resolve", body | {"person": AINO})
        self.assertEqual(status, 200, out)
        self.assertEqual((out["resolved"], [x["id"] for x in out["left"]]), ([a["id"]], [b["id"]]))
        status, out, _ = self.call("POST", f"/api/incidents/causes/{CI}/resolve", body | {"person": AINO})
        self.assertEqual(status, 409, out)
        self.assertIn("still fails", out["error"])
        status, out, _ = self.call("POST", f"/api/incidents/causes/{CI}/resolve",
                                   {"anyway": True, "note": "an outage", "person": AINO, "persona": "developer"})
        self.assertEqual((status, out["resolved"]), (200, [b["id"]]))
        self.assertEqual(self.call("POST", "/api/incidents/causes/cause.tests_failing/resolve",
                                   body | {"person": AINO})[0], 404)

    def test_FR_HEAL1_AC_14_a_resolve_from_a_projects_scope_and_its_ask_proposal_close_only_its_incidents(self):
        shop = self.factory.new_project("Shop")
        loans = self.factory.new_project("Loans")
        a, b = ci_incident(self.factory, shop), ci_incident(self.factory, loans)
        ci_run(shop, "failed")
        ci_run(loans, "failed")
        signer = {"person": AINO, "persona": "developer"}
        status, out, _ = self.call("POST", f"/api/incidents/causes/{CI}/resolve",
                                   {"anyway": True, "note": "an outage", "project": shop.pid} | signer)
        self.assertEqual((status, out["resolved"]), (200, [a["id"]]), out)
        self.assertEqual(inc.get(self.factory, b["id"])["state"], "open")
        self.assertEqual(self.call("POST", f"/api/incidents/causes/{CI}/resolve",
                                   {"note": "x", "project": "nope"} | signer)[0], 404)
        ci_incident(self.factory, shop)
        ci_run(shop, "passed")
        ci_run(loans, "passed")                                # unscoped, Loans' would close too
        ask = incident_causes_chat.answer(self.factory, "Resolve the CI incidents", shop, "developer")
        call = ask["propose"][0]["args"]["call"]
        status, out, _ = self.call(call["method"], call["path"], call["body"] | signer)
        self.assertEqual(status, 200, out)
        self.assertNotIn(b["id"], out["resolved"])
        self.assertEqual(inc.get(self.factory, b["id"])["state"], "open")


if __name__ == "__main__":
    unittest.main()
