"""Signals collected by themselves (FR-SIG1-AC-11): IT names a project's Telegram feedback chat or adds a doorbell for
its website form once, and from then on what users say there arrives on the project's Square without anyone typing it
in. A non-IT persona is refused with IT's steps and nothing is written; Ask Rihma gives IT's steps to anyone else and
proposes the operation to IT. Skipped when git is not installed."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from signal_tools_base import CHAT, IT, WHO, ToolsCase, ops, snapshot  # noqa: E402

from kernel import hooks, signal_held, signal_view, signals_chat  # noqa: E402
from kernel.hooks import HookRefused  # noqa: E402
from kernel.signal_sources import SignalRefused  # noqa: E402


class TelegramTest(ToolsCase):
    def test_FR_SIG1_AC_11_a_projects_telegram_feedback_chat_files_signals(self) -> None:
        self.telegram()
        self.assertEqual(self.finds()["telegram"]["how"], "needs_it")
        out = signal_held.connect_telegram(self.factory, self.game, CHAT, **IT)
        self.assertTrue(out["connected"])
        self.assertEqual(out["status"]["chat_id"], CHAT)
        got = self.update("The ferry icon hides the dock, mail me: p.player@example.com", mid=7)
        self.assertTrue(got["recorded"] and got["kept"])                     # the agent channel note, and the signal
        sq = signal_view.square(self.factory, self.game.pid)
        mine = [r for r in sq["stream"] if r["family"] == "chat"]
        self.assertEqual(len(mine), 1)
        self.assertIn("ferry icon", mine[0]["text"])
        self.assertNotIn("p.player@example.com", mine[0]["text"])          # masked when it arrived
        self.assertEqual(sum(sq["volume"]["series"]["chat"]), 1)
        self.assertEqual(self.finds()["telegram"]["state"], "connected")     # the detected group reads collected
        again = self.update("The ferry icon hides the dock", mid=7)          # the same message delivered twice
        self.assertFalse(again["kept"])
        other = self.update("hello from another group", chat="-1005555555555", mid=8)
        self.assertTrue(other["recorded"])
        self.assertNotIn("signal", other)                                    # another chat: the channel only
        self.assertEqual(len([r for r in signal_view.square(self.factory, self.game.pid)["stream"]
                              if r["family"] == "chat"]), 1)

    def test_FR_SIG1_AC_11_only_it_sets_up_a_feedback_chat_or_a_doorbell_and_nothing_is_written_else(self) -> None:
        before = snapshot(self.factory.home)
        with self.assertRaises(SignalRefused) as caught:
            signal_held.connect_telegram(self.factory, self.game, CHAT, **WHO)
        self.assertIn("IT does", str(caught.exception))
        with self.assertRaises(SignalRefused):
            signal_held.add_doorbell(self.factory, self.game, "lake-form", "standard", "FORM_SECRET", **WHO)
        self.assertEqual(snapshot(self.factory.home), before)


class DoorbellTest(ToolsCase):
    def test_FR_SIG1_AC_11_a_doorbell_for_the_project_collects_its_verified_rings(self) -> None:
        self.assertEqual(self.finds()["form"]["how"], "needs_it")
        out = signal_held.add_doorbell(self.factory, self.game, "lake-form", "standard", "FORM_SECRET", **IT)
        self.assertEqual(out["address"]["path"], "/hooks/lake-form")
        self.assertIn("FORM_SECRET", out["secret"]["said"])
        self.assertNotIn("whsec_", str(out))                                 # a secret is named, never stored
        self.assertEqual(hooks.sources(self.factory)[0]["projects"], [self.game.pid])
        rang = self.ring("lake-form", {"type": "form.submitted", "ref": "form:41"}, msg_id="m-1")
        self.assertEqual(rang.get("inbox"), [self.game.pid])
        stream = signal_view.square(self.factory, self.game.pid)["stream"]
        self.assertIn("form:41", " ".join(r["text"] for r in stream if r["family"] == "issues"))
        self.assertEqual(self.finds()["form"]["state"], "connected")
        before = snapshot(self.factory.home)
        with self.assertRaises(HookRefused) as bad:
            self.ring("lake-form", {"type": "form.submitted", "ref": "form:42"}, key=b"x" * 32)
        self.assertEqual(bad.exception.status, 401)
        self.assertEqual(snapshot(self.factory.home), before)
        repeat = self.ring("lake-form", {"type": "form.submitted", "ref": "form:41"}, msg_id="m-1")
        self.assertEqual((repeat["status"], repeat["accepted"]), (200, False))
        self.assertEqual(snapshot(self.factory.home), before)                # a replayed delivery stores nothing


class ChatTest(ToolsCase):
    def test_FR_SIG1_AC_11_ask_rihma_gives_it_steps_to_others_and_proposes_to_it(self) -> None:
        q = "read our Telegram group as feedback for Lakeside Village (-1001234567890)"
        owner = signals_chat.answer(self.factory, q, None, "business_owner")
        self.assertIn("IT", owner["answer"])
        self.assertIn("platform-wide", owner["answer"].lower())
        self.assertEqual(ops(owner), [])
        it = signals_chat.answer(self.factory, q, None, "it")
        self.assertEqual(ops(it), ["set_feedback_chat"])
        self.assertEqual(it["propose"][0]["args"]["chat_id"], CHAT)
        form = signals_chat.answer(self.factory, "connect the website form of Lakeside Village", None, "it")
        self.assertEqual(ops(form), ["add_signal_doorbell"])
        self.assertNotIn("whsec_", str(form))
        none = signals_chat.answer(self.factory, "connect the website form of Lakeside Village", None, "developer")
        self.assertEqual(ops(none), [])


if __name__ == "__main__":
    unittest.main()
