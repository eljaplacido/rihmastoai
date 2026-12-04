"""FR-AUM1-AC-14 (part): an automation run's output kept beside its run id (kernel/run_output.py), masked, its last
8 KB, pruned to 30 days and 200 files; a command run keeps it and its trace shows it. Every token is made up."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_automations import AutoCase  # noqa: E402

from kernel import assistant, automation_trace, run_output  # noqa: E402
from kernel import automations_actions as acts  # noqa: E402
from kernel import automations_run as run  # noqa: E402

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"      # a made-up GitHub token, in pieces


class OutputTest(AutoCase):
    def test_FR_AUM1_AC_14_output_is_kept_masked_and_cut_to_its_last_8_kb(self):
        lines = [f"line {i} " + "x" * 60 for i in range(400)] + [f"export GITHUB_TOKEN={TOKEN}", "FAILED test_cart"]
        path = run_output.keep(self.factory, "AU-001-1", lines)
        self.assertIsNotNone(path)
        got = run_output.read(self.factory, "AU-001-1")
        self.assertTrue(got["cut"])
        self.assertLessEqual(len("\n".join(got["lines"]).encode("utf-8")), run_output.LIMIT)
        self.assertEqual(got["lines"][-1], "FAILED test_cart")
        self.assertNotIn(TOKEN, path.read_text(encoding="utf-8"))
        self.assertIsNone(run_output.keep(self.factory, "AU-001-2", ""))         # nothing to keep
        self.assertIsNone(run_output.keep(self.factory, None, "printed"))         # no run id
        self.assertIsNone(run_output.keep(self.factory, "../escape", "printed"))  # never a path
        self.assertIsNone(run_output.read(self.factory, "AU-001-9"))

    def test_FR_AUM1_AC_14_old_and_surplus_logs_are_pruned(self):
        folder = self.factory.home / "automations" / "runs"
        folder.mkdir(parents=True)
        now = self.factory.clock.now().timestamp()
        for i in range(205):
            p = folder / f"AU-001-{i + 1}.log"
            p.write_text("# head\nok\n", encoding="utf-8")
            os.utime(p, (now - 3600 + i, now - 3600 + i))
        old = folder / "AU-002-1.log"
        old.write_text("# head\nold\n", encoding="utf-8")
        os.utime(old, (now - 31 * 86400, now - 31 * 86400))
        self.assertEqual(run_output.prune(self.factory), 6)
        left = sorted(p.name for p in folder.glob("*.log"))
        self.assertEqual(len(left), run_output.FILES)
        self.assertNotIn("AU-002-1.log", left)
        self.assertNotIn("AU-001-1.log", left)          # the oldest beyond 200 went first

    def test_FR_AUM1_AC_14_a_command_run_keeps_its_output_under_its_run_id_and_its_trace_shows_it(self):
        a = self.add(person="Dana", persona="developer", trigger={"kind": "event", "types": ["release_done"]},
                     action={"kind": "command"})

        def fake(factory, a, f, tools):
            return {"outcome": "done", "verdict": "failed", "detail": "the project's own tests: failed",
                    "output": run_output.of_suite({"runs": [{"runner": "pytest", "verdict": "failed",
                                                             "tail": [f"token={TOKEN}", "1 failed, 3 passed"]}],
                                                   "reason": "1 test failed"})}

        with mock.patch.dict(acts.HANDLERS, {"command": fake}):
            self.a.log("release_done", {"release": 1})
            run.tick(self.factory)
        row = self.ran(a["id"])[0]
        self.assertEqual(row["run"], "AU-001-1")
        self.assertNotIn("output", row)
        kept = run_output.read(self.factory, "AU-001-1")
        self.assertEqual(kept["lines"][0], "$ pytest: failed")
        self.assertEqual(kept["lines"][-1], "1 test failed")
        self.assertNotIn(TOKEN, "\n".join(kept["lines"]))
        t = automation_trace.trace(self.factory, "AU-001-1")
        self.assertEqual(t["output"]["lines"], kept["lines"])
        out = [s["text"] for s in t["steps"] if s["text"].startswith("Output: ")]
        self.assertEqual(len(out), 1)
        self.assertIn("1 failed, 3 passed", out[0])
        self.assertTrue(t["steps"][-1]["text"])         # the next step stays last
        said = assistant.ask(self.factory, "show the output of AU-001-1", persona="developer")
        self.assertIn("Its output ends: 1 test failed", said["answer"])
        self.assertIn("AU-001-1", said["navigate"]["route"])
