"""FR-NOT1: the first notification channel (kernel/notify_setup.py, cockpit/notify_routes.py, kernel/notify_chat.py).

AC-1: with no channel, what would alert a person and cannot is said (a suggestion that only logs a square signal, an
automation set that way, an adopted project's watch waiting) and Start here prompts IT and operations, only then.
AC-2: IT adds a channel from the cockpit or Ask Rihma, signed and recorded; a Teams or Slack address only by the name
of its variable, a webhook https only; this project only or every project; nothing secret kept or said.
AC-3: a test notice says delivered, failed or not configured; the signal fall-backs switch to notify the channel,
each signed through the automations' edit path. Every project, person and address is made up.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from integration_fakes import Receiver  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import adopt_watch, assistant, automation_suggest, notify_setup, relay  # noqa: E402
from kernel import automations as au  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.next_step import next_step  # noqa: E402

TOKEN = "hook-token-" + "zx81-canary"          # what a Teams address would carry: never stored, never said


def home_text(factory) -> str:
    return "".join(p.read_text(encoding="utf-8", errors="replace") for p in Path(factory.home).rglob("*")
                   if p.is_file() and p.suffix in (".json", ".jsonl"))


class NotifyCase(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Shop")
        self.rx = Receiver()
        self.addCleanup(self.rx.close)

    def fallback(self) -> dict:
        """first_build is offered with no channel: it would only log a square signal; set it up as one."""
        return automation_suggest.accept(self.factory, self.p.pid, "first_build", person="Aino Example",
                                         persona="product_owner")["automation"]

    def teams(self, **kw) -> dict:
        return notify_setup.add(self.factory, sink="teams", url_env="TEAMS_URL", person="Ilkka Example",
                                persona="it", **kw)


class WaitingTest(NotifyCase):
    def test_FR_NOT1_AC_1_with_no_channel_what_would_alert_is_said_and_start_here_prompts_it_and_operations(self):
        offered = {s["id"]: s for s in automation_suggest.scan(self.factory, self.p.pid)["suggestions"]}
        self.assertIn("channel", offered["first_build"]["needs"])
        self.assertIn("only logs a signal on the Square", offered["first_build"]["reason"])
        self.assertEqual(offered["first_build"]["draft"]["action"], {"kind": "signal",
                                                                     "text": "{project}: the first build passed the gate"})
        st = notify_setup.state(self.factory, self.p, persona="it")
        self.assertFalse(st["has_channel"])
        self.assertEqual([w["kind"] for w in st["waiting"]], ["suggestion"])
        self.assertEqual([x for x in next_step(self.p)["actions"] if x["id"] == "notify_setup"], [])   # only offered
        a = self.fallback()
        self.p.write(adopt_watch.FILE, {"parts": [{"label": "failed checks -> notify: waits for a notification "
                                                            "channel (IT adds one in Settings > Integrations)"}]})
        st = notify_setup.state(self.factory, self.p, persona="developer")
        self.assertEqual(sorted(w["kind"] for w in st["waiting"]), ["automation", "watch"])
        self.assertEqual(st["switchable"][0]["id"], a["id"])
        self.assertIn("IT adds one", st["said"])
        self.assertIs(st["may_add"], False)
        step = [x for x in next_step(self.p)["actions"] if x["id"] == "notify_setup"]
        self.assertEqual(len(step), 1)
        self.assertEqual((step[0]["personas"], step[0]["control"]), (["it", "operations"], "notify_setup"))
        self.assertIn("Set up your first notification channel", step[0]["label"])
        other = self.new(title="Quiet")             # nothing waits there: no step
        au.remove(self.factory, a["id"], person="Aino Example", persona="product_owner")
        other.write(adopt_watch.FILE, {"parts": []})
        with mock.patch.object(notify_setup, "waiting", return_value=[]):
            self.assertEqual([x for x in next_step(other)["actions"] if x["id"] == "notify_setup"], [])
        self.teams()                                # a channel exists: no step anywhere
        self.assertEqual([x for x in next_step(self.p)["actions"] if x["id"] == "notify_setup"], [])

    def test_FR_NOT1_AC_1_ask_rihma_says_why_nobody_was_told_from_the_records(self):
        self.fallback()
        out = assistant.ask(self.factory, "Why wasn't I alerted when the check failed?", persona="it",
                            project_id=self.p.pid)
        self.assertEqual(out["by"], "rule")
        self.assertIn("no notification channel exists", out["answer"])
        self.assertIn("1 alert(s) go to the Square", out["answer"])
        act = [p for p in out["propose"] if p["action"] == "act"]
        self.assertEqual(act[0]["args"]["op"], "add_channel")
        self.assertEqual(act[0]["args"]["call"]["path"], "/api/notify/channels")
        out = assistant.ask(self.factory, "why was nobody told?", persona="developer", project_id=self.p.pid)
        self.assertFalse([p for p in out["propose"] if p["action"] == "act"])
        self.assertIn("IT adds", " ".join(p.get("why", "") for p in out["propose"]))


class AddTest(NotifyCase):
    def test_FR_NOT1_AC_2_it_adds_a_channel_by_its_variable_name_only_and_says_if_it_is_unset(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TEAMS_URL", None)
            out = self.teams()
        self.assertEqual(out["missing"], ["TEAMS_URL"])
        self.assertIn("TEAMS_URL is not set here", out["said"])
        self.assertEqual((out["channel"]["scope"], out["channel"]["variable"]), ("every project", "TEAMS_URL"))
        self.assertEqual(self.factory.project("_factory").ledger().records()[-1]["event"]["kind"], "relay_subscribed")
        with self.assertRaisesRegex(ValueError, "holds its own secret"):
            notify_setup.add(self.factory, sink="slack", url="https://hooks.example.org/" + TOKEN,
                             person="Ilkka Example", persona="it")
        with self.assertRaisesRegex(ValueError, "https"):
            notify_setup.add(self.factory, sink="webhook", url="http://hooks.example.org/in", secret_env="WH_SECRET",
                             person="Ilkka Example", persona="it")
        with self.assertRaises(DecisionRefused):
            notify_setup.add(self.factory, sink="teams", url_env="TEAMS_URL", person="Dev Example",
                             persona="developer")
        own = notify_setup.add(self.factory, sink="slack", url_env="SLACK_URL", projects=[self.p.pid],
                               person="Ilkka Example", persona="it")
        self.assertEqual(own["channel"]["scope"], "this project only")
        self.assertEqual(automation_suggest.subscription_for(self.factory, self.p.pid), own["channel"]["id"])
        self.assertNotIn(TOKEN, home_text(self.factory))

    def test_FR_NOT1_AC_2_the_route_and_ask_rihma_add_it_signed_by_it_and_refuse_others(self):
        status, out, _ = self.call("POST", "/api/notify/channels", {"sink": "teams", "url_env": "TEAMS_URL",
                                                                    "project": self.p.pid, "person": "Dev Example",
                                                                    "persona": "developer"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", "/api/notify/channels", {"sink": "teams", "url": "https://x.example/" + TOKEN,
                                                                    "person": "Ilkka Example", "persona": "it"})
        self.assertEqual(status, 400, out)
        self.assertNotIn(TOKEN, json.dumps(out))
        status, out, _ = self.call("POST", "/api/notify/channels", {"sink": "teams", "url_env": "TEAMS_URL",
                                                                    "project": self.p.pid, "person": "Ilkka Example",
                                                                    "persona": "it"})
        self.assertEqual(status, 201, out)
        self.assertEqual(out["channel"]["scope"], "this project only")
        status, got, _ = self.call("GET", f"/api/notify/setup?project={self.p.pid}&persona=it")
        self.assertEqual((status, got["has_channel"], got["may_add"]), (200, True, True))
        ask = assistant.ask(self.factory, "add a Slack channel for this project", persona="it", project_id=self.p.pid)
        act = next(p for p in ask["propose"] if p["action"] == "act")
        self.assertEqual((act["args"]["op"], act["args"]["url_env"], act["args"]["projects"]),
                         ("add_channel", "SLACK_URL", [self.p.pid]))
        self.assertIn("this project only", ask["answer"])
        body = dict(act["args"]["call"]["body"], person="Ilkka Example", persona="it")
        status, out, _ = self.call(act["args"]["call"]["method"], act["args"]["call"]["path"], body)
        self.assertEqual((status, out["channel"]["sink"]), (201, "slack"), out)
        ask = assistant.ask(self.factory, "send failure alerts to Slack", persona="operations", project_id=self.p.pid)
        self.assertFalse([p for p in ask["propose"] if p["action"] == "act"])


class TestAndSwitchTest(NotifyCase):
    def test_FR_NOT1_AC_3_a_test_notice_says_delivered_failed_or_not_configured_and_keeps_no_address(self):
        sub = self.teams()["channel"]["id"]
        url = self.rx.base + "/in/" + TOKEN
        out = notify_setup.test(self.factory, sub, person="Ilkka Example", persona="it", environ={})
        self.assertEqual(out["outcome"], "not configured")
        out = notify_setup.test(self.factory, sub, person="Ilkka Example", persona="it", environ={"TEAMS_URL": url})
        self.assertEqual(out["outcome"], "delivered", out)
        self.assertEqual(len(self.rx.at("/in/" + TOKEN)), 1)
        self.rx.status = 500
        out = notify_setup.test(self.factory, sub, person="Ilkka Example", persona="it", environ={"TEAMS_URL": url})
        self.assertEqual((out["outcome"], out["error"]), ("failed", "HTTP 500"))
        rows = [r for r in relay.deliveries(self.factory) if r["kind"] == "channel_test"]
        self.assertEqual([r["outcome"] for r in rows], ["not configured", "delivered", "failed"])
        self.assertEqual(notify_setup.channels(self.factory)[0]["last_test"]["outcome"], "failed")
        self.assertNotIn(TOKEN, home_text(self.factory))
        with self.assertRaises(DecisionRefused):
            notify_setup.test(self.factory, sub, person="Dev Example", persona="developer")
        with self.assertRaises(KeyError):
            notify_setup.test(self.factory, "SUB-999", person="Ilkka Example", persona="it")

    def test_FR_NOT1_AC_3_the_route_tests_and_switches_the_signal_fallbacks_signed(self):
        a = self.fallback()
        with self.assertRaisesRegex(ValueError, "add a notification channel first"):
            notify_setup.switch(self.factory, None, person="Ilkka Example", persona="it")
        sub = self.teams()["channel"]["id"]
        with mock.patch.dict(os.environ, {"TEAMS_URL": self.rx.base + "/in/" + TOKEN}):
            status, out, _ = self.call("POST", f"/api/notify/channels/{sub}/test",
                                       {"person": "Ilkka Example", "persona": "it"})
        self.assertEqual((status, out["outcome"]), (200, "delivered"), out)
        self.assertNotIn(TOKEN, json.dumps(out))
        ask = assistant.ask(self.factory, "switch the automations to the channel", persona="it", project_id=self.p.pid)
        act = next(p for p in ask["propose"] if p["action"] == "act")
        self.assertEqual((act["args"]["op"], act["args"]["automations"]), ("switch_to_channel", [a["id"]]))
        status, out, _ = self.call("POST", "/api/notify/switch", {"automations": [a["id"]], "person": "Ilkka Example",
                                                                  "persona": "it"})
        self.assertEqual((status, [s["id"] for s in out["switched"]]), (200, [a["id"]]), out)
        now = au.get(self.factory, a["id"])
        self.assertEqual((now["action"]["kind"], now["action"]["subscription"], now["owner"]["person"]),
                         ("notify", sub, "Ilkka Example"))
        self.assertEqual(notify_setup.fallbacks(self.factory), [])
        kinds = [r["event"]["kind"] for r in self.factory.project("_factory").ledger().records()]
        self.assertIn("relay_tested", kinds)
        self.assertIn("notify_switched", kinds)
        ask = assistant.ask(self.factory, "test the channel", persona="it", project_id=self.p.pid)
        act = next(p for p in ask["propose"] if p["action"] == "act")
        self.assertEqual(act["args"]["call"]["path"], f"/api/notify/channels/{sub}/test")

    def test_FR_NOT1_AC_2_AC_3_project_scoped_channel_scoping_in_next_actions_add_and_switch(self):
        other = self.new(title="Other")
        a1 = self.fallback()
        a2 = automation_suggest.accept(self.factory, other.pid, "first_build", person="Aino Example",
                                       persona="product_owner")["automation"]
        wide = au.add(self.factory, {"name": "Factory fallback", "trigger": {"kind": "event", "types": ["check_ran"]},
                                     "action": {"kind": "signal", "text": "{project}: alert"},
                                     "scope": {"kind": "factory"}},
                      person="Aino Example", persona="product_owner", origin={"via": "suggestion", "ref": "wide"})
        multi = au.add(self.factory, {"name": "Two projects fallback",
                                      "trigger": {"kind": "event", "types": ["check_ran"]},
                                      "action": {"kind": "signal", "text": "{project}: alert"},
                                      "scope": {"kind": "projects", "projects": [self.p.pid, other.pid]}},
                       person="Aino Example", persona="product_owner", origin={"via": "suggestion", "ref": "multi"})
        added = notify_setup.add(self.factory, sink="slack", url_env="SLACK_URL", projects=[self.p.pid],
                                 person="Ilkka Example", persona="it")
        self.assertEqual([f["id"] for f in added["switchable"]], [a1["id"]])
        self.assertEqual([x for x in next_step(self.p)["actions"] if x["id"] == "notify_setup"], [])
        self.assertEqual(len([x for x in next_step(other)["actions"] if x["id"] == "notify_setup"]), 1)
        sw = notify_setup.switch(self.factory, [a1["id"], a2["id"], wide["id"], multi["id"]],
                                 person="Ilkka Example", persona="it")
        self.assertEqual([s["id"] for s in sw["switched"]], [a1["id"]])
        self.assertEqual(sorted(r["id"] for r in sw["refused"]), sorted([a2["id"], wide["id"], multi["id"]]))
        plat = self.teams()["channel"]["id"]
        sw2 = notify_setup.switch(self.factory, [a2["id"], wide["id"], multi["id"]],
                                  person="Ilkka Example", persona="it")
        self.assertEqual(sorted(s["id"] for s in sw2["switched"]), sorted([a2["id"], wide["id"], multi["id"]]))
        self.assertTrue(all(s["subscription"] == plat for s in sw2["switched"]))

    def test_FR_NOT1_AC_1_AC_2_AC_3_ui_mounts_settings_card_suggestions_hitl_and_review(self):
        static = Path(__file__).resolve().parent.parent / "cockpit" / "static"
        ntf = (static / "notify_setup.js").read_text(encoding="utf-8")
        self.assertIn("export function notifyChannelsCard", ntf)
        self.assertIn("export function notifyAction", ntf)
        self.assertIn("notifyChannelsCard", (static / "screens.js").read_text(encoding="utf-8"))
        setup_js = (static / "setup.js").read_text(encoding="utf-8")
        self.assertIn("needs a channel", setup_js)
        self.assertIn("notifyAction", setup_js)
        hitl_js = (static / "hitl.js").read_text(encoding="utf-8")
        self.assertNotIn("rihmasto relay subscribe", hitl_js)
        self.assertIn("notifyAction", hitl_js)
        self.assertIn("notifyAction", (static / "review.js").read_text(encoding="utf-8"))
