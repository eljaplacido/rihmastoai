"""CI run history (FR-AUM1-AC-10): each look of Health's CI check keeps the runs it read (30 a look) in the project's
history, one row per run, never a token; each workflow is a lane of its own runs on the Automations timeline; Ask
Rihma's "how has CI done?" answers from the history with the next step, and says not measured, never 0 or failed,
before anything was read."""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from console_fakes import PERSON, Stub  # noqa: E402
from test_checks import TOKEN, ChecksCase  # noqa: E402

from kernel import automation_runs, ci_history_chat  # noqa: E402
from kernel import ci_run_history as hist  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402


def run(rid: int, conclusion: str, sha: str, at: str, **more) -> dict:
    return {"id": rid, "name": "CI", "status": "completed", "conclusion": conclusion, "head_sha": sha * 40,
            "created_at": at, "event": "push", "head_branch": "trunk",
            "html_url": f"https://github.com/acme/shop/actions/runs/{rid}", **more}


class HistoryTest(ChecksCase):
    def setUp(self):
        super().setUp()
        self.only_bin()
        self.stub = Stub({"/repos/acme/shop": (200, {"default_branch": "trunk"}),
                          "/repos/acme/shop/actions/runs": (200, {"workflow_runs": []})})
        self.addCleanup(self.stub.close)
        self.config = {"repo": "acme/shop", "api": self.stub.url, "token_env": "SHOP_CI_TOKEN"}

    def look(self, runs: list[dict]) -> dict:
        self.stub.routes["/repos/acme/shop/actions/runs"] = (200, {"workflow_runs": runs})
        with mock.patch.dict(os.environ, {"SHOP_CI_TOKEN": TOKEN}):
            if "ci" not in cstore.enabled(self.p):
                cstore.enable(self.p, "ci", person=PERSON, persona="developer", config=self.config)
            return cstore.run(self.p, "ci", person=PERSON, persona="developer")

    def test_FR_AUM1_AC_10_each_look_keeps_its_runs_once_each_and_never_a_token(self):
        self.look([run(3, "failure", "c", "2026-11-22T10:00:00Z"), run(2, "success", "b", "2026-11-21T10:00:00Z")])
        self.look([run(4, "failure", "d", "2026-11-22T11:00:00Z"), run(3, "failure", "c", "2026-11-22T10:00:00Z")])
        kept = hist.load(self.p)
        self.assertEqual([r["id"] for r in kept], [4, 3, 2])               # newest first, each run once
        self.assertEqual((kept[0]["event"], kept[0]["branch"]), ("push", "trunk"))
        self.assertEqual(kept[0]["url"], "https://github.com/acme/shop/actions/runs/4")
        text = self.p.path("checks", "ci_runs.json").read_text(encoding="utf-8")
        self.assertNotIn(TOKEN, text)
        got = hist.history(self.p, {"name": "CI", "file": ".github/workflows/ci.yml"})
        s = got["summary"]
        self.assertEqual((s["runs"], s["passed"], s["failed"], s["streak"], s["pass_rate"]), (3, 1, 2, 2, 33))
        self.assertIn("failing 2 run(s) in a row", s["said"])
        self.assertIn("the last failure was on " + "d" * 7, s["said"])

    def test_FR_AUM1_AC_10_the_history_keeps_sixty_days_and_drops_what_is_not_the_runs_own(self):
        old = (self.factory.clock.now() - dt.timedelta(days=hist.MAX_DAYS + 1)).isoformat().replace("+00:00", "Z")
        hist.keep(self.p, [{"id": 1, "workflow": "CI", "conclusion": "success", "status": "completed", "at": old},
                           {"id": 9, "workflow": "CI", "conclusion": "success", "status": "completed",
                            "at": "2026-11-22T09:00:00Z", "token": TOKEN, "log": "secret output",
                            "url": f"https://github.com/acme/shop/actions/runs/9?token={TOKEN}"}])
        kept = hist.load(self.p)
        self.assertEqual([r["id"] for r in kept], [9])
        self.assertEqual(set(kept[0]) - set(hist.FIELDS), set())           # no token, log nor a signed address
        self.assertNotIn(TOKEN, json.dumps(kept))

    def test_FR_AUM1_AC_10_each_workflow_is_a_lane_of_its_own_runs_on_the_timeline(self):
        self.look([run(5, "failure", "e", "2026-11-22T10:00:00Z"), run(6, "success", "f", "2026-11-21T10:00:00Z")])
        r = automation_runs.runs(self.factory, self.p)
        lane = next(lane for lane in r["lanes"] if lane["kind"] == "ci")
        self.assertEqual(lane["label"], "CI: CI")
        self.assertEqual([m["run"] for m in lane["marks"]], [f"ci:{self.p.pid}:6", f"ci:{self.p.pid}:5"])
        self.assertEqual([m["outcome"] for m in lane["marks"]], ["ok", "failed"])
        self.assertEqual(lane["marks"][-1]["url"], "https://github.com/acme/shop/actions/runs/5")
        self.assertIn("2 runs, 1 failed", lane["tail"])


class NotMeasuredTest(ChecksCase):
    def test_FR_AUM1_AC_10_before_any_run_is_read_it_says_what_to_do_never_zero(self):
        self.assertEqual(hist.lanes(self.p, self.factory.clock.now() - dt.timedelta(days=14),
                                    self.factory.clock.now()), [])           # nothing read, no CI: no lane
        off = ask(self.factory, "how has CI done?", persona="developer", project_id=self.p.pid)
        self.assertEqual(off["by"], "rule")
        self.assertIn("no CI run is kept yet", off["answer"])
        self.assertIn("turn on Health's CI check", off["answer"])
        self.assertNotIn("0 run", off["answer"])
        self.assertEqual(off["navigate"]["route"], f"#/p/{self.p.pid}/automations")
        cstore.enable(self.p, "ci", person=PERSON, persona="developer")
        on = ci_history_chat.answer(self.factory, "did the CI fail this week?", self.p, "developer")
        self.assertIn("CI of Shop this week", on["answer"])
        self.assertIn("the CI check has not read a run", on["answer"])

    def test_FR_AUM1_AC_10_ask_rihma_reads_the_history_with_its_numbers(self):
        hist.keep(self.p, [{"id": 7, "workflow": "CI", "status": "completed", "conclusion": "failure",
                            "commit": "abc1234", "at": "2026-11-22T08:00:00Z"},
                           {"id": 6, "workflow": "CI", "status": "completed", "conclusion": "success",
                            "commit": "abc1233", "at": "2026-11-21T08:00:00Z"}])
        cstore.enable(self.p, "ci", person=PERSON, persona="developer")
        out = ask(self.factory, "what is the CI history?", persona="developer", project_id=self.p.pid)
        self.assertIn("2 run(s) kept, 1 passed, 1 failed (pass rate 50%)", out["answer"])
        self.assertIn("the last failure was on abc1234", out["answer"])
        self.assertTrue(ci_history_chat.ASKS.search("how has CI been going?"))
        self.assertFalse(ci_history_chat.ASKS.search("what is a CI pipeline?"))


if __name__ == "__main__":
    unittest.main()
