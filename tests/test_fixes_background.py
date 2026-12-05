"""A batch of fixes runs in the background (FR-FIX1-AC-7): applied from the hub, it is checked at once, answers 202
with the batch's id, and runs behind on Jobs while the person goes on; a second batch waits; Ask Rihma says how it
runs and how it ended."""

from __future__ import annotations

import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from fixes_fakes import provide, tags_fix  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import batch_jobs, fixes_chat  # noqa: E402
from kernel import progress as kprogress  # noqa: E402
from kernel.learn import factory_project  # noqa: E402


class BackgroundApplyTest(CockpitTestCase):
    def _ended(self) -> list[dict]:
        for _ in range(200):
            past = [b for b in batch_jobs.past(self.factory) if b["kind"] == "fixes"]
            if past:
                return past
            time.sleep(0.05)
        self.fail("the batch never ended")

    def test_FR_FIX1_AC_7_a_batch_applied_in_the_background_answers_at_once_and_ends_on_jobs(self):
        a, b = self.new(title="Loans"), self.new(title="Rooms")
        provide(self, [tags_fix([a.pid, b.pid])])
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": ["test-area.tags"], "person": "Aino",
                                                                 "persona": "developer", "background": True})
        self.assertEqual(status, 202, out)
        self.assertEqual((out["kind"], out["items"]), ("fixes", 2))
        self.assertTrue(out["batch"].startswith("B-"), out)
        self.assertIn("Applying 2 fixes on 2 projects", out["said"])
        self.assertIn("runs on Jobs", out["said"])
        self.assertNotIn(str(self.factory.home), str(out))              # never the local folder of its progress
        past = self._ended()
        self.assertEqual(past[0]["person"], "Aino")
        self.assertEqual(sorted(past[0]["applied"]), sorted(f"test-area.tags@{p}" for p in (a.pid, b.pid)))
        for p in (a, b):                                                   # the real operation, each signed
            self.assertEqual(self.factory.project(p.pid).meta.get("tags"), ["fixed-by-rihma"])
            rec = self.factory.project(p.pid).ledger().of_kind("fix_applied")[-1]
            self.assertEqual(rec["event"]["payload"]["person"], "Aino")
        said = fixes_chat.answer(self.factory, None, "is my fix batch done?", "developer")
        self.assertIn("2 applied", said["answer"])
        self.assertEqual(said["navigate"]["route"], "#/jobs")

    def test_FR_FIX1_AC_7_a_refusal_comes_at_once_and_a_second_batch_waits_for_the_first(self):
        a = self.new(title="Loans")
        provide(self, [tags_fix([a.pid])])
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": ["nothing.here"], "person": "Aino",
                                                                 "persona": "developer", "background": True})
        self.assertEqual(status, 400, out)
        key = kprogress.key_for(factory_project(self.factory), "fixes")
        self.assertIsNone(kprogress.live(key))                             # nothing left running on Jobs
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": ["test-area.tags"], "person": "factory",
                                                                 "persona": "developer", "background": True})
        self.assertEqual(status, 403, out)
        rep = kprogress.register(key, kprogress.Reporter("fixes", "Another batch", stamp=self.factory.clock.stamp))
        self.addCleanup(rep.finish, "done", "")
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": ["test-area.tags"], "person": "Aino",
                                                                 "persona": "developer", "background": True})
        self.assertEqual(status, 409, out)
        self.assertIn("follow it on Jobs", out["error"])
        self.assertIsNone(self.factory.project(a.pid).meta.get("tags"))
        running = fixes_chat.answer(self.factory, None, "how is my fix batch going?", "developer")
        self.assertIn("Another batch", running["answer"])
        self.assertEqual(running["navigate"]["control"], "batch_cancel")


class ProposalTest(CockpitTestCase):
    def test_FR_FIX1_AC_7_ask_rihma_proposes_the_batch_to_run_in_the_background(self):
        from kernel.assistant import ask

        a = self.new(title="Loans")
        provide(self, [tags_fix([a.pid], priority="P1")])
        out = ask(self.factory, "What should I fix first?", persona="developer")
        self.assertIs(out["propose"][0]["args"]["call"]["body"]["background"], True)
        self.assertIn("runs on Jobs while you go on", out["answer"])


if __name__ == "__main__":
    unittest.main()
