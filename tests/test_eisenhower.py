"""FR-ROL1-AC-1: what to do first, per persona, as an Eisenhower matrix read from the records.

On a copy of the demo's shipment webhook with its own work list: an assumption due tomorrow is Do now for a product
owner (urgent, and their own kind of work) and Delegate for a developer (urgent only); an own item older than two
weeks becomes urgent; own items with no date and nothing they block are said as not measured with why, never forced
into a quadrant; every item opens the thing itself; the route reads per persona and writes nothing.
"""

import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from roles_fakes import demo  # noqa: E402

from kernel import eisenhower  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.learn import FACTORY_PID  # noqa: E402


def where(m: dict, iid: str) -> str | None:
    for q, items in m["quadrants"].items():
        if any(it["id"] == iid for it in items):
            return q
    return "not_measured" if any(it["id"] == iid for it in m["not_measured"]) else None


class EisenhowerTest(unittest.TestCase):
    def setUp(self):
        self.factory, self.p, self.served = demo(self, "rihma-matrix-")
        self.a = Canon(self.p).add_assumption("Warehouse staff scan every pallet on arrival", "business", due_days=1)

    def test_FR_ROL1_AC_1_an_item_lands_by_its_signals_and_the_persona_s_own_work(self):
        po = eisenhower.matrix(self.p, "product_owner")
        dev = eisenhower.matrix(self.p, "developer")
        self.assertEqual(where(po, self.a["id"]), "do")
        self.assertEqual(where(dev, self.a["id"]), "delegate")
        [item] = [it for it in po["quadrants"]["do"] if it["id"] == self.a["id"]]
        self.assertIn("an assumption is due on", item["why"])
        self.assertIn("product owner's own kind of work", item["why"])
        self.assertEqual(item["route"], f"#/p/{self.p.pid}/assumptions")
        self.assertEqual(po["counts"]["do"], len(po["quadrants"]["do"]))
        for m in (po, dev):
            for items in m["quadrants"].values():
                for it in items:
                    self.assertTrue(it["route"].startswith(f"#/p/{self.p.pid}/"), it)
                    self.assertTrue(it["why"], it)

    def test_FR_ROL1_AC_1_no_date_and_nothing_it_blocks_is_not_measured_and_age_makes_it_urgent(self):
        m = eisenhower.matrix(self.p, "developer")
        for code in ("own-s-2", "own-s-3", "own-s-4"):
            self.assertEqual(where(m, code), "not_measured", code)
        [s3] = [it for it in m["not_measured"] if it["id"] == "own-s-3"]
        self.assertEqual((s3["urgent"], s3["quadrant"]), (None, None))
        self.assertIn("its urgency cannot be read", s3["why"])
        self.assertNotIn("own-s-1", [it["id"] for it in m["not_measured"]])        # done work is not open
        scan = self.p.path("scans", "SCAN-0001.json")
        doc = json.loads(scan.read_text(encoding="utf-8"))
        old = (self.factory.clock.now() - dt.timedelta(days=40)).isoformat()
        doc["cards"][2]["at"] = old
        scan.write_text(json.dumps(doc), encoding="utf-8")
        again = eisenhower.matrix(self.p, "developer")
        self.assertEqual(where(again, "own-s-3"), "do")                              # urgent by age, own kind
        self.assertEqual(where(eisenhower.matrix(self.p, "compliance"), "own-s-3"), "delegate")

    def test_FR_ROL1_AC_1_the_route_reads_per_persona_and_writes_nothing(self):
        records = len(self.p.ledger().records())
        status, po = self.served.call("GET", f"/api/projects/{self.p.pid}/matrix?persona=product_owner")
        self.assertEqual(status, 200, po)
        status, dev = self.served.call("GET", f"/api/projects/{self.p.pid}/matrix?persona=developer")
        self.assertEqual((status, dev["persona"]), (200, "developer"))
        self.assertEqual((where(po, self.a["id"]), where(dev, self.a["id"])), ("do", "delegate"))
        self.assertEqual(set(po["words"].values()), {"Do now", "Schedule", "Delegate", "Drop"})
        self.assertEqual(len(self.p.ledger().records()), records)
        status, none = self.served.call("GET", f"/api/projects/{FACTORY_PID}/matrix?persona=developer")
        self.assertEqual((status, none["measured"]), (200, False))


if __name__ == "__main__":
    unittest.main()
