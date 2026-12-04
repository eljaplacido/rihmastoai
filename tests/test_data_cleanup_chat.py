"""Ask Rihma proposes and applies a clean-up, signed, only to who may (FR-DAT2-AC-2, kernel/data_chat.py): guide,
don't describe. An old job log gets IT a propose_cleanup proposal for Rihmasto's own home; once proposed, "apply the
clean-up" proposes apply_cleanup with its id; a developer gets no write and is told who may; an empty home says
nothing can go, with how long job logs are kept.
"""

import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import data_chat, data_stores  # noqa: E402

IT, DEV = "it", "developer"


def old_log(case) -> None:
    jobs = Path(case.factory.home) / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    log = jobs / "J-0001.log"
    log.write_text("a job's output\n" * 50, encoding="utf-8")
    then = time.time() - 120 * 86400
    os.utime(log, (then, then))
    case.clock.advance(days=0)


class CleanupChatTest(FactoryTestCase):
    def test_FR_DAT2_AC_2_it_gets_a_clean_up_proposal_for_the_home_and_then_its_apply(self):
        old_log(self)
        if not data_stores.candidates(self.factory):       # the fake clock is behind the file's time: move it
            self.clock.advance(days=200)
        a = data_chat.answer(self.factory, "what can be cleaned?", None, IT)
        self.assertEqual(a["navigate"], {"route": "#/data", "control": "data_cleanup"})
        prop = a["propose"][0]
        self.assertEqual((prop["args"]["op"], prop["args"]["call"]["method"], prop["args"]["call"]["path"]),
                         ("propose_cleanup", "POST", "/api/data/cleanup"))
        self.assertEqual((prop["project"], prop["scope"]), (None, "platform"))     # the home's, not a project's
        from kernel import assistant_ops

        p = self.new(title="Shop")
        self.assertEqual(assistant_ops.proposal(self.factory, "propose_cleanup", {}, persona=IT, project=p)["scope"],
                         "platform")
        self.assertIn("Confirm below", a["answer"])
        cu = data_stores.propose_cleanup(self.factory, person="Ida Example", persona=IT)
        a = data_chat.answer(self.factory, "apply the clean-up", None, IT)
        self.assertEqual(a["navigate"]["control"], "data_apply")
        prop = a["propose"][0]["args"]
        self.assertEqual((prop["op"], prop["call"]["path"]), ("apply_cleanup", f"/api/data/cleanup/{cu['id']}/apply"))
        self.assertIn(f"{cu['id']} waits to be applied", a["answer"])

    def test_FR_DAT2_AC_2_a_developer_gets_no_write_and_is_told_who_may(self):
        old_log(self)
        if not data_stores.candidates(self.factory):
            self.clock.advance(days=200)
        a = data_chat.answer(self.factory, "propose a clean-up", None, DEV)
        self.assertEqual([p for p in a["propose"] if p.get("action") == "act"], [])
        self.assertIn("IT or operations persona, not developer", a["answer"])

    def test_FR_DAT2_AC_2_an_empty_home_says_nothing_can_go_and_how_long_logs_are_kept(self):
        a = data_chat.answer(self.factory, "how long are job logs kept?", None, IT)
        self.assertIn("Nothing can go safely today: job logs are kept 30 days", a["answer"])
        self.assertEqual([p for p in a["propose"] if p.get("action") == "act"], [])
        self.assertIn("Job logs", a["answer"])

    def test_FR_DAT2_AC_2_unrelated_cleanup_and_retention_phrases_are_not_stolen(self):
        from kernel import assistant

        for q in ("clean up this code", "what is retention policy for signals?", "what can go wrong?"):
            self.assertIsNone(data_chat.answer(self.factory, q, None, IT), q)
            out = assistant.ask(self.factory, q, persona=IT, person="Ida Example")
            self.assertNotEqual(out.get("matches"), ["data_cleanup"], (q, out))
        for q in ("clean up old job logs", "what is the disk retention?", "propose a clean-up"):
            a = data_chat.answer(self.factory, q, None, IT)
            self.assertIsNotNone(a, q)
            self.assertEqual(a["navigate"]["control"], "data_cleanup", q)


if __name__ == "__main__":
    unittest.main()
