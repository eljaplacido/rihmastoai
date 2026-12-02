"""The Swarm reads sessions and runs honestly (FR-SWM1-AC-11..16).

What a second sweep of a real home found (2026-12-02): a session in a folder holding several projects showed on every
nested and archived sibling, because its file history keeps paths relative to its own folder and every relative path
counted as "under the project"; Ask's "what are the agents doing" listed Rihma's own replies as the newest agent
work; "what is the claude code session doing?" said agent observability was off while the Swarm showed the session;
every session's last active time was its file's modification time, the same for all after a copy; a setup gap or a
value to look at was a "failed run" that needs you; a reading question proposed writing hooks into the folder, even
on an archived project. Each is kept fixed here, on generic folders and made-up session ids.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from console_fakes import PERSON  # noqa: E402
from swarm_fixture import stamp  # noqa: E402
from test_swarm import SID, SwarmCase  # noqa: E402

from kernel import agent_sessions, assistant, devask, project_archive, swarm, swarm_chat  # noqa: E402
from kernel.agentobs import ask as agentobs_q  # noqa: E402

OTHER = "7d7d7d7d-0000-4000-8000-000000000002"


class SessionsBelongWhereTheyWorkedTest(SwarmCase):
    def snapshot(self, path: Path, files: list[str]) -> None:
        """Claude Code's file history: the files it tracks, relative to the folder the session works in."""
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "file-history-snapshot", "messageId": "m1", "snapshot": {
                "messageId": "m1", "trackedFileBackups": {f: {"version": 1} for f in files}}}) + "\n")

    def test_FR_SWM1_AC_11_a_session_above_counts_only_where_its_files_are_and_archived_needs_nothing(self):
        mine = self.session(self.work, OTHER)
        self.snapshot(mine, ["sibling/x.py", "sibling/y.py"])          # all in the sibling folder, said relative
        self.assertEqual(self.fresh()["sessions"], [])
        self.snapshot(mine, ["shop/app.py"])                            # one file of this project, said relative
        [row] = self.fresh()["sessions"]
        self.assertEqual(row["matched_by"], "parent folder, 1 file under main")
        # an archived project's swarm: nothing needs a person but restoring it
        self.p.log("check_ran", {"check": "ci", "kind": "ci", "verdict": "failed", "cause": "ci_failing",
                                 "summary": "ci on main: failure"})
        self.assertTrue(swarm.view(self.p, "24h")["stuck"])
        project_archive.archive(self.factory, self.p.pid, person=PERSON, persona="business_owner", reason="a copy")
        self.assertEqual(swarm.view(self.factory.project(self.p.pid), "24h")["stuck"], [])


class AgentsAreNotRihmaTest(SwarmCase):
    def test_FR_SWM1_AC_12_what_the_agents_do_never_lists_rihmas_own_replies(self):
        self.session(self.main, SID, minutes_ago=30, title="Add the loan form")
        for _ in range(3):
            self.clock.advance(minutes=1)
            self.p.log("model_run", {"role": "assistant", "model": "a-model", "runner": "hosted", "ok": True})
        said = devask.answer(self.factory, self.p, "which agents worked here")["answer"]   # "what are the agents doing"
        newest = said.split("Newest: ", 1)[1]
        self.assertTrue(newest.startswith("Claude Code"), said)
        self.assertNotIn("Rihma's assistant", said)
        self.assertIn("Rihma itself answered or ran a model 3 times, not counted as agent work", said)


class SessionQuestionIsTheSwarmsTest(SwarmCase):
    def test_FR_SWM1_AC_13_what_the_claude_code_session_is_doing_is_answered_from_the_swarm(self):
        self.session(self.main, SID, minutes_ago=1)
        q = "what is the claude code session doing?"
        said = swarm_chat.answer(self.factory, q, self.p, "developer")
        self.assertIsNotNone(said)
        self.assertIn("1 agent session active now", said["answer"])
        hub = agentobs_q.answer(self.factory, q, self.p, "developer")
        self.assertIn("1 agent session active now", hub["answer"])
        self.assertNotIn("agentobs_enable", [p.get("action") for p in hub["propose"]])
        self.assertNotIn("which is off for", hub["answer"])


class LastActiveIsTheSessionsOwnTest(SwarmCase):
    def test_FR_SWM1_AC_14_last_active_is_the_last_recorded_entry_not_the_files_time(self):
        older = self.session(self.main, SID, minutes_ago=600)
        newer = self.session(self.main, OTHER, minutes_ago=90)
        touched = self.now.timestamp()                                  # a copy or a sync touches both at once
        for f in (older, newer):
            os.utime(f, (touched, touched))
        rows = {s["id"]: s for s in self.fresh()["sessions"]}
        self.assertEqual(rows[SID]["last_active_at"], stamp(self.now - dt.timedelta(minutes=600))[:19] + "Z")
        self.assertEqual(rows[OTHER]["last_active_at"], stamp(self.now - dt.timedelta(minutes=90))[:19] + "Z")
        self.assertFalse(rows[SID]["active"])

    def test_FR_SWM1_AC_14_a_session_only_opened_again_keeps_its_last_prompt_or_reply_as_last_active(self):
        # Claude Code appends attachment and system rows when a session is only opened or listed again
        path = self.session(self.main, SID, minutes_ago=600)
        with path.open("a", encoding="utf-8") as fh:
            for kind in ("attachment", "attachment", "system"):
                fh.write(json.dumps({"type": kind, "timestamp": stamp(self.now), "sessionId": SID}) + "\n")
        [row] = self.fresh()["sessions"]
        self.assertEqual(row["last_active_at"], stamp(self.now - dt.timedelta(minutes=600))[:19] + "Z")
        self.assertFalse(row["active"])
        listed = agent_sessions._listed_only(path, self.now.timestamp())       # the rows only listed, read the same
        self.assertEqual(listed["last_active_at"], row["last_active_at"])


class RunsThatNeedYouTest(SwarmCase):
    def test_FR_SWM1_AC_15_a_setup_gap_or_a_look_is_no_failed_run_that_needs_you(self):
        self.p.log("check_ran", {"check": "secrets", "kind": "secrets", "verdict": "failed",
                                 "summary": "9 secret finding(s) in the workspace"})          # not weighed yet
        self.p.log("check_ran", {"check": "secrets", "kind": "secrets", "verdict": "failed", "cause": "secrets_look",
                                 "summary": "3 need a look"})
        v = swarm.view(self.p, "24h")
        checks = next(lane for lane in v["lanes"] if lane["key"] == "checks")
        self.assertEqual(checks["failed"], 0)
        self.assertEqual(checks["tail"], "2 runs, 1 to look at")
        self.assertEqual(v["stuck"], [])
        self.p.log("check_ran", {"check": "tests", "kind": "tests", "verdict": "failed", "cause": "tests_failing",
                                 "summary": "2 failed"})
        self.assertEqual([s["said"] for s in swarm.view(self.p, "24h")["stuck"]],
                         ["Checks: 1 failed run in this window"])


class ReadingProposesNoWriteTest(SwarmCase):
    def test_FR_SWM1_AC_16_a_reading_question_proposes_no_write_and_an_archived_project_none_at_all(self):
        self.session(self.main, SID)
        for q in ("show me the swarm", "who is working on this?"):
            said = swarm_chat.answer(self.factory, q, self.p, "developer")
            self.assertEqual(said["propose"], [], q)
            self.assertIn("connect the agents", said["answer"])
        asked = swarm_chat.answer(self.factory, "connect my agents so they hear me", self.p, "developer")
        self.assertEqual(asked["propose"][0]["args"]["op"], "apply_fixes")
        # the words the answer tells the person to say reach the same proposal through Ask Rihma
        said = swarm_chat.answer(self.factory, "who is working on this?", self.p, "developer")["answer"]
        phrase = said.split('say "', 1)[1].split('"', 1)[0]
        got = assistant.ask(self.factory, phrase, persona="developer", project_id=self.p.pid)
        self.assertEqual([x["args"].get("op") for x in got["propose"]], ["apply_fixes"], (phrase, got["answer"]))
        project_archive.archive(self.factory, self.p.pid, person=PERSON, persona="business_owner", reason="a copy")
        gone = self.factory.project(self.p.pid)
        for q in ("show me the swarm", "connect my agents so they hear me"):
            self.assertEqual(swarm_chat.answer(self.factory, q, gone, "developer")["propose"], [], q)
        self.assertEqual(swarm_chat._connect(self.factory, gone, "developer"), [])
