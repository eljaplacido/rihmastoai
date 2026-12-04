"""Telegram replies linked to their asks (M-012 D, FR-ITR1): a send keeps its Telegram message id; a reply to it, or one
naming an ask id, is a proposed answer of that ask; an unsigned Telegram user never answers until a person accepts it,
signed; the webhook's secret is still checked in constant time. Invented fixtures; nothing is sent anywhere."""

from __future__ import annotations

import inspect
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import asks, hitl, hitl_links, hitl_send, telegram_bot, telegram_chat, telegram_threads  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.store import REPO_ROOT  # noqa: E402

ENV = {"TG_BOT_TOKEN": "bot-tok-test", "TG_WEBHOOK_SEC": "hook-secret-xyz"}
CHAT = "-1001234567890"


class Sent:
    """A fake Telegram API: each sendMessage answers with the next message id."""

    def __init__(self) -> None:
        self.bodies: list[dict] = []

    def __call__(self, url: str, body: bytes, headers: dict[str, str]) -> tuple[int, str]:
        self.bodies.append(json.loads(body))
        return 200, json.dumps({"ok": True, "result": {"message_id": 40 + len(self.bodies), "chat": {"id": CHAT}}})


class ThreadCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        telegram_bot.set_config(self.factory, token_env="TG_BOT_TOKEN", chat_id=CHAT,
                                webhook_secret_env="TG_WEBHOOK_SEC", person="Ilkka", persona="it")
        self.p = self.new(title="Orders")
        self.ask = hitl.ask(self.p, text="Is the export ready?", to_persona="developer", person="Pia",
                            persona="product_owner")["id"]
        self.sent = Sent()

    def hook(self, msg: dict) -> dict:
        return telegram_bot.ingest_webhook(self.factory, self.p, {"message": msg}, secret_header=ENV["TG_WEBHOOK_SEC"],
                                           environ=ENV)


class SendTest(ThreadCase):
    def test_FR_ITR1_AC_4_a_send_keeps_its_message_id_with_the_asks_never_the_text(self):
        out = telegram_threads.send_ask(self.factory, self.p, [self.ask], "Please answer", environ=ENV,
                                        post=self.sent)
        self.assertEqual((out["ok"], out["message_id"], out["thread"]), (True, 41, True))
        self.assertTrue(self.sent.bodies[0]["text"].startswith(f"[{self.ask}] Please answer"))
        t = telegram_threads.thread_of(self.factory, CHAT, 41)
        self.assertEqual((t["project"], t["asks"]), (self.p.pid, [self.ask]))
        self.assertNotIn("Please answer", json.dumps(telegram_threads.threads(self.factory)))

    def test_FR_ITR1_AC_4_a_link_for_telegram_goes_through_the_bot_when_it_is_configured(self):
        link = hitl_links.create(self.p, name="Rita Reviewer", persona="developer", asks=[self.ask], person="Pia",
                                 creator_persona="product_owner", channel="telegram")
        row = hitl_send.send_link(self.p, link, "https://cockpit.example.org/r/abc", environ=ENV, tg_post=self.sent)
        self.assertEqual((row["channel"], row["outcome"]), ("telegram", "delivered"))
        self.assertEqual(telegram_threads.thread_of(self.factory, CHAT, 41)["link"], link["id"])
        no_bot = hitl_send.send_link(self.p, link, "https://cockpit.example.org/r/abc", environ={})
        self.assertEqual(no_bot["outcome"], "to copy", "without the bot's token here it is pasted by hand")


class ReplyTest(ThreadCase):
    def test_FR_ITR1_AC_5_a_reply_to_the_bots_message_is_a_proposed_answer_of_its_ask(self):
        telegram_threads.send_ask(self.factory, self.p, [self.ask], "Please answer", environ=ENV, post=self.sent)
        got = self.hook({"text": "Yes, ready", "from": {"username": "rita"}, "chat": {"id": int(CHAT)},
                         "reply_to_message": {"message_id": 41}})
        self.assertEqual(got["asks"], [self.ask])
        rows = telegram_threads.replies(self.p, self.ask)
        self.assertEqual((rows[0]["from"], rows[0]["words"]), ("@rita", "Yes, ready"))
        led = [r["event"]["payload"] for r in self.p.ledger().of_kind("telegram_reply_filed")]
        self.assertTrue(led[-1]["by_reply"])

    def test_FR_ITR1_AC_5_a_message_naming_an_ask_id_links_to_it_and_old_ids_do_not(self):
        agent = asks.create(self.p, to="codex", text="Which branch?", person="Pia", persona="developer")["ask"]["id"]
        got = self.hook({"text": f"{agent}: main", "from": {"username": "dev"}, "chat": {"id": int(CHAT)}})
        self.assertEqual(got["asks"], [agent])
        plain = self.hook({"text": "A-001 looks fine", "from": {"username": "x"}, "chat": {"id": int(CHAT)}})
        self.assertNotIn("asks", plain)
        self.assertIsNone(plain["ask_ref"])
        self.assertTrue(telegram_threads.ASK_ID.fullmatch("HQ-012"))
        self.assertIsNone(telegram_threads.ASK_ID.fullmatch("A-12"))

    def test_FR_ITR1_AC_5_the_webhook_secret_is_still_checked_in_constant_time(self):
        self.assertIn("hmac.compare_digest", inspect.getsource(telegram_bot.ingest_webhook))
        with self.assertRaises(PermissionError):
            telegram_bot.ingest_webhook(self.factory, self.p, {"message": {"text": f"{self.ask} yes"}},
                                        secret_header="wrong", environ=ENV)
        self.assertEqual(telegram_threads.replies(self.p), [])


class AcceptTest(ThreadCase):
    def test_FR_ITR1_AC_6_an_unsigned_reply_answers_nothing_until_a_person_accepts_it_signed(self):
        mid = self.hook({"text": f"{self.ask} yes, ready", "from": {"username": "rita"},
                         "chat": {"id": int(CHAT)}})["message_id"]
        self.assertEqual(hitl.get(self.p, self.ask)["state"], "open", "a Telegram user is not a signed person")
        with self.assertRaises(telegram_threads.ReplyRefused):
            telegram_threads.accept(self.p, mid, person="bot", persona="developer")
        with self.assertRaises(DecisionRefused):
            telegram_threads.accept(self.p, mid, person="Pia", persona="business_owner")   # not the ask's persona
        self.assertEqual(hitl.get(self.p, self.ask)["state"], "open")
        out = telegram_threads.accept(self.p, mid, person="Dana", persona="developer")
        item = hitl.get(self.p, self.ask)
        self.assertEqual(item["state"], "answered")
        given = item["answers"][-1]
        self.assertEqual((given["person"], given["via"], given["comment"]), ("Dana", "telegram",
                                                                             "from @rita via Telegram"))
        self.assertEqual(out["asks"], [self.ask])
        with self.assertRaises(telegram_threads.ReplyRefused):
            telegram_threads.accept(self.p, mid, person="Dana", persona="developer")
        led = [r["event"]["payload"] for r in self.p.ledger().of_kind("telegram_reply_accepted")]
        self.assertEqual((led[-1]["person"], led[-1]["persona"]), ("Dana", "developer"))

    def test_FR_ITR1_AC_6_an_agent_ask_is_answered_via_telegram_once_accepted(self):
        agent = asks.create(self.p, to="codex", text="Which branch?", person="Pia", persona="developer")["ask"]["id"]
        mid = self.hook({"text": f"{agent} main", "from": {"username": "dev"}, "chat": {"id": int(CHAT)}})["message_id"]
        telegram_threads.accept(self.p, mid, person="Pia", persona="developer")
        self.assertEqual(asks.get(self.p, agent)["state"], "answered")

    def test_FR_ITR1_AC_6_ask_rihma_lists_the_replies_and_proposes_the_signed_accept(self):
        out = telegram_chat.answer(self.factory, f"did anyone answer {self.ask} in Telegram?", self.p, "developer")
        self.assertIn("No Telegram reply", out["answer"])
        got = self.hook({"text": f"{self.ask} yes", "from": {"username": "rita"}, "chat": {"id": int(CHAT)}})
        mid = got["message_id"]
        out = telegram_chat.answer(self.factory, f"did anyone answer {self.ask} in Telegram?", self.p, "developer")
        self.assertEqual(out["by"], "rule")
        self.assertIn("@rita", out["answer"])
        prop = out["propose"][0]
        self.assertEqual((prop["args"]["op"], prop["args"]["reply"]), ("accept_telegram_reply", mid))
        self.assertIsNone(telegram_chat.answer(self.factory, "how are the builds?", self.p, "developer"))

    def test_FR_ITR1_AC_6_ask_rihma_reaches_the_telegram_and_risk_rules_through_its_chain(self):
        from kernel.assistant import ask

        self.hook({"text": f"{self.ask} yes", "from": {"username": "rita"}, "chat": {"id": int(CHAT)}})
        out = ask(self.factory, f"did anyone answer {self.ask} in Telegram?", persona="developer",
                  project_id=self.p.pid)
        self.assertEqual(out["propose"][0]["args"]["op"], "accept_telegram_reply")
        out = ask(self.factory, "where are the risks?", persona="developer", project_id=self.p.pid)
        self.assertIn("not been assessed yet", out["answer"])

    def test_FR_ITR1_AC_6_the_ask_row_offers_accept_as_answer(self):
        page = (REPO_ROOT / "cockpit" / "static" / "hitl.js").read_text(encoding="utf-8")
        js = (REPO_ROOT / "cockpit" / "static" / "telegram_replies.js").read_text(encoding="utf-8")
        self.assertIn('from "./telegram_replies.js"', page)
        self.assertIn('"data-control": "telegram_reply_accept"', js)
        self.assertIn("/accept", js)
        self.assertIn('a.kind === "decision"', js)
        self.assertIn("a.options", js)
        self.assertIn("answer: sel.value", js)

    def test_FR_ITR1_AC_6_accept_validates_all_asks_before_mutating_any(self):
        other = hitl.ask(self.p, text="Legal sign-off?", to_persona="compliance", person="Pia",
                         persona="product_owner")["id"]
        mid = self.hook({"text": f"{self.ask} {other} approved", "from": {"username": "rita"},
                         "chat": {"id": int(CHAT)}})["message_id"]
        with self.assertRaises(DecisionRefused):
            telegram_threads.accept(self.p, mid, person="Dana", persona="developer")
        self.assertEqual(hitl.get(self.p, self.ask)["state"], "open", "first ask must stay open when second fails")
        self.assertEqual(hitl.get(self.p, other)["state"], "open")
        self.assertTrue(any(r["id"] == mid for r in telegram_threads.replies(self.p)))

    def test_FR_ITR1_AC_6_decision_ask_validates_option_before_mutating_any_ask(self):
        dec = hitl.ask(self.p, text="Ship now?", kind="decision", options=["Yes", "No"], to_persona="developer",
                       person="Pia", persona="product_owner")["id"]
        mid = self.hook({"text": f"{self.ask} {dec} looks good", "from": {"username": "rita"},
                         "chat": {"id": int(CHAT)}})["message_id"]
        with self.assertRaisesRegex(ValueError, "choose one of"):
            telegram_threads.accept(self.p, mid, person="Dana", persona="developer")
        self.assertEqual(hitl.get(self.p, self.ask)["state"], "open", "first ask must stay open on bad decision")
        self.assertEqual(hitl.get(self.p, dec)["state"], "open")
        out = telegram_threads.accept(self.p, mid, person="Dana", persona="developer", answer="Yes")
        self.assertEqual(sorted(out["asks"]), sorted([self.ask, dec]))
        self.assertEqual(hitl.get(self.p, dec)["answers"][-1]["answer"], "Yes")


class RouteTest(CockpitTestCase):
    def test_FR_ITR1_AC_6_the_accept_route_is_signed(self):
        p = self.factory.new_project("Orders")
        ask = hitl.ask(p, text="Ready?", to_persona="developer", person="Pia", persona="product_owner")["id"]
        got = telegram_threads.on_message(self.factory, p, {"chat": {"id": int(CHAT)}}, "@rita", f"{ask} yes")
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/telegram/replies")
        self.assertEqual([r["id"] for r in out["replies"]], [got["proposal"]])
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/telegram/replies/{got['proposal']}/accept",
                                   {"person": "Dana", "persona": "developer"})
        self.assertEqual(status, 200, out)
        self.assertEqual(hitl.get(p, ask)["state"], "answered")


if __name__ == "__main__":
    unittest.main()
