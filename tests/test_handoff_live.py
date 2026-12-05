"""FR-SWM2-AC-5: a hand-off goes into a chosen running session, not only to a tool: the sessions with their reach, the
whole brief carried by the session's own hook, the channel and the ledger saying which session, the same brief not
sent twice, an unknown or unreachable session refused, and Ask Rihma proposing it from the real sessions."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from delivery_fixture import DANA, SID, SID2, DeliveryCase  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import agent_hook, handoff_live, handoff_state, nudge, swarm_delivery_chat, swarm_tracker  # noqa: E402


class HandoffLiveTest(DeliveryCase):
    def test_FR_SWM2_AC_5_the_sessions_a_hand_off_can_go_into_are_listed_active_first_with_their_reach(self):
        self.session(self.main, SID, minutes_ago=1)
        self.session(self.main, SID2, minutes_ago=600, started_hours_ago=12)
        self.connect(SID)
        rows = handoff_live.sessions(self.p, "claude-code")
        self.assertEqual([r["short"] for r in rows], [SID[:8], SID2[:8]])
        self.assertTrue(rows[0]["active"])
        self.assertEqual(rows[0]["reach"]["level"], "live")
        self.assertEqual(rows[0]["lane"], "claude-code:" + SID[:8])
        self.assertEqual(handoff_live.sessions(self.p, "cursor"), [])

    def test_FR_SWM2_AC_5_the_whole_brief_goes_into_the_chosen_session_and_says_so_in_the_channel_and_ledger(self):
        self.session(self.main, SID)
        self.connect()
        got = handoff_live.deliver(self.p, to="claude-code", session=SID, change="T-002", **DANA)
        self.assertEqual(got["task"], "T-002")
        msg = ch.get(self.p, got["message"]["id"])
        self.assertEqual(msg["kind"], "handoff")
        self.assertIn("session " + SID[:8], msg["text"])
        self.assertEqual(msg["refs"]["tasks"], ["T-002"])
        rec = self.p.ledger().of_kind("agent_handoff")[-1]["event"]["payload"]
        self.assertEqual((rec["via"], rec["session"], rec["task"], rec["person"]), ("session", SID[:8], "T-002",
                                                                                   "Dana Example"))
        n = got["nudge"]
        self.assertEqual((n["kind"], n["session"], n["refs"]["handoff"]), ("handoff", SID[:8], msg["id"]))
        # the session's own hook carries it at its next step: the whole brief, not only the nudge's line
        taken = nudge.claim(self.p, "claude-code", SID, "PostToolUse")
        self.assertEqual([t["id"] for t in taken], [n["id"]])
        text = nudge.delivered_text(self.p, taken[0])
        self.assertIn("The brief of hand-off " + msg["id"], text)
        self.assertIn("Show the tax", text)
        # the Board's tracker says how it was given
        st = next(s for s in handoff_state.states(self.p) if s["handoff"] == msg["id"])
        self.assertEqual(st["via_word"], "Sent into a session")
        self.assertEqual(swarm_tracker.HANDOFF_WORDS["session"], "sent into a session")

    def test_FR_SWM2_AC_5_the_same_brief_twice_an_unknown_or_unreachable_session_and_no_person_are_refused(self):
        self.session(self.main, SID)
        self.connect()
        handoff_live.deliver(self.p, to="claude-code", session=SID[:8], change="T-001", **DANA)
        with self.assertRaises(handoff_live.HandoffRefused) as again:
            handoff_live.deliver(self.p, to="claude-code", session=SID[:8], change="T-001", **DANA)
        self.assertEqual(again.exception.status, 409)
        with self.assertRaises(handoff_live.HandoffRefused) as unknown:
            handoff_live.target(self.p, "claude-code", "deadbeef")
        self.assertEqual(unknown.exception.status, 404)
        with self.assertRaises(handoff_live.HandoffRefused) as unsigned:
            handoff_live.deliver(self.p, to="claude-code", session=SID[:8], change="T-002", person="factory",
                                 persona="developer")
        self.assertEqual(unsigned.exception.status, 403)
        with self.assertRaises(handoff_live.HandoffRefused):
            handoff_live.deliver(self.p, to="any", session=SID[:8], change="T-002", **DANA)   # one tool's session

    def test_FR_SWM2_AC_5_a_brief_file_is_kept_beside_the_project_and_holds_no_token(self):
        self.session(self.main, SID)
        self.connect()
        got = handoff_live.deliver(self.p, to="claude-code", session=SID, change="T-002", **DANA)
        kept = self.p.path(handoff_live.BRIEFS, got["message"]["id"] + ".md")
        self.assertTrue(kept.is_file())
        self.assertEqual(handoff_live.brief_text(self.p, {"kind": "ask", "refs": {"handoff": "../x"}}), "")
        self.assertEqual(handoff_live.brief_text(self.p, {"kind": "handoff", "refs": {"handoff": "../x"}}), "")
        self.assertNotIn("_token", json.dumps(self.p.ledger().of_kind("agent_handoff")[-1]))

    def test_FR_SWM2_AC_5_ask_rihma_proposes_the_hand_off_into_the_running_session_by_rule(self):
        self.session(self.main, SID)
        self.connect()
        got = swarm_delivery_chat.answer(self.factory, "hand off T-002 into the running Claude Code session", self.p,
                                         "developer")
        self.assertEqual(got["by"], "rule")
        prop = got["propose"][0]["args"]
        self.assertEqual((prop["op"], prop["to"], prop["session"], prop["change"]),
                         ("handoff_session", "claude-code", SID[:8], "T-002"))
        self.assertEqual(prop["call"]["path"], f"/api/projects/{self.p.pid}/swarm/handoff")
        self.assertIn("Hears you", got["answer"])
        none = swarm_delivery_chat.answer(self.factory, "send the hand-off into session abcdef12", self.p, "developer")
        self.assertEqual(none["propose"], [])
        self.assertIn("No session abcdef12", none["answer"])

    def test_FR_SWM2_AC_5_with_no_session_running_ask_rihma_says_what_to_do_instead(self):
        got = swarm_delivery_chat.answer(self.factory, "hand off T-001 into the running session", self.p, "developer")
        self.assertEqual(got["propose"], [])
        self.assertIn("No coding agent session is running", got["answer"])
        self.assertIn("hand off T-001 to Claude Code", got["answer"])

    def test_FR_SWM2_AC_5_the_hook_output_carries_the_brief_into_the_session(self):
        self.session(self.main, SID)
        self.connect()
        handoff_live.deliver(self.p, to="claude-code", session=SID, change="T-002", **DANA)
        taken = nudge.claim(self.p, "claude-code", SID, "UserPromptSubmit")
        out = agent_hook.output("UserPromptSubmit", nudge.delivered_text(self.p, taken[0]))
        self.assertIn("Show the tax", json.dumps(out))


if __name__ == "__main__":
    unittest.main()
