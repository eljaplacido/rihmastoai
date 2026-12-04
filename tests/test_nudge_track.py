"""FR-SWM2-AC-6: a nudge is followed past delivered: Seen when its session acted after it, Send again when it waits
too long, its answer read and replied to, each signed and recorded, on the Swarm's tracker and through Ask Rihma."""

from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from delivery_fixture import DANA, SID, DeliveryCase  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import agent_hook, nudge, nudge_track, swarm, swarm_delivery_chat  # noqa: E402
from kernel.store import FixedClock  # noqa: E402


class NudgeTrackTest(DeliveryCase):
    def later(self, minutes: int) -> None:
        self.now = self.now + dt.timedelta(minutes=minutes)
        self.clock = FixedClock(self.now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.factory.clock = self.clock

    def sent(self, text: str = "Where does T-002 stand?") -> dict:
        return nudge.create(self.p, to="claude-code", session=SID[:8], text=text, **DANA)

    def answered(self, n: dict) -> dict:
        author = ch.agent("claude-code", "Dana Example", "developer", harness="claude-code")
        return ch.post(self.p, author=author, kind="answer", text="T-002 is half done: the tax shows.",
                       refs={"message": n["message"]})

    def item(self, nid: str) -> dict:
        return next(t for t in swarm.view(self.p, "24h")["tracker"] if t["id"] == nid)

    def test_FR_SWM2_AC_6_a_delivered_nudge_is_seen_when_its_session_acts_after_it(self):
        self.session(self.main, SID)
        self.connect(SID)
        n = self.sent()
        nudge.claim(self.p, "claude-code", SID, "PostToolUse")
        steps = {s["key"]: s for s in self.item(n["id"])["steps"]}
        self.assertEqual(list(steps), ["sent", "delivered", "seen", "answered"])
        self.assertFalse(steps["seen"]["done"])                      # nothing after the delivery yet
        self.assertEqual(steps["seen"]["word"], "Seen")
        path = agent_hook.presence_path(self.p.path("."), SID)
        doc = path.read_text(encoding="utf-8").replace('"event": "SessionStart"', '"event": "Stop"')
        path.write_text(doc.replace(doc[doc.index('"at": "') + 7:doc.index('"at": "') + 27],
                                    (self.now + dt.timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")),
                        encoding="utf-8")
        self.assertTrue({s["key"]: s for s in self.item(n["id"])["steps"]}["seen"]["done"])
        self.answered(n)
        steps = {s["key"]: s for s in self.item(n["id"])["steps"]}
        self.assertTrue(steps["seen"]["done"] and steps["answered"]["done"])   # answered is seen

    def test_FR_SWM2_AC_6_a_nudge_delivered_and_unanswered_for_thirty_minutes_can_be_sent_again_signed(self):
        self.session(self.main, SID)
        self.connect(SID)
        n = self.sent()
        nudge.claim(self.p, "claude-code", SID, "PostToolUse")
        self.assertIsNone(self.item(n["id"])["resend"])
        with self.assertRaises(nudge.NudgeRefused) as early:
            nudge_track.resend(self.p, n["id"], **DANA)
        self.assertIn("delivered and not answered for 30 min", str(early.exception))
        self.later(nudge_track.RESEND_MIN + 1)
        item = self.item(n["id"])
        self.assertIn("not answered", item["resend"])
        self.assertEqual(item["stalled"]["fix"]["kind"], "resend")
        again = nudge_track.resend(self.p, n["id"], **DANA)
        self.assertEqual((again["text"], again["session"], again["refs"]["resend_of"]), (n["text"], SID[:8], n["id"]))
        rec = self.p.ledger().of_kind("nudge_resent")[-1]["event"]["payload"]
        self.assertEqual((rec["id"], rec["of"], rec["person"]), (again["id"], n["id"], "Dana Example"))
        self.assertEqual(self.item(again["id"])["resend_of"], n["id"])
        with self.assertRaises(nudge.NudgeRefused):
            nudge_track.resend(self.p, n["id"], person="factory", persona="developer")   # never unsigned

    def test_FR_SWM2_AC_6_a_nudge_never_delivered_is_withdrawn_and_sent_again(self):
        n = self.sent()
        self.later(nudge.STALL_MIN + 1)
        with self.assertRaises(nudge.NudgeRefused):
            nudge_track.resend(self.p, n["id"], session="bad", **DANA)
        # invalid session must fail before withdrawing the original nudge
        self.assertEqual(next(x for x in nudge.listed(self.p) if x["id"] == n["id"])["state"], "sent")
        again = nudge_track.resend(self.p, n["id"], **DANA)
        states = {x["id"]: x["state"] for x in nudge.listed(self.p)}
        self.assertEqual((states[n["id"]], states[again["id"]]), ("withdrawn", "sent"))

    def test_FR_SWM2_AC_6_the_answer_is_read_and_a_reply_threads_under_it_to_the_session_that_answered(self):
        self.session(self.main, SID)
        self.connect(SID)
        n = self.sent()
        nudge.claim(self.p, "claude-code", SID, "PostToolUse")
        with self.assertRaises(nudge.NudgeRefused):
            nudge_track.reply(self.p, n["id"], "thanks", **DANA)              # no answer yet
        ans = self.answered(n)
        item = self.item(n["id"])
        self.assertEqual(nudge_track.reply_ref(item, self.p.pid)["href"], f"#/p/{self.p.pid}/agents/{ans['id']}")
        made = nudge_track.reply(self.p, n["id"], "Now run the full suite", **DANA)
        self.assertEqual((made["session"], made["refs"]["reply_of"], made["reply_to"]), (SID[:8], n["id"], ans["id"]))
        self.assertEqual(ch.get(self.p, made["message"])["refs"]["message"], ans["id"])   # threaded under the answer

    def test_FR_SWM2_AC_6_ask_rihma_sends_again_reads_the_answer_and_replies_by_rule(self):
        self.session(self.main, SID)
        self.connect(SID)
        n = self.sent()
        nudge.claim(self.p, "claude-code", SID, "PostToolUse")
        self.later(nudge_track.RESEND_MIN + 1)
        got = swarm_delivery_chat.answer(self.factory, f"send {n['id']} again", self.p, "developer")
        self.assertEqual(got["propose"][0]["args"]["op"], "resend_nudge")
        self.assertEqual(got["propose"][0]["args"]["call"]["path"], f"/api/projects/{self.p.pid}/swarm/resend")
        self.assertEqual(got["navigate"]["control"], "swarm_resend")
        # unrelated resend/read questions and ask ids must not be hijacked
        self.assertIsNone(swarm_delivery_chat.answer(self.factory, "send the review link again", self.p, "developer"))
        self.assertIsNone(swarm_delivery_chat.answer(self.factory, "resend AK-0001", self.p, "developer"))
        self.assertIsNone(swarm_delivery_chat.answer(self.factory, "read the answer to AK-0001", self.p, "developer"))
        self.assertIsNone(swarm_delivery_chat.answer(self.factory, "what did it say", self.p, "developer"))
        self.assertIsNone(swarm_delivery_chat.answer(self.factory, "read the answer", self.p, "developer"))
        other = swarm_delivery_chat.answer(self.factory, "resend it to session 5e6f7a8b", self.p, "developer")
        self.assertEqual(other["propose"][0]["args"]["session"], "5e6f7a8b")
        ans = self.answered(n)
        read = swarm_delivery_chat.answer(self.factory, "what did Claude Code answer?", self.p, "developer")
        self.assertIn("T-002 is half done", read["answer"])
        self.assertEqual(read["navigate"]["route"], f"#/p/{self.p.pid}/agents/{ans['id']}")
        read_id = swarm_delivery_chat.answer(self.factory, f"read the answer to {n['id']}", self.p, "developer")
        self.assertIn("T-002 is half done", read_id["answer"])
        rep = swarm_delivery_chat.answer(self.factory, f"reply to {n['id']}: now run the full suite", self.p,
                                         "developer")
        args = rep["propose"][0]["args"]
        self.assertEqual((args["op"], args["nudge"], args["text"]), ("reply_nudge", n["id"], "now run the full suite"))
        none = swarm_delivery_chat.answer(self.factory, f"send {n['id']} again", self.p, "developer")
        self.assertEqual(none["propose"], [])                               # answered: nothing to send again
        self.assertIn("answered", none["answer"])


if __name__ == "__main__":
    unittest.main()
