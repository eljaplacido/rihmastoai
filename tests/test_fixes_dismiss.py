"""Dismiss a suggestion everywhere (FR-FIX1-AC-8): one signed act dismisses it on every project it fits (or those
named), each project through the suggestion's own dismiss operation and its own record; a suggestion with no
dismissal is refused whole; Ask Rihma's "stop suggesting X" proposes it with the projects named."""

from __future__ import annotations

import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from automations_fixes_fakes import dismissable  # noqa: E402
from console_fakes import attached, git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from fixes_fakes import provide, tags_fix  # noqa: E402
from test_access import DEV, EnforcedCockpitCase, access_doc  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402
from test_fixes import Ran, kinds  # noqa: E402

from kernel import assistant_ops, batch_jobs, fixes_chat, fixes_dismiss, fixes_hub  # noqa: E402
from kernel import progress as kprogress  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

PYTEST = {"pyproject.toml": "[project]\nname = 'loans'\n[tool.pytest.ini_options]\n",
          "tests/test_a.py": "def test_a():\n    assert True\n"}


class DismissTest(FactoryTestCase):
    def test_FR_FIX1_AC_8_one_signed_act_dismisses_a_suggestion_on_every_project_it_fits(self):
        a, b, c = (self.new(title=t).pid for t in ("Loans", "Rooms", "Desks"))
        provide(self, lambda factory, project: [dismissable([a, b, c])])
        run = Ran()
        out = fixes_dismiss.dismiss(self.factory, ["test-dismiss.tags"], person="Aino", persona="developer", run=run,
                                    skip=[{"fix": "test-dismiss.tags", "project": c}])
        self.assertEqual([(op, pid) for op, pid, *_ in run.calls], [("set_tags", a), ("set_tags", b)])
        self.assertIn("dismissed", out["said"])
        for pid in (a, b):
            self.assertIn("fix_dismissed", kinds(self.factory.project(pid)))
        self.assertNotIn("fix_dismissed", kinds(self.factory.project(c)))
        batch = factory_project(self.factory).ledger().of_kind("fixes_dismissed")[-1]["event"]["payload"]
        self.assertEqual((batch["person"], batch["batch"][:3]), ("Aino", "FXD"))

    def test_FR_FIX1_AC_8_a_suggestion_with_no_dismissal_is_refused_whole(self):
        a = self.new(title="Loans").pid
        provide(self, [tags_fix([a])])
        run = Ran()
        with self.assertRaises(ValueError) as said:
            fixes_dismiss.dismiss(self.factory, ["test-area.tags"], person="Aino", persona="developer", run=run)
        self.assertIn(fixes_dismiss.CANNOT, str(said.exception))
        self.assertEqual(run.calls, [])

    def test_FR_FIX1_AC_8_stop_suggesting_proposes_the_dismissal_with_the_projects_named(self):
        from kernel.assistant import ask

        a, b = self.new(title="Loans"), self.new(title="Rooms")
        provide(self, lambda factory, project: [dismissable([a.pid, b.pid])])
        out = ask(self.factory, "Stop suggesting tag the project again", persona="developer")
        self.assertEqual(out["by"], "rule")
        self.assertIn("I stop suggesting Tag the project again on 2 projects: Loans, Rooms", out["answer"])
        self.assertEqual(out["navigate"]["control"], "fixes_dismiss")
        args = dict(out["propose"][0]["args"])
        self.assertEqual((args["op"], args["fixes"], args["projects"]),
                         ("dismiss_fixes", ["test-dismiss.tags"], [a.pid, b.pid]))
        self.assertEqual(args["call"]["path"], "/api/fixes/dismiss")
        self.assertIsNone(assistant_ops.check(self.factory, None, "developer", args))


class DismissRouteTest(CockpitTestCase):
    def test_FR_FIX1_AC_8_the_cockpit_dismisses_an_automation_suggestion_on_each_project_and_it_is_gone(self):
        p = attached(self.factory, git_repo(self.tmp / "suite" / "loans", PYTEST), "Loans")
        listed = [f["id"] for f in fixes_hub.suggest(self.factory, p)]
        self.assertIn("automations.nightly_gate", listed)
        fix = next(f for f in fixes_hub.suggest(self.factory, p) if f["id"] == "automations.nightly_gate")
        self.assertEqual(fix["dismiss"], "dismiss_suggestion")
        status, out, _ = self.call("POST", "/api/fixes/dismiss", {"fixes": ["automations.nightly_gate"],
                                                                   "person": "factory", "persona": "developer"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", "/api/fixes/dismiss", {"fixes": ["automations.nightly_gate"],
                                                                   "person": "Aino", "persona": "developer"})
        self.assertEqual(status, 200, out)
        self.assertEqual([x["project"] for x in out["applied"]], [p.pid])
        rec = self.factory.project(p.pid).ledger().of_kind("fix_dismissed")[-1]["event"]["payload"]
        self.assertEqual(rec["person"], "Aino")
        self.assertNotIn("automations.nightly_gate", [f["id"] for f in fixes_hub.view(self.factory, p)["fixes"]])
        status, out, _ = self.call("POST", "/api/fixes/dismiss", {"fixes": ["automations.nightly_gate"],
                                                                   "person": "Aino", "persona": "developer"})
        self.assertEqual(status, 400, out)                                 # nothing left to dismiss

    def _ended(self, kind: str) -> dict:
        key = kprogress.key_for(factory_project(self.factory), "fixes")
        for _ in range(200):
            past = [b for b in batch_jobs.past(self.factory) if b["batch"].startswith(kind)]
            rep = kprogress.live(key)
            if past and (rep is None or rep.state != "running"):
                return past[0]
            time.sleep(0.05)
        self.fail("the batch never ended")

    def test_FR_FIX1_AC_8_a_dismissal_in_the_background_is_a_fixes_batch_on_jobs_and_ask_rihma_reads_its_record(self):
        a, b = self.new(title="Loans"), self.new(title="Rooms")
        provide(self, lambda factory, project: [tags_fix([a.pid]), dismissable([b.pid])])
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": ["test-area.tags"], "person": "Aino",
                                                                 "persona": "developer"})
        self.assertEqual((status, out["batch"]), (200, "FXB-0001"), out)            # an earlier, unrelated batch
        status, out, _ = self.call("POST", "/api/fixes/dismiss", {"fixes": ["test-dismiss.tags"], "person": "Aino",
                                                                   "persona": "developer", "background": True})
        self.assertEqual(status, 202, out)
        self.assertIn("Dismissing 1 fix on 1 project", out["said"])
        past = self._ended("FXD")
        self.assertEqual((past["kind"], past["did"], past["applied"]), ("fixes", "dismissed",
                                                                          [f"test-dismiss.tags@{b.pid}"]))
        self.assertEqual(batch_jobs.past(self.factory)[1]["did"], "applied")
        said = fixes_chat.answer(self.factory, None, "is my fix batch done?", "developer")["answer"]
        self.assertIn("FXD-0001", said)
        self.assertIn("1 dismissed", said)
        self.assertNotIn("FXB-0001", said)


class ProposalRouteTest(CockpitTestCase):
    def test_FR_FIX1_AC_8_confirming_ask_rihmas_dismissal_runs_the_cockpits_dismiss_end_to_end(self):
        from kernel.assistant import ask

        a, b = self.new(title="Loans"), self.new(title="Rooms")
        provide(self, lambda factory, project: [dismissable([a.pid, b.pid])])
        call = ask(self.factory, "Stop suggesting tag the project again", persona="developer")["propose"][0]["args"]
        call = call["call"]
        status, out, _ = self.call(call["method"], call["path"], {**call["body"], "person": "Aino",
                                                                  "persona": "developer"})
        self.assertEqual(status, 200, out)
        self.assertEqual(sorted(x["project"] for x in out["applied"]), sorted([a.pid, b.pid]))
        for p in (a, b):
            rec = self.factory.project(p.pid).ledger().of_kind("fix_dismissed")[-1]["event"]["payload"]
            self.assertEqual((rec["person"], rec["fix"]), ("Aino", "test-dismiss.tags"))


class DismissRightsTest(EnforcedCockpitCase):
    def test_FR_FIX1_AC_8_a_project_where_the_persona_has_no_right_is_said_refused_and_the_others_dismissed(self):
        a, b = self.new(title="Loans"), self.new(title="Rooms")
        provide(self, lambda factory, project: [dismissable([a.pid, b.pid])])
        self.enforce(access_doc(project_scope=a.pid))                     # a developer on Loans only
        self.sign_in(DEV)
        status, out = self.pcall("POST", "/api/fixes/dismiss", {"fixes": ["test-dismiss.tags"],
                                                                 "person": "Dev Example", "persona": "developer"},
                                 who=DEV)
        self.assertEqual(status, 200, out)
        self.assertEqual([x["project"] for x in out["applied"]], [a.pid])
        self.assertEqual([x["project"] for x in out["refused"]], [b.pid])
        self.assertIn("not granted", out["refused"][0]["why"])
        self.assertIn("fix_dismissed", kinds(self.factory.project(a.pid)))
        self.assertNotIn("fix_dismissed", kinds(self.factory.project(b.pid)))


class RunningTest(CockpitTestCase):
    def test_FR_FIX1_AC_8_a_dismissal_while_a_batch_runs_is_told_to_try_again_not_to_apply(self):
        a = self.new(title="Loans")
        provide(self, lambda factory, project: [dismissable([a.pid])])
        key = kprogress.key_for(factory_project(self.factory), "fixes")
        rep = kprogress.register(key, kprogress.Reporter("fixes", "Another batch", stamp=self.factory.clock.stamp))
        self.addCleanup(rep.finish, "done", "")
        status, out, _ = self.call("POST", "/api/fixes/dismiss", {"fixes": ["test-dismiss.tags"], "person": "Aino",
                                                                   "persona": "developer"})
        self.assertEqual(status, 409, out)
        self.assertIn("follow it on Jobs", out["error"])
        self.assertIn("dismiss this again when it ends", out["error"])
        self.assertNotIn("apply", out["error"])


class BatchQuestionTest(FactoryTestCase):
    def test_FR_FIX1_AC_7_a_batch_of_decisions_is_not_the_fixes_batch(self):
        from kernel.assistant import ask

        for q in ("is my batch of decisions done?", "is the batch done?"):
            self.assertIsNone(fixes_chat.answer(self.factory, None, q, "developer"), q)
            self.assertNotEqual(ask(self.factory, q, persona="developer").get("matches"), ["fixes_apply"], q)
        for q in ("is my fix batch done?", "how is the fixes batch going?", "is the batch of fixes finished?"):
            self.assertIsNotNone(fixes_chat.answer(self.factory, None, q, "developer"), q)


if __name__ == "__main__":
    unittest.main()
