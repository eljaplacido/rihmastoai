"""What a coding agent session knows (FR-SWV1-AC-6, M-136): the rules it loaded, the personal files named and never
read, the specs it read, its skills and Rihma tools, and what its hand-off brief carried against what it took in."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import SID, ViewCase, serve, tree  # noqa: E402

from kernel import agent_sessions, assistant, swarm_chat, swarm_context  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SECRET = "personal words never read"


class ContextTest(ViewCase):
    def setUp(self) -> None:
        super().setUp()
        (self.main / "CLAUDE.md").write_text("# Shop\nUse the shared form helpers.\n", encoding="utf-8")
        (self.main / ".claude" / "rules").mkdir(parents=True)
        (self.main / ".claude" / "rules" / "style.md").write_text("Short functions.\n", encoding="utf-8")
        (self.main / "CLAUDE.local.md").write_text(SECRET, encoding="utf-8")
        (self.agent_home / ".claude" / "CLAUDE.md").write_text(SECRET, encoding="utf-8")
        self.p.write("contract.json", {"requirements": [
            {"id": "FR-A", "statement": "A loan form", "acceptance": [{"id": "FR-A-AC-1", "then": "it saves"}]},
            {"id": "FR-B", "statement": "A receipt", "acceptance": [{"id": "FR-B-AC-1", "then": "it prints"}]}]})

    def worked(self, path: Path) -> None:
        at = self.ago(minutes=2)
        self.usage_rows(path, [
            {"type": "user", "timestamp": at, "message": {"role": "user", "content": "Do FR-A-AC-1, and FR-C-AC-9"}},
            {"type": "assistant", "timestamp": at, "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": str(self.main / "docs" /
                                                                                         "payment-spec.md")}},
                {"type": "tool_use", "id": "t2", "name": "Skill", "input": {"skill": "write-tests"}},
                {"type": "tool_use", "id": "t3", "name": "mcp__rihmasto__rihma_handoff", "input": {}}]}}])

    def row(self) -> dict:
        agent_sessions.clear_cache()
        return next(s for s in agent_sessions.sessions(self.p)["sessions"] if s["lane"] == "claude-code:1a2b3c4d")

    def test_FR_SWV1_AC_6_known_lists_rules_loaded_and_names_personal_files_without_reading_them(self):
        self.worked(self.session(self.main, SID, minutes_ago=1))
        k = swarm_context.known(self.p, self.row())
        self.assertEqual([r["path"] for r in k["rules"]], ["CLAUDE.md", ".claude/rules/style.md"])
        self.assertEqual({p["path"] for p in k["personal"]}, {"CLAUDE.local.md", "~/.claude/CLAUDE.md"})
        self.assertTrue(all(p["said"] == "personal, never read" for p in k["personal"]))
        self.assertNotIn(SECRET, repr(k))
        self.assertEqual([s["path"] for s in k["specs"]], ["docs/payment-spec.md"])
        self.assertEqual((k["skills"], k["mcp_tools"]), (["write-tests"], ["rihma_handoff"]))

    def test_FR_SWV1_AC_6_a_folder_not_on_this_computer_says_so(self):
        k = swarm_context.known(self.p, {"lane": "x", "harness": "claude-code", "cwd": str(self.tmp / "gone")})
        self.assertEqual(k["rules"], [])
        self.assertEqual(k["rules_why"], "the session's folder is not on this computer")

    def test_FR_SWV1_AC_6_the_hand_off_diff_marks_carried_dropped_and_seen_not_carried(self):
        self.handoff(3, change=None)
        self.worked(self.session(self.main, SID, minutes_ago=1, started_hours_ago=2))
        d = swarm_context.handoff_diff(self.p, self.row())
        state = {r["key"]: r["state"] for r in d["rows"]}
        self.assertEqual(state["FR-A-AC-1"], "carried_seen")
        self.assertEqual(state["FR-B-AC-1"], "dropped")
        self.assertEqual(state["FR-C-AC-9"], "seen_not_carried")
        self.assertIn("FR-B-AC-1", d["dropped"])
        self.assertIn("dropped", d["said"])
        self.assertEqual(swarm_context.handoff_diff(self.p, {"lane": "nobody"})["said"],
                         "No hand-off reached this session.")

    def test_FR_SWV1_AC_6_ask_rihma_what_a_session_knows_and_hands_it_the_missing_context(self):
        self.handoff(3, change=None)
        self.worked(self.session(self.main, SID, minutes_ago=1, started_hours_ago=2))
        got = swarm_chat.answer(self.factory, "what does the Claude Code session 1a2b3c4d know?", self.p, "developer")
        self.assertIn("Rules it loaded: CLAUDE.md, .claude/rules/style.md", got["answer"])
        self.assertIn("Personal files, never read by Rihmasto", got["answer"])
        self.assertEqual(got["navigate"]["control"], "swarm_known")
        prop = got["propose"][0]["args"]
        self.assertEqual((prop["op"], prop["session"]), ("nudge_agent", "1a2b3c4d"))
        self.assertIn("FR-B-AC-1", prop["text"])
        lost = assistant.ask(self.factory, "what did the hand-off lose?", project_id=self.p.pid, persona="developer")
        self.assertIn("dropped 1", lost["answer"])
        self.assertNotIn("Rules it loaded", lost["answer"])
        self.assertEqual(lost["navigate"]["control"], "swarm_known")

    def test_FR_SWV1_AC_6_a_handoff_naming_an_unknown_task_falls_back_cleanly(self):
        self.handoff(3, change="T-999")
        self.worked(self.session(self.main, SID, minutes_ago=1, started_hours_ago=2))
        d = swarm_context.handoff_diff(self.p, self.row())
        self.assertIsNotNone(d["handoff"])
        self.assertIn("FR-B-AC-1", d["dropped"])

    def test_FR_SWV1_AC_6_the_lane_drawer_carries_it_and_reading_writes_nothing(self):
        self.worked(self.session(self.main, SID, minutes_ago=1))
        call = serve(self)
        before = tree(self.factory.home)
        status, lane, _ = call("GET", f"/api/projects/{self.p.pid}/swarm/lane?lane=claude-code:1a2b3c4d")
        self.assertEqual(status, 200, lane)
        self.assertEqual(lane["known"]["rules"][0]["path"], "CLAUDE.md")
        self.assertEqual(lane["handoff_diff"]["handoff"], None)
        self.assertEqual(tree(self.factory.home), before)
        js = (ROOT / "cockpit" / "static" / "swarm_known.js").read_text(encoding="utf-8")
        for needle in ('"data-control": "swarm_known"', "Hand it the missing context", "personal, never read"):
            self.assertIn(needle, js)


if __name__ == "__main__":
    unittest.main()
