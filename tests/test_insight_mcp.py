"""A coding agent and insights from elsewhere over MCP (FR-INS4-AC-7): it reads what came in, never an unvetted
item's body, and offers one insight, unvetted, signed as the agent for the server's operator; no tool vets."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from insight_import_fixture import InsightCase, strings  # noqa: E402

from kernel import modules  # noqa: E402
from kernel.insight_import import inbox, push, vet  # noqa: E402
from mcp.server import RihmaMCP, tool_list  # noqa: E402


def call(server, name, **arguments):
    return server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": name, "arguments": arguments}})


class McpTest(InsightCase):
    def setUp(self) -> None:
        super().setUp()
        self.add_folder()
        self.server = RihmaMCP(self.factory, person="Dana Developer", persona="developer",
                               lanes_root=self.tmp / "no-lanes")

    def result(self, name, **arguments):
        answer = call(self.server, name, **arguments)
        self.assertFalse(answer["result"]["isError"], answer)
        return answer["result"]["structuredContent"]

    def test_FR_INS4_AC_7_an_agent_reads_without_unvetted_bodies_and_offers_one_unvetted_insight(self):
        names = {t["name"]: t for t in tool_list()}
        self.assertTrue(names["rihma_insights_in"]["annotations"]["readOnlyHint"])
        self.assertFalse(names["rihma_insight_offer"]["annotations"]["readOnlyHint"])
        for word in ("accept", "dismiss", "decide", "vet", "route"):
            self.assertFalse(any(word in n for n in names if n.startswith("rihma_insight")), word)
        got = self.result("rihma_insights_in", pid=self.shop.pid)
        self.assertEqual(got["counts"]["unvetted"], 3)
        self.assertTrue(all(i["state"] == "unvetted" and i["title"] and i["source"] for i in got["items"]))
        self.assertTrue(all("text" not in i for i in got["items"]))
        self.assertNotIn("read from disk on every request", strings(got))
        offer = self.result("rihma_insight_offer", pid=self.shop.pid, title="Index the search",
                            text="Search scans every product; an index would answer at once.", agent="Claude-Code")
        self.assertEqual(offer["state"], "unvetted")
        item = inbox.get(self.shop, offer["item"])
        self.assertEqual((item["state"], item["source"]["agent"], item["source"]["operator"]),
                         ("unvetted", "claude-code", "Dana Developer"))
        logged = self.events(self.shop, "insight_offered")
        self.assertEqual((logged[0]["agent"], logged[0]["operator"]), ("claude-code", "Dana Developer"))

    def test_FR_INS4_AC_7_a_dismissed_body_is_never_returned_to_an_agent_an_accepted_one_is(self):
        from insight_import_fixture import DEV

        first, second = sorted(i["id"] for i in inbox.items(self.shop))[:2]
        vet.dismiss(self.factory, self.shop.pid, [first], reason="not_true", **DEV)
        vet.accept(self.factory, self.shop.pid, [second], **DEV)
        dismissed = self.result("rihma_insights_in", pid=self.shop.pid, state="dismissed")["items"]
        self.assertEqual([(i["id"], "text" in i) for i in dismissed], [(first, False)])
        every = strings(self.result("rihma_insights_in", pid=self.shop.pid))
        self.assertNotIn(inbox.get(self.shop, first)["text"][:60], every)
        accepted = self.result("rihma_insights_in", pid=self.shop.pid, state="accepted")["items"]
        self.assertEqual([(i["id"], i["text"]) for i in accepted], [(second, inbox.get(self.shop, second)["text"])])

    def test_FR_INS4_AC_7_an_offer_to_a_full_inbox_is_refused_with_why(self):
        from kernel.insight_import import record

        with mock.patch.object(record, "KEPT_MAX", 3):
            answer = call(self.server, "rihma_insight_offer", pid=self.shop.pid, title="Full", text="No room left.")
        self.assertTrue(answer["result"]["isError"])
        self.assertIn("vets what is there first", strings(answer))
        self.assertEqual(len(inbox.items(self.shop)), 3)

    def test_FR_INS4_AC_7_an_offer_is_refused_where_the_change_module_is_off_and_past_30_an_hour(self):
        with mock.patch.object(push, "OFFERS_PER_HOUR", 2):
            for n in range(2):
                self.result("rihma_insight_offer", pid=self.shop.pid, title=f"Idea {n}", text=f"An idea number {n}.")
            answer = call(self.server, "rihma_insight_offer", pid=self.shop.pid, title="One more", text="Too many.")
            self.assertTrue(answer["result"]["isError"])
            self.assertIn("in the last hour", strings(answer))
        self.assertEqual(push.OFFERS_PER_HOUR, 30)
        modules.set_modules(self.shop, person="Ilkka IT", persona="it", preset="spec_only")
        answer = call(self.server, "rihma_insight_offer", pid=self.shop.pid, title="Off", text="The module is off.")
        self.assertTrue(answer["result"]["isError"])
        self.assertIn("refused", strings(answer))
        self.assertEqual(self.result("rihma_insights_in", pid=self.shop.pid)["counts"]["unvetted"], 5)


if __name__ == "__main__":
    unittest.main()
