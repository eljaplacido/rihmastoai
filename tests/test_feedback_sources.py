"""Feedback chat and webhook sources (FR-SIG1-AC-15, FR-SIG1-AC-16).

AC-15: a project's own Telegram feedback chat, named by IT (the bot's token and webhook secret stay platform-wide,
by variable name): a message there becomes a connectable find, then a collected signal with its text masked; another
chat still only reaches the agent channel; one chat feeds one project.

AC-16: webhook sources are added, bound and removed in the cockpit, IT-signed (403 for anyone else): a source that
becomes ``project_signal`` rings into each bound project's inbox and is collected on its Square; a secret's value is
never stored or echoed. Ask Rihma proposes the same to IT. Skipped when git is not installed.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_cockpit  # noqa: E402
from signal_tools_base import CHAT, ENV, IT, SECRET, WHO, ToolsCase, ops, snapshot  # noqa: E402

from kernel import hooks, signal_inbox, signal_sources, signal_view, signals_chat, telegram_feedback  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402


class FeedbackChatTest(ToolsCase):
    def test_FR_SIG1_AC_15_a_projects_feedback_chat_is_found_then_collected_masked(self) -> None:
        self.telegram()
        with self.assertRaises(DecisionRefused):
            telegram_feedback.set_chat(self.factory, self.game, CHAT, **WHO)
        st = telegram_feedback.set_chat(self.factory, self.game, CHAT, **IT)
        self.assertEqual(st["chat_id"], CHAT)
        self.assertIn("platform-wide", st["scope"]["bot"])
        self.assertIn("this project", st["scope"]["chat"])
        st_env = telegram_feedback.status(self.factory, self.game, ENV)
        self.assertTrue(st_env["ready"])
        self.assertNotIn(ENV["TG_BOT_TOKEN"], str(st_env))                    # names only, never a value
        with self.assertRaises(DecisionRefused):                              # one chat feeds one project
            telegram_feedback.set_chat(self.factory, self.ferry, CHAT, **IT)
        self.update("The lantern quest never ends, call me on +358 40 765 4321", mid=3)
        find = self.finds()["inbox:telegram"]
        self.assertEqual((find["how"], find["state"], find["count"]), ("connectable", "found", 1))
        self.connect("inbox:telegram")
        recs = [r for r in signal_view.square(self.factory, self.game.pid)["stream"] if r["family"] == "chat"]
        self.assertEqual(len(recs), 1)
        self.assertNotIn("765 4321", recs[0]["text"])
        self.update("Love the new boats", mid=4)                              # pushed: counts without a read
        self.assertEqual(len([r for r in signal_view.square(self.factory, self.game.pid)["stream"]
                              if r["family"] == "chat"]), 2)
        other = self.update("not this project's chat", chat="-1004444444444", mid=5)
        self.assertNotIn("signal", other)
        self.assertEqual(len(signal_inbox.channels(self.game)), 1)
        self.assertEqual(self.game.ledger().of_kind("telegram_feedback_chat_set")[-1]["event"]["payload"]["chat_id"],
                         CHAT)


class HookSourceRouteTest(test_cockpit.CockpitTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Bike shop")
        self.q = self.new(title="Ferry timetable")

    def test_FR_SIG1_AC_16_webhook_sources_are_added_bound_and_removed_in_the_cockpit_by_it(self) -> None:
        body = {"id": "tracker", "scheme": "standard", "secret_env": "TRACKER_SECRET", "becomes": "project_signal",
                "bind": [self.p.pid]}
        before = snapshot(self.factory.home)
        st, out, _ = self.call("POST", "/api/hooks/sources", body | WHO)
        self.assertEqual(st, 403, out)
        self.assertEqual(snapshot(self.factory.home), before)                 # refused: nothing written
        st, out, _ = self.call("POST", "/api/hooks/sources", body | {"secret_env": SECRET} | IT)
        self.assertEqual(st, 400, out)                                        # a value, not a name: refused
        st, out, _ = self.call("POST", "/api/hooks/sources", body | IT)
        self.assertEqual(st, 201, out)
        self.assertEqual(out["address"], "/hooks/tracker")
        st, listed, _ = self.call("GET", "/api/hooks/sources")
        self.assertEqual((st, listed["sources"][0]["projects"]), (200, [self.p.pid]))
        st, out, _ = self.call("POST", "/api/hooks/sources/tracker/bind", {"projects": [self.p.pid, self.q.pid]} | IT)
        self.assertEqual((st, out["source"]["projects"]), (200, [self.p.pid, self.q.pid]))
        self.assertIn("inbox:hook:tracker", [f["key"] for f in __import__("kernel.signal_found", fromlist=["x"])
                                             .detect(self.factory, self.p)["finds"]])
        signal_sources.connect(self.factory, self.p, "inbox:hook:tracker", **WHO)
        import json

        from kernel.hooks import sign_standard
        from signal_tools_base import KEY

        raw = json.dumps({"type": "issue.opened", "ref": "tracker:77"}).encode("utf-8")
        stamp = int(self.clock.now().timestamp())
        headers = {"webhook-id": "m-77", "webhook-timestamp": str(stamp),
                   "webhook-signature": sign_standard(KEY, "m-77", stamp, raw)}
        rang = hooks.receive(self.factory, "tracker", headers, raw, environ={"TRACKER_SECRET": SECRET})
        self.assertEqual(sorted(rang["inbox"]), sorted([self.p.pid, self.q.pid]))
        stream = signal_view.square(self.factory, self.p.pid)["stream"]
        self.assertIn("tracker:77", " ".join(r["text"] for r in stream))
        home = "".join(p.read_text(encoding="utf-8", errors="replace") for p in Path(self.factory.home).rglob("*.json"))
        self.assertNotIn(SECRET, home)                                         # never stored
        st, out, _ = self.call("POST", "/api/hooks/sources/tracker/remove", WHO)
        self.assertEqual(st, 403, out)
        st, out, _ = self.call("POST", "/api/hooks/sources/tracker/remove", IT)
        self.assertEqual(st, 200, out)
        self.assertEqual(out["stopped"], [f"{self.p.pid}/SS-1"])
        self.assertEqual(signal_sources.get(self.p, "SS-1")["state"], "stopped")

    def test_FR_SIG1_AC_15_the_feedback_chat_route_is_its_and_reads_need_no_signature(self) -> None:
        st, out, _ = self.call("GET", f"/api/projects/{self.p.pid}/feedback-chat")
        self.assertEqual((st, out["chat_id"]), (200, None))
        self.assertTrue(out["missing"])
        st, out, _ = self.call("PUT", f"/api/projects/{self.p.pid}/feedback-chat", {"chat_id": CHAT} | WHO)
        self.assertEqual(st, 403, out)
        st, out, _ = self.call("PUT", f"/api/projects/{self.p.pid}/feedback-chat", {"chat_id": CHAT} | IT)
        self.assertEqual((st, out["status"]["chat_id"], out["connected"]), (200, CHAT, True))

    def test_FR_SIG1_AC_15_ui_fetches_and_manages_feedback_chat_without_tme_find(self) -> None:
        root = Path(__file__).resolve().parent.parent
        sq_js = (root / "cockpit" / "static" / "square_signals.js").read_text(encoding="utf-8")
        tools_js = (root / "cockpit" / "static" / "square_signal_tools.js").read_text(encoding="utf-8")
        self.assertIn("/feedback-chat", sq_js)
        self.assertIn('family === "chat"', sq_js)
        self.assertIn("Feedback chat on Telegram", tools_js)
        self.assertIn("sq-tg-clear:", tools_js)
        self.assertIn("token_env", tools_js)
        self.assertIn("webhook_secret_env", tools_js)


class ChatTest(ToolsCase):
    def test_FR_SIG1_AC_16_ask_rihma_lists_adds_and_removes_webhook_sources_for_it(self) -> None:
        q = "add a webhook source tracker with secret TRACKER_SECRET for Lakeside Village"
        self.assertEqual(ops(signals_chat.answer(self.factory, q, None, "developer")), [])
        out = signals_chat.answer(self.factory, q, None, "it")
        self.assertEqual(ops(out), ["add_hook_source"])
        args = next(p["args"] for p in out["propose"] if p.get("action") != "open")
        self.assertEqual((args["becomes"], args["bind"], args["secret_env"]),
                         ("project_signal", [self.game.pid], "TRACKER_SECRET"))
        hooks.add_source(self.factory, "tracker", scheme="standard", secret_env="TRACKER_SECRET",
                         becomes="project_signal", bind=[self.game.pid], **IT)
        listed = signals_chat.answer(self.factory, "which webhook sources are there?", None, "business_owner")
        self.assertIn("tracker (standard, becomes project_signal, secret in TRACKER_SECRET", listed["answer"])
        gone = signals_chat.answer(self.factory, "remove webhook source tracker", None, "it")
        self.assertEqual(ops(gone), ["remove_hook_source"])


if __name__ == "__main__":
    unittest.main()
