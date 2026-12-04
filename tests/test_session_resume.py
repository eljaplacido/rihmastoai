"""Resume an ended session headless (M-150, FR-SWM2-AC-13): the tool's own resume command runs in the session's
folder through the governed console (its personas, a job and its log, ``console_ran``), signed and ledgered
``agent_resumed``; a running session, a paused one, a tool not on this computer, a folder elsewhere, and the tools
with no headless resume (Cursor, the Antigravity CLI) are refused with why. The console's runner here runs nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import SID, WHO, ConnectCase  # noqa: E402
from console_fakes import QuietJobs  # noqa: E402

from kernel import agent_hold, session_resume, swarm_ops_chat  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402

LANE = "claude-code:" + SID[:8]


def found(name: str) -> str:
    return "/usr/local/bin/" + name


class Commands(ConnectCase):
    def test_FR_SWM2_AC_13_each_tool_has_its_own_resume_command(self):
        self.assertEqual(session_resume.argv("claude-code", "abc", "go on"), ["claude", "--resume", "abc", "-p", "go on"])
        self.assertEqual(session_resume.argv("codex", "abc", "go on"), ["codex", "exec", "resume", "abc", "go on"])
        self.assertEqual(session_resume.argv("opencode", "abc", "go on"),
                         ["opencode", "run", "--session", "abc", "go on"])

    def test_FR_SWM2_AC_13_what_cannot_be_resumed_headless_says_why(self):
        row = {"harness": "claude-code", "id": SID, "folder_path": str(self.main), "active": False}
        self.assertTrue(session_resume.offer(row, which=found)["can"])
        self.assertIn("not on this computer's PATH", session_resume.offer(row, which=lambda n: None)["why_not"])
        self.assertIn("folder is not on this computer",
                      session_resume.offer(row | {"folder_path": str(self.tmp / "gone")}, which=found)["why_not"])
        self.assertIn("nudge it instead", session_resume.offer(row | {"active": True}, which=found)["why_not"])
        self.assertIn("Antigravity CLI", session_resume.offer(row | {"harness": "agy"}, which=found)["why_not"])
        self.assertIn("Cursor", session_resume.offer(row | {"harness": "cursor"}, which=found)["why_not"])


class Resume(ConnectCase):
    def ended(self) -> None:
        self.session(self.main, minutes_ago=120)

    def test_FR_SWM2_AC_13_an_ended_session_resumes_through_the_console_signed_and_ledgered(self):
        self.ended()
        jobs = QuietJobs()
        out = session_resume.resume(self.p, LANE, "run the cart tests again", jobs=jobs, which=found, **WHO)
        self.assertEqual(len(jobs.started), 1)
        plan = jobs.started[0]
        self.assertEqual(plan.cwd, self.main)
        self.assertEqual(plan.argv[-4:], ["--resume", SID, "-p", "run the cart tests again"])
        self.assertNotIn("run the cart tests again", plan.display)          # the instruction stays off the record
        resumed = self.p.ledger().of_kind("agent_resumed")[-1]["event"]["payload"]
        self.assertEqual((resumed["lane"], resumed["job"], resumed["person"]), (LANE, out["job"], "Dana Example"))
        ran = self.p.ledger().of_kind("console_ran")[-1]["event"]["payload"]
        self.assertEqual((ran["via"], ran["person"]), ("swarm resume", "Dana Example"))

    def test_FR_SWM2_AC_13_refused_while_paused_while_running_for_a_persona_the_console_refuses(self):
        self.ended()
        agent_hold.hold(self.p, LANE, **WHO)
        with self.assertRaises(DecisionRefused) as e:
            session_resume.resume(self.p, LANE, "carry on", jobs=QuietJobs(), which=found, **WHO)
        self.assertIn("resume it first", str(e.exception))
        agent_hold.release(self.p, LANE, active=False, **WHO)
        with self.assertRaises(Exception):
            session_resume.resume(self.p, LANE, "carry on", jobs=QuietJobs(), which=found, person="Dana Example",
                                  persona="end_user")
        with self.assertRaises(ValueError):
            session_resume.resume(self.p, LANE, "  ", jobs=QuietJobs(), which=found, **WHO)
        self.assertEqual(self.p.ledger().of_kind("agent_resumed"), [])

    def test_FR_SWM2_AC_13_a_session_running_now_is_refused(self):
        self.session(self.main, minutes_ago=1)
        with self.assertRaises(DecisionRefused) as e:
            session_resume.resume(self.p, LANE, "carry on", jobs=QuietJobs(), which=found, **WHO)
        self.assertIn("nudge it instead", str(e.exception))

    def test_FR_SWM2_AC_13_ask_rihma_proposes_the_headless_resume_with_its_command(self):
        self.ended()
        from unittest import mock

        with mock.patch("kernel.session_resume.FIND", found):
            a = swarm_ops_chat.answer(self.factory, f"resume session {SID[:8]} headless: finish the tests", self.p,
                                      "developer")
        self.assertEqual(a["propose"][0]["args"]["op"], "resume_headless")
        self.assertEqual(a["propose"][0]["args"]["text"], "finish the tests")
        self.assertIn("claude --resume", a["answer"])
        # OpenCode ses_* session id with natural phrasing
        import json
        import time

        now_ms = time.time() * 1000
        oc = self.tmp / "xdg" / "opencode" / "storage" / "session" / "prj_1" / "ses_ab12cd34ef56.json"
        oc.parent.mkdir(parents=True, exist_ok=True)
        oc.write_text(json.dumps({"id": "ses_ab12cd34ef56", "title": "Wire tests", "directory": str(self.main),
                                  "time": {"created": now_ms - 7_200_000, "updated": now_ms - 7_200_000}}),
                      encoding="utf-8")
        self.fresh()
        with mock.patch("kernel.session_resume.FIND", found):
            b = swarm_ops_chat.answer(self.factory, "resume the opencode session ses_ab12 and tell it to finish the tests",
                                      self.p, "developer")
        self.assertIsNotNone(b)
        self.assertEqual(b["propose"][0]["args"]["op"], "resume_headless")
        self.assertEqual(b["propose"][0]["args"]["lane"], "opencode:ses_ab12")
        self.assertEqual(b["propose"][0]["args"]["text"], "finish the tests")

    def test_FR_SWM2_AC_13_the_lanes_reach_offers_it_for_an_ended_session(self):
        from unittest import mock

        from kernel import swarm

        self.ended()
        with mock.patch("kernel.session_resume.FIND", found):
            lane = swarm.lane(self.p, LANE)
        self.assertTrue(lane["reach"]["resume"]["can"], lane["reach"])
        self.assertIn("--resume", lane["reach"]["resume"]["command"])


if __name__ == "__main__":
    import unittest

    unittest.main()
