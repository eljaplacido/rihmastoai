"""FR-ROL1-AC-4: Ask Rihma answers the role views by rule, from the same records as Priorities and Product.

On a copy of the demo's shipment webhook: "what should I do first?" gives the persona's Do now with why and opens
Priorities; "how are we doing against our goals?" gives each goal's roll-up, what waits on the product owner as next
steps and opens Product; "suggest links" carries a signed ``link_epic`` proposal for a product owner and none for a
developer; "what should I do here?" stays Start here's; proposals write nothing.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from roles_fakes import PO, demo  # noqa: E402

from kernel import assistant  # noqa: E402
from kernel.canon import Canon  # noqa: E402


class RolesChatTest(unittest.TestCase):
    def setUp(self):
        self.factory, self.p, self.served = demo(self, "rihma-roles-chat-")
        self.served.call("POST", f"/api/projects/{self.p.pid}/epics",
                         {"title": "Incoming stock is right", "goal": "Warehouse trusts the stock numbers",
                          "requirements": ["R-1"], **PO})
        self.a = Canon(self.p).add_assumption("Warehouse staff scan every pallet on arrival", "business", due_days=1)

    def ask(self, question: str, persona: str = "product_owner") -> dict:
        return assistant.ask(self.factory, question, persona=persona, project_id=self.p.pid, view="overview",
                             person="Pia Product")

    def test_FR_ROL1_AC_4_what_to_do_first_is_the_persona_s_do_now_with_why(self):
        out = self.ask("What should I do first?")
        self.assertEqual(out["navigate"]["route"], f"#/p/{self.p.pid}/priorities")
        self.assertIn("do these first", out["answer"])
        self.assertIn(self.a["id"], out["answer"])
        self.assertIn("not measured", out["answer"])
        self.assertTrue(any(s["route"] == f"#/p/{self.p.pid}/assumptions" for s in out["steps"]))
        dev = self.ask("eisenhower", persona="developer")
        self.assertEqual(dev["navigate"]["route"], f"#/p/{self.p.pid}/priorities")
        self.assertNotIn(f"do these first: {self.a['id']}", dev["answer"])          # a developer delegates it
        here = self.ask("what should I do here?")
        self.assertNotEqual(here.get("matches"), ["matrix_view"])                   # Start here's, not this

    def test_FR_ROL1_AC_4_against_the_goals_each_goal_rolls_up_and_waits_are_next_steps(self):
        out = self.ask("How are we doing against our goals?")
        self.assertEqual(out["navigate"]["route"], f"#/p/{self.p.pid}/product")
        self.assertIn("Warehouse trusts the stock numbers: 1 verified of 1 criteria", out["answer"])
        self.assertIn("2 requirement(s) serve no goal yet", out["answer"])
        self.assertTrue(any(s["text"].startswith("Accept E-1") for s in out["steps"]))

    def test_FR_ROL1_AC_4_suggest_links_proposes_the_signed_link_for_a_product_owner_only(self):
        out = self.ask("suggest links")
        self.assertIn("R-2 under E-1 (high", out["answer"])
        props = [p for p in out["propose"] if p["args"]["op"] == "link_epic"]
        self.assertTrue(props)
        self.assertEqual(props[0]["args"]["call"]["path"], f"/api/projects/{self.p.pid}/epics/E-1")
        self.assertIn("R-2", props[0]["args"]["call"]["body"]["requirements"])
        one = self.ask("which epic does R-2 belong to?")
        self.assertIn("R-2 under E-1", one["answer"])
        self.assertNotIn("own-s-3", one["answer"])                                  # only the one named
        for said in ("suggest epic links", "suggested epic links", "any suggested epic links?"):
            sug = self.ask(said)
            self.assertEqual(sug["matches"], ["link_suggest_accept"], said)       # the suggestions, not the level
            self.assertIn("R-2 under E-1 (high", sug["answer"], said)
        self.assertNotEqual(self.ask("how strict are epic links?")["matches"], ["link_suggest_accept"])
        dev = self.ask("suggest links", persona="developer")
        self.assertEqual(dev["propose"], [])
        self.assertIn("A business owner or product owner confirms them", dev["answer"])
        canon = [e for e in self.p.read("canon/epics.json", []) if e["id"] == "E-1"][0]
        self.assertEqual(canon["requirements"], ["R-1"])                             # proposals write nothing


if __name__ == "__main__":
    unittest.main()
