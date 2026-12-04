"""FR-ROL1-AC-2: the product owner's view, goals to epics to requirements, rolled up from their criteria.

On a copy of the demo's shipment webhook (R-1..R-3 verified) with its own epics: the project's goal comes first and
an epic's own goal is its own row; each epic and requirement carries its acceptance state; a goal or epic with no
criterion under it is not measured with why, never a count of 0; an epic whose criteria all hold waits on the product
owner to be accepted; the backlog orders what is not verified by priority; a product owner lands on Product.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from roles_fakes import PO, demo  # noqa: E402

from kernel import product_view  # noqa: E402
from kernel.lenses import project_context  # noqa: E402

GOAL = "Warehouse trusts the stock numbers"


class ProductViewTest(unittest.TestCase):
    def setUp(self):
        self.factory, self.p, self.served = demo(self, "rihma-product-")
        self.base = f"/api/projects/{self.p.pid}"
        for body in ({"title": "Incoming stock is right", "goal": GOAL, "requirements": ["R-1"]},
                     {"title": "Alerts", "goal": GOAL}):
            self.assertEqual(self.served.call("POST", f"{self.base}/epics", {**body, **PO})[0], 201)

    def test_FR_ROL1_AC_2_goals_epics_and_requirements_roll_up_and_nothing_measured_is_said(self):
        records = len(self.p.ledger().records())
        status, v = self.served.call("GET", f"{self.base}/product")
        self.assertEqual(status, 200, v)
        own, said = v["goals"][0], v["goals"][1]
        self.assertEqual((own["source"], own["text"], own["written"]), ("canon", "Shipment webhook to the stock system",
                                                                        True))
        self.assertEqual((said["text"], [e["id"] for e in said["epics"]]), (GOAL, ["E-1", "E-2"]))
        self.assertEqual((said["counts"]["verified"], said["total"], said["measured"]), (1, 1, True))
        e1, e2 = said["epics"]
        self.assertEqual([(r["id"], r["state"]) for r in e1["requirements"]], [("R-1", "verified")])
        self.assertEqual((e2["measured"], e2["total"]), (False, 0))
        self.assertIn("no criterion", e2["why"])
        self.assertEqual({e["source"] for e in own["epics"]}, {"own"})              # the project's own epics
        self.assertEqual(sorted(r["id"] for r in v["unlinked"]), ["R-2", "R-3"])
        self.assertEqual(v["roll_up"]["counts"]["verified"], 3)
        self.assertEqual(len(self.p.ledger().records()), records)                    # reading writes nothing

    def test_FR_ROL1_AC_2_what_waits_on_the_product_owner_and_the_backlog_order(self):
        v = product_view.product(self.p)
        kinds = {(w["kind"], w["id"]) for w in v["waits"]}
        self.assertIn(("accept_epic", "E-1"), kinds)                                 # every criterion verified
        self.assertNotIn(("accept_epic", "E-2"), kinds)                              # nothing measured: no accept
        ready = next(w for w in v["waits"] if w["kind"] == "accept_epic")
        self.assertEqual((ready["route"], ready["control"]), (f"#/p/{self.p.pid}/board", "epic_accept"))
        e1 = next(e for g in v["goals"] for e in g["epics"] if e["id"] == "E-1")    # Accept on Product as well
        self.assertEqual((e1["criteria"]["measured"], e1["criteria"]["gaps"], e1["accepted"]), (True, [], None))
        self.assertEqual(v["backlog"], [])                                           # all verified in the demo
        rows = [{"criterion": "R-2-AC-1", "requirement": "R-2", "state": "failing"},
                {"criterion": "R-3-AC-1", "requirement": "R-3", "state": "claimed"},
                {"criterion": "R-1-AC-1", "requirement": "R-1", "state": "verified"}]
        with mock.patch.object(product_view, "evidence_rows", return_value=rows):
            back = product_view.product(self.p)["backlog"]
        self.assertEqual(sorted((b["id"], b["state"]) for b in back), [("R-2", "failing"), ("R-3", "claimed")])
        self.assertEqual([b["rank"] for b in back], [1, 2])
        self.assertTrue(all(b["epic"] is None for b in back))                         # said: under no epic

    def test_FR_ROL1_AC_2_a_product_owner_lands_on_product(self):
        ctx = project_context(self.p, "product_owner")
        self.assertEqual((ctx["lands"], ctx["views"][0]), ("product", "product"))
        self.assertIsNone(project_context(self.p, "business_owner")["lands"])
        self.assertIsNone(project_context(self.p, "product_owner", "delivery")["lands"])   # another lens chosen


if __name__ == "__main__":
    unittest.main()
