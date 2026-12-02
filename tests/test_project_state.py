"""One answer to "is this project healthy, or at risk?" (FR-PST1), read the same way by every surface.

What a sweep of a real home found (round 2): the header's Track pill, Insights, the project's health and Ask Rihma
gave four answers for one project; Ask said "Health: on track" while no enabled check could measure; "is it
healthy?" called a project calm while an escalation held it; "which checks fail?" listed the suggested checks and
never the failing one; Insights counted a secret scan's unweighed hits as a failing check; the Review counted
incidents closed as no failure as "failed". Each is kept fixed here, on generic fixtures.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from console_fakes import PERSON  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import ask_health_line, health_chat, heal_wiring, project_state, start_here, status, swarm_chat  # noqa: E402
from kernel import incidents as inc  # noqa: E402
from kernel import insights_lens  # noqa: E402
from kernel import track  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.checks import result  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.insights import base as ibase  # noqa: E402
from kernel.insights import health as ihealth  # noqa: E402
from kernel.review_ledger import Pass  # noqa: E402

NOT_READ = "not measured: gh could not say the repository's default branch"


class Case(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.factory.new_project("Shop", mode="mixed", maturity="demo")
        self.p.update_meta(attached={"repo": str(self.tmp / "shop")})          # it has code: every check applies
        for key in ("ci", "secrets"):
            cstore.enable(self.p, key, person=PERSON, persona="developer")

    def ran(self, key, verdict, summary, project=None, **more):
        p = project or self.p
        return cstore.record(p, key, cstore.enabled(p)[key], result(verdict, summary, [], **more), person=PERSON,
                             persona="developer", via="person")

    def tile(self, key, pid=None):
        out = ihealth.read(ibase.Scope(self.factory, pid=pid, window="7d"))
        return next(t for t in out["tiles"] if t["key"] == key)

    def surfaces(self, p=None):
        """What each surface says: the header pill, the Track view, the health, Insights, Ask's line and Ask."""
        p = p or self.p
        said = health_chat.answer(self.factory, "is it healthy?", p, "business_owner")["answer"]
        return {"header": track.summary(p)["state"] in project_state.RISKY,
                "track": track.track(p)["state"] in project_state.RISKY,
                "health": status.health(p)["status"] in project_state.RISKY,
                "insights": self.tile("at_risk", p.pid)["value"] == 1,
                "line": ask_health_line.said(p).startswith(("Health: at risk", "Health: off track")),
                "ask": "is not healthy" in said}


class OneStateTest(Case):
    def test_FR_PST1_AC_1_a_real_failure_and_an_open_incident_are_at_risk_on_every_surface_with_the_reason_named(self):
        self.assertEqual(set(self.surfaces().values()), {False})
        self.ran("ci", "failed", "ci on main: failure (gh run list)", cause="ci_failing")
        self.assertEqual(set(self.surfaces().values()), {True})
        self.assertIn("1 check failing: CI/CD status", [r["why"] for r in track.track(self.p)["reasons"]])
        other = self.factory.new_project("Ledger", mode="mixed", maturity="demo")
        doc = inc.open_incident(self.factory, kind="eval_failed", where="eval:chaos", message="an audit failed",
                                project=other.pid, by="the ledger sweep")
        self.assertEqual(set(self.surfaces(other).values()), {True})
        self.assertIn(doc["id"], " ".join(status.health(other)["reasons"]))
        self.assertEqual(self.tile("at_risk")["value"], 2)                      # factory-wide: both, named
        risk = {q["id"]: q for q in insights_lens.lens(self.factory, "business_owner")["questions"]}["risk"]
        self.assertEqual(risk["figure"]["value"], 2)                            # the lens asks the same rule
        self.assertTrue(risk["answer"].startswith("2 of 2 projects are at risk"), risk["answer"])

    def test_FR_PST1_AC_1_a_policy_refusal_a_value_to_look_at_and_a_setup_gap_are_notices_never_at_risk(self):
        inc.open_incident(self.factory, kind="confidential_refused", where="confidential:console",
                          message="a hosted model was refused", project=self.p.pid, by="the cockpit")
        self.ran("ci", "not measured", NOT_READ, cause="ci_repo_unknown")
        self.ran("secrets", "failed", "2 need a look", cause="secrets_look")
        self.assertEqual(set(self.surfaces().values()), {False})
        risk = {q["id"]: q for q in insights_lens.lens(self.factory, "business_owner")["questions"]}["risk"]
        self.assertEqual(risk["figure"]["value"], 0)
        notices = " ".join(n["why"] for n in track.track(self.p)["notices"])
        self.assertIn("a policy working as intended", notices)
        self.assertIn("to look at (not a failure): Secret scan", notices)
        said = health_chat.answer(self.factory, "is it healthy?", self.p, "business_owner")["answer"]
        self.assertIn("To look at (not a failure): Secret scan", said)
        self.assertIn("a policy working as intended", said)


class NotMeasuredTest(Case):
    def test_FR_PST1_AC_2_ask_says_not_measured_when_no_enabled_check_could_measure_with_its_fix(self):
        self.ran("ci", "not measured", NOT_READ, cause="ci_repo_unknown")
        self.ran("secrets", "not measured", "not measured: the project has no code yet", cause="no_code")
        line = ask_health_line.said(self.p)
        self.assertTrue(line.startswith("Health: not measured: no enabled check could measure anything yet ("), line)
        self.assertIn("Fix: ", line)
        out = ask(self.factory, "how is it going?", persona="business_owner", project_id=self.p.pid)
        self.assertNotIn("Health: on track", out["answer"])
        self.assertIn("Health: not measured", out["answer"])
        self.ran("ci", "passed", "ci on main: success", cause=None)
        self.assertEqual(ask_health_line.said(self.p), "Health: on track.")


class EscalationTest(Case):
    def test_FR_PST1_AC_3_is_it_healthy_names_the_escalation_and_what_next_leads_with_the_card_that_blocks(self):
        esc = Canon(self.p).card("escalation", "T-002 did not pass its gate after 3 round(s)", refs={"task": "T-002"},
                                 blocking=True)
        for q in ("is it healthy?", "what fails?"):
            out = health_chat.answer(self.factory, q, self.p, "developer")
            self.assertIn(esc["id"], out["answer"], q)
            self.assertNotIn("Nothing on Shop is known to fail", out["answer"], q)
            self.assertEqual(out["navigate"]["route"], f"#/p/{self.p.pid}/inbox/{esc['id']}", q)
        self.p.update_meta(source_kind="adopted")                       # its own setup steps never push it out
        steps, _ = start_here.steps(self.p)
        self.assertEqual(steps[0].get("card"), esc["id"])

    def test_FR_PST1_AC_3_a_card_that_waited_too_long_opens_that_card_from_is_it_healthy(self):
        q = Canon(self.p).card("question", "Which region do we ship first?", blocking=True)
        self.factory.clock.advance(hours=80)                    # past the plan's 72 h: at risk by its age alone
        why = [r["why"] for r in track.track(self.p)["reasons"]]
        self.assertTrue(any(w.startswith(f"{q['id']} (question) has waited") for w in why), why)
        out = health_chat.answer(self.factory, "is it healthy?", self.p, "developer")
        self.assertEqual(out["navigate"]["route"], f"#/p/{self.p.pid}/inbox/{q['id']}")
        self.assertIn(f"Next step: decide {q['id']} on Decide.", out["answer"])

    def test_FR_PST1_AC_3_who_is_working_counts_rihmas_cells_and_agents_in_the_channel(self):
        self.p.log("cell_ran", {"task": "T-001", "round": 0, "role": "builder"})
        ch.post(self.p, author=ch.agent("helper", "Dana Example", "developer"), kind="progress", text="Two tests left.")
        said = swarm_chat.answer(self.factory, "who is working on this?", self.p, "developer")["answer"]
        self.assertIn("Other agents worked on it in this window:", said)
        self.assertIn("helper in the agent channel (1 post)", said)


class WhichChecksFailTest(Case):
    def test_FR_PST1_AC_4_which_checks_fail_names_the_failing_check_with_its_fix_before_the_suggestions(self):
        self.ran("ci", "failed", "ci on main: failure (gh run list)", cause="ci_failing")
        self.ran("secrets", "failed", "2 need a look", cause="secrets_look")
        out = health_chat.answer(self.factory, "which checks fail?", self.p, "it")
        said = out["answer"]
        self.assertTrue(said.startswith("Failing on Shop: CI/CD status failed"), said)
        self.assertLess(said.index("CI/CD status failed"), said.index("To look at (not failures): Secret scan"))
        self.assertIn("Next step: CI/CD status: Open the failing run on GitHub", said)
        self.assertEqual(out["navigate"]["route"], f"#/p/{self.p.pid}/checks?explain=ci")
        self.ran("ci", "passed", "ci on main: success", cause=None)
        said = health_chat.answer(self.factory, "which checks fail?", self.p, "it")["answer"]
        self.assertTrue(said.startswith("No check on Shop fails now."), said)


class InsightsChecksTest(Case):
    def test_FR_PST1_AC_5_the_checks_failing_tile_counts_healths_standing_and_says_their_last_run(self):
        self.ran("secrets", "failed", "11 secret finding(s) in the workspace", cause="secrets_unjudged")
        t = self.tile("checks", self.p.pid)
        self.assertEqual((t["value"], t["status"]), (0, "warning"))
        self.assertEqual(t["line"], "1 check could not measure on its last run (setup gaps, not failures).")
        other = self.factory.new_project("Ledger", mode="mixed", maturity="demo")
        cstore.enable(other, "ci", person=PERSON, persona="developer")
        self.ran("ci", "failed", "ci on main: failure (gh run list)", cause="ci_failing")
        self.ran("ci", "failed", "ci on main: failure (gh run list)", project=other, cause="ci_failing")
        t = self.tile("checks")
        self.assertEqual((t["value"], t["status"]), (2, "critical"))
        self.assertEqual(t["line"], "2 checks failed their last run.")


class ReviewTest(Case):
    def test_FR_PST1_AC_6_the_review_leaves_out_what_closed_as_no_failure_and_runs_whose_cause_is_no_failure(self):
        start = self.factory.clock.stamp()
        # under the old rule: a setup gap opened an incident, and a secret scan's unweighed hits read as failed
        self.p.write("checks/results.json", {"ci": [{"verdict": "not measured", "summary": NOT_READ, "evidence": [],
                                                     "check": "ci", "kind": "ci", "at": start}]})
        old = inc.open_incident(self.factory, kind="check_failed", where="check:ci", message=NOT_READ,
                                project=self.p.pid, by="the ledger sweep")
        self.p.log("check_ran", {"check": "secrets", "kind": "secrets", "verdict": "failed",
                                 "summary": "9 secret finding(s) in the workspace"})
        heal_wiring.sweep(self.factory)
        self.assertEqual(inc.get(self.factory, old["id"])["state"], "fixed")
        self.factory.clock.advance(minutes=1)
        items = Pass(self.p, start, self.factory.clock.stamp(), person="", autopilots={}, diffs=False).run()
        self.assertEqual([i["title"] for i in items if i["group"] == "wrong"], [])
        self.ran("ci", "failed", "ci on main: failure (gh run list)", cause="ci_failing")   # a real one still counts
        heal_wiring.sweep(self.factory)
        self.factory.clock.advance(minutes=1)
        items = Pass(self.p, start, self.factory.clock.stamp(), person="", autopilots={}, diffs=False).run()
        self.assertEqual(sorted(i["kind"] for i in items if i["group"] == "wrong"), ["check_ran", "incident_opened"])


    def test_FR_PST1_AC_6_a_policy_that_worked_as_intended_is_never_went_wrong_in_the_review(self):
        start = self.factory.clock.stamp()
        inc.open_incident(self.factory, kind="confidential_refused", where="confidential:console",
                          message="a hosted model was refused", project=self.p.pid, by="the cockpit")
        self.factory.clock.advance(minutes=1)
        items = Pass(self.p, start, self.factory.clock.stamp(), person="", autopilots={}, diffs=False).run()
        self.assertEqual([i["title"] for i in items if i["group"] == "wrong"], [])
        inc.open_incident(self.factory, kind="eval_failed", where="eval:chaos", message="an audit failed",
                          project=self.p.pid, by="the ledger sweep")        # a real one still counts
        self.factory.clock.advance(minutes=1)
        items = Pass(self.p, start, self.factory.clock.stamp(), person="", autopilots={}, diffs=False).run()
        self.assertEqual([i["kind"] for i in items if i["group"] == "wrong"], ["incident_opened"])

if __name__ == "__main__":
    unittest.main()
