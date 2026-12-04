"""The fix queue per persona (FR-FIX1-AC-9, M-198): every suggested fix ranked by impact (priority x reach x how busy
its project is), grouped set-up vs fix, with whose it is to confirm; the persona's own first; Ask Rihma proposes the
first own fix signed once, and says whose the others are; the route reads it. Reading writes nothing."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import fix_queue, fix_queue_chat  # noqa: E402


class FixQueueTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        fx.clear()
        self.addCleanup(fx.clear)
        self.game = fx.game(self)

    def test_FR_FIX1_AC_9_rows_ranked_by_impact_with_group_and_who_confirms(self):
        rows = fix_queue.rows(self.factory)
        self.assertTrue(rows)
        self.assertEqual([r["impact"] for r in rows], sorted((r["impact"] for r in rows), reverse=True))
        self.assertEqual(rows[0]["impact"], 100)
        for r in rows:
            self.assertIn(r["group"], fix_queue.GROUPS)
            self.assertIsInstance(r["may_confirm"], list)
            self.assertTrue(0 <= r["impact"] <= 100)

    def test_FR_FIX1_AC_9_the_persona_own_first_and_others_said(self):
        before = len(self.game.ledger().of_kind())
        for persona in ("it", "developer", "business_owner"):
            q = fix_queue.queue(self.factory, None, persona)
            yours = [r["yours"] for r in q["rows"]]
            self.assertEqual(yours, sorted(yours, reverse=True), persona)
            self.assertEqual(q["mine"] + q["others"], q["total"])
            self.assertEqual([r["rank"] for r in q["rows"]], list(range(1, q["total"] + 1)))
            self.assertTrue(q["line"].endswith("."))
        self.assertEqual(len(self.game.ledger().of_kind()), before, "reading writes nothing")
        unfiltered = fix_queue.queue(self.factory, None, None)
        self.assertEqual(unfiltered["mine"], unfiltered["total"], unfiltered)
        self.assertEqual(unfiltered["others"], 0, unfiltered)
        self.assertTrue(all(r["yours"] for r in unfiltered["rows"]))

    def test_FR_FIX1_AC_9_ask_rihma_proposes_the_first_own_fix(self):
        q = fix_queue.queue(self.factory, None, "it")
        got = fix_queue_chat.answer(self.factory, "what should I fix first as IT?", None, "it")
        self.assertEqual(got["matches"], ["fix_queue"])
        self.assertEqual(got["navigate"]["control"], "fix_queue")
        if q["mine"]:
            acts = [p for p in got["propose"] if p.get("action") == "act"]
            self.assertEqual(len(acts), 1, got)
            self.assertEqual(acts[0]["args"]["op"], "apply_fixes")
        other = fix_queue_chat.answer(self.factory, "what should I fix first as the developer?", None, "it")
        self.assertFalse([p for p in other["propose"] if p.get("action") == "act"], "another persona's: no write")
        self.assertTrue(fix_queue_chat.asks("show my fixes"))
        self.assertFalse(fix_queue_chat.asks("what is broken"))


if __name__ == "__main__":
    unittest.main()
