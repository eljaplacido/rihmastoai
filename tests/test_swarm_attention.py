"""The swarm's attention queue (FR-SWV1-AC-5, M-135): standing rules per project or platform-wide, snoozes and batch
actions, each a named person's, signed and ledgered, and never hiding an agent."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import PERSON, SID, ViewCase, serve, tree  # noqa: E402

from kernel import nudge, swarm_chat, swarm_plus  # noqa: E402
from kernel import swarm_attention as sa  # noqa: E402


class AttentionTest(ViewCase):
    def waiting(self) -> None:
        self.session(self.main, SID, minutes_ago=1)
        self.presence(SID, 1, waiting=True)

    def kinds(self, v: dict) -> list[str]:
        return [s["rule"] for s in v["stuck"]]

    def test_FR_SWV1_AC_5_a_project_rule_quiets_its_kind_and_keeps_the_lane(self):
        self.waiting()
        self.assertIn("waiting_on_you", self.kinds(swarm_plus.view(self.p, "24h")))
        rule = sa.set_rule(self.factory, self.p, kind="waiting_on_you", match="tool:claude-code", person=PERSON,
                           persona="developer", days=7)
        self.assertEqual((rule["id"], rule["scope"]), ("SR-1", "project"))
        self.assertIn("on this project only", rule["said"])
        v = swarm_plus.view(self.p, "24h")
        self.assertNotIn("waiting_on_you", self.kinds(v))
        self.assertEqual(v["quieted"][0]["quieted"]["said"], "quieted by SR-1 on this project only")
        self.assertEqual(v["summary"]["quieted"], 1)
        self.assertTrue(any(r["key"] == "claude-code:1a2b3c4d" for r in v["lanes"]))    # never hidden
        self.assertIn("1 quieted by your rules", v["said"])
        logged = [r["event"] for r in self.p.ledger().records() if r["event"]["kind"] == "swarm_rule_set"]
        self.assertEqual(logged[-1]["payload"]["person"], PERSON)

    def test_FR_SWV1_AC_5_a_platform_rule_holds_on_every_project_and_says_so(self):
        self.waiting()
        rule = sa.set_rule(self.factory, None, kind="waiting_on_you", scope="platform", person=PERSON,
                           persona="developer")
        self.assertEqual(rule["id"], "SR-P1")
        got = sa.rules(self.factory, self.p)
        self.assertEqual([r["id"] for r in got["platform"]], ["SR-P1"])
        self.assertEqual(got["project"], [])
        self.assertIn("1 platform-wide rule (every project)", got["said"])
        self.assertNotIn("waiting_on_you", self.kinds(swarm_plus.view(self.p, "24h")))
        sa.remove_rule(self.factory, None, "SR-P1", person=PERSON, persona="developer")
        self.assertIn("waiting_on_you", self.kinds(swarm_plus.view(self.p, "24h")))

    def test_FR_SWV1_AC_5_a_rule_expires_and_a_context_threshold_quiets_only_below_it(self):
        self.waiting()
        sa.set_rule(self.factory, self.p, kind="waiting_on_you", person=PERSON, persona="developer", days=1)
        self.clock.advance(days=2)
        self.now = self.now.__class__.fromisoformat(self.factory.clock.stamp().replace("Z", "+00:00"))
        self.assertEqual(sa.rules(self.factory, self.p)["project"], [])
        with self.assertRaises(sa.AttentionRefused):
            sa.set_rule(self.factory, self.p, kind="waiting_on_you", threshold=80, person=PERSON, persona="developer")
        with self.assertRaises(sa.AttentionRefused):
            sa.set_rule(self.factory, self.p, kind="context_high", threshold=20, person=PERSON, persona="developer")
        with self.assertRaises(sa.AttentionRefused):
            sa.set_rule(self.factory, self.p, kind="failing", days=365, person=PERSON, persona="developer")

    def test_FR_SWV1_AC_5_a_non_person_or_an_archived_project_changes_nothing(self):
        from kernel.project_archive import archive

        before = tree(self.factory.home)
        for who in ("", "agent", "Gnomon"):
            with self.assertRaises(sa.AttentionRefused):
                sa.set_rule(self.factory, self.p, kind="failing", person=who, persona="developer")
        with self.assertRaises(sa.AttentionRefused):
            sa.set_rule(self.factory, self.p, kind="failing", person=PERSON, persona="nobody")
        self.assertEqual(tree(self.factory.home), before)
        archive(self.factory, self.p.pid, person=PERSON, persona="business_owner", reason="done")
        archived = self.factory.project(self.p.pid)
        snap = tree(self.factory.home)
        with self.assertRaises(sa.AttentionRefused):
            sa.set_rule(self.factory, archived, kind="failing", person=PERSON, persona="developer")
        self.assertEqual(tree(self.factory.home), snap)

    def test_FR_SWV1_AC_5_snooze_and_withdraw_act_on_many_items_signed_once(self):
        self.waiting()
        made = [nudge.create(self.p, to="cursor", text=f"Question {i}", person=PERSON, persona="developer")["id"]
                for i in range(2)]
        got = sa.batch(self.p, "withdraw", made, person=PERSON, persona="developer")
        self.assertEqual(got["withdrawn"], made)
        self.assertEqual({n["state"] for n in nudge.listed(self.p)}, {"withdrawn"})
        nap = sa.batch(self.p, "snooze", ["claude-code:1a2b3c4d"], person=PERSON, persona="developer", hours=4)
        self.assertEqual(nap["snoozed"], ["claude-code:1a2b3c4d"])
        v = swarm_plus.view(self.p, "24h")
        self.assertTrue(v["quieted"][0]["quieted"]["said"].startswith("snoozed until"))
        with self.assertRaises(sa.AttentionRefused):
            sa.batch(self.p, "snooze", ["x"], person=PERSON, persona="developer", hours=200)
        self.assertEqual(sa.batch(self.p, "fix", [], person=PERSON, persona="developer")["projects"], [self.p.pid])

    def test_FR_SWV1_AC_5_batch_fix_filters_to_the_selected_items_tools(self):
        from unittest import mock

        self.session(self.main, SID, minutes_ago=1)
        both = {"claude-code": True, "cursor": True, "codex": False, "opencode": False, "agy": False}
        n_claude = nudge.create(self.p, to="claude-code", text="Check tests", person=PERSON, persona="developer")
        n_cursor = nudge.create(self.p, to="cursor", text="Check lint", person=PERSON, persona="developer")
        self.clock.advance(minutes=30)
        self.now = self.now.__class__.fromisoformat(self.factory.clock.stamp().replace("Z", "+00:00"))
        with mock.patch("kernel.agent_sessions.installed", return_value=both):
            all_fx = sa.batch(self.p, "fix", [], person=PERSON, persona="developer")["fixes"]
            self.assertTrue(any("claude" in f for f in all_fx), all_fx)
            self.assertTrue(any("cursor" in f for f in all_fx), all_fx)
            only_claude = sa.batch(self.p, "fix", [n_claude["id"]], person=PERSON, persona="developer")["fixes"]
            self.assertTrue(only_claude and all("claude" in f for f in only_claude), only_claude)
            only_cursor = sa.batch(self.p, "fix", [n_cursor["id"]], person=PERSON, persona="developer")["fixes"]
            self.assertTrue(only_cursor and all("cursor" in f for f in only_cursor), only_cursor)
            none_fx = sa.batch(self.p, "fix", ["au:nightly"], person=PERSON, persona="developer")["fixes"]
            self.assertEqual(none_fx, [])

    def test_FR_SWV1_AC_5_ask_rihma_proposes_a_rule_with_its_scope_and_reads_the_rules(self):
        self.waiting()
        got = swarm_chat.answer(self.factory, "stop flagging waiting on you for claude on this project for a week",
                                self.p, "developer")
        args = got["propose"][0]["args"]
        self.assertEqual((args["op"], args["kind"], args["match"], args["scope"], args["days"]),
                         ("set_swarm_rule", "waiting_on_you", "tool:claude-code", "project", 7))
        self.assertEqual(args["call"]["path"], f"/api/projects/{self.p.pid}/swarm/rules")
        self.assertIn("on this project only", got["answer"])
        every = swarm_chat.answer(self.factory, "quiet context warnings on every project", self.p, "developer")
        self.assertEqual(every["propose"][0]["args"]["scope"], "platform")
        self.assertIn("platform-wide", every["answer"])
        sa.set_rule(self.factory, self.p, kind="failing", person=PERSON, persona="developer")
        read = swarm_chat.answer(self.factory, "which swarm rules are on?", self.p, "developer")
        self.assertIn("SR-1 (this project)", read["answer"])
        self.assertEqual(read["propose"], [])
        nap = swarm_chat.answer(self.factory, "snooze what needs me", self.p, "developer")
        self.assertEqual((nap["propose"][0]["args"]["op"], nap["propose"][0]["args"]["action"]),
                         ("swarm_batch", "snooze"))
        gone = swarm_chat.answer(self.factory, "remove swarm rule SR-1", self.p, "developer")
        self.assertEqual(gone["propose"][0]["args"]["rule"], "SR-1")

    def test_FR_SWV1_AC_5_routes_sign_the_rule_refuse_a_non_person_and_read_it_back(self):
        call = serve(self)
        pid = self.p.pid
        body = {"kind": "failing", "match": "any", "days": 3}
        self.assertEqual(call("POST", f"/api/projects/{pid}/swarm/rules", body | {"person": ""})[0], 403)
        status, out, _ = call("POST", f"/api/projects/{pid}/swarm/rules",
                              body | {"person": PERSON, "persona": "developer"})
        self.assertEqual((status, out["rule"]["id"]), (201, "SR-1"), out)
        status, got, _ = call("GET", f"/api/projects/{pid}/swarm/rules")
        self.assertEqual([r["id"] for r in got["project"]], ["SR-1"])
        status, out, _ = call("POST", "/api/swarm/rules", {"kind": "context_high", "threshold": 90,
                                                           "person": PERSON, "persona": "developer"})
        self.assertEqual((status, out["rule"]["id"]), (201, "SR-P1"), out)
        self.assertEqual(call("GET", "/api/swarm/rules")[1]["platform"][0]["threshold"], 90)
        status, out, _ = call("POST", f"/api/projects/{pid}/swarm/rules/remove",
                              {"rule": "SR-9", "person": PERSON, "persona": "developer"})
        self.assertEqual(status, 404)
        status, out, _ = call("POST", f"/api/projects/{pid}/swarm/attention",
                              {"action": "snooze", "items": ["x"], "hours": 2, "person": PERSON,
                               "persona": "developer"})
        self.assertEqual((status, out["snoozed"]), (200, ["x"]))
        stored = json.loads(self.p.path(sa.FILE).read_text(encoding="utf-8"))
        self.assertEqual(stored["rules"][0]["by"], PERSON)


if __name__ == "__main__":
    unittest.main()
