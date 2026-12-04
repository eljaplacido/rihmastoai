"""Connect all in one batch (M-142, FR-SWM2-AC-4): every swarm fix across projects is one plan, what each writes per
project shown first, applied as one signed batch; archived projects are left out, and Ask Rihma proposes the same one
batch with no project open. Two invented projects: Claude Code that cannot hear in one, Cursor not connected in the
other.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import WHO, ConnectCase, ServedCase, cursor_transcript  # noqa: E402

from kernel import fixes, project_archive, swarm_batch, swarm_ops_chat  # noqa: E402
from kernel.learn import factory_project  # noqa: E402


class Batch(ConnectCase):
    def setUp(self) -> None:
        super().setUp()
        self.session(self.main)                                   # Shop: a Claude Code session that cannot hear
        self.kiosk_dir = self.tmp / "work" / "kiosk"
        self.kiosk_dir.mkdir(parents=True)
        self.kiosk = self.adopted("Kiosk", self.kiosk_dir)
        cursor_transcript(self.agent_home, self.kiosk_dir, "c0ffee01", [("1", "Draw the kiosk", "pending")])
        self.fresh(self.kiosk)

    def test_FR_SWM2_AC_4_every_fix_across_projects_is_one_plan_with_its_writes(self):
        plan = swarm_batch.all_fixes(self.factory)
        self.assertIn("swarm.connect-claude", plan["fixes"])
        self.assertIn("swarm.connect-cursor", plan["fixes"])
        self.assertEqual(set(plan["projects"]), {self.p.pid, self.kiosk.pid})
        shop = [r for r in plan["rows"] if r["project"] == self.p.pid and r["fix"] == "swarm.connect-claude"]
        self.assertIn(".claude/settings.local.json", shop[0]["writes"][0])
        self.assertIn("to make in 2 projects", plan["said"])

    def test_FR_SWM2_AC_4_one_apply_writes_both_and_logs_one_batch(self):
        plan = swarm_batch.all_fixes(self.factory)
        ran = []

        def run(op, pid, args, person, persona):
            ran.append((op, pid, args["tool"]))
            return {"said": "connected"}

        out = fixes.apply(self.factory, plan["fixes"], projects=plan["projects"], run=run, **WHO)
        self.assertIn(("ide_connect", self.p.pid, "claude"), ran)
        self.assertIn(("ide_connect", self.kiosk.pid, "cursor"), ran)
        self.assertEqual(len(factory_project(self.factory).ledger().of_kind("fixes_applied")), 1)
        self.assertTrue(out["batch"])

    def test_FR_SWM2_AC_4_an_archived_project_is_left_out(self):
        project_archive.archive(self.factory, self.kiosk.pid, reason="done with it", **WHO)
        plan = swarm_batch.all_fixes(self.factory)
        self.assertEqual(plan["projects"], [self.p.pid])
        self.assertNotIn("swarm.connect-cursor", plan["fixes"])

    def test_FR_SWM2_AC_4_ask_rihma_with_no_project_open_proposes_one_batch_with_every_fix(self):
        a = swarm_ops_chat.answer(self.factory, "connect all my agents", None, "developer")
        props = [p for p in a["propose"] if p]
        self.assertEqual(len(props), 1)
        args = props[0]["args"]
        self.assertEqual(args["op"], "apply_fixes")
        self.assertEqual(set(args["fixes"]), set(swarm_batch.all_fixes(self.factory)["fixes"]))
        self.assertIn("Kiosk", a["answer"])
        self.assertIn("Shop", a["answer"])

    def test_FR_SWM2_AC_4_nothing_to_connect_says_so(self):
        for p in (self.p, self.kiosk):
            project_archive.archive(self.factory, p.pid, reason="paused work", **WHO)
        a = swarm_ops_chat.answer(self.factory, "connect all my agents", None, "developer")
        self.assertIn("Nothing to connect", a["answer"])
        self.assertEqual(a["propose"], [])


class BatchRoute(ServedCase):
    def test_FR_SWM2_AC_4_the_connect_all_read_lists_the_plan(self):
        self.session(self.main)
        status, out = self.call("GET", "/api/swarm/connect-all")
        self.assertEqual(status, 200, out)
        self.assertIn("swarm.connect-claude", out["fixes"])
        self.assertEqual(out["projects"], [self.p.pid])


if __name__ == "__main__":
    import unittest

    unittest.main()
