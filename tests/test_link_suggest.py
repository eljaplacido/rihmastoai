"""FR-ROL1-AC-3: suggested links, an epic for each piece of work under no epic, confirmed by a person, signed.

On a copy of the demo's shipment webhook: with no epic there is nothing to suggest (not measured, said why); once
E-1 holds R-1, R-2 (whose task depends on R-1's) is suggested under E-1 with high confidence by shared code, the own
item S-3 by its words with no proposal (its own files are its truth); the suggestion carries the ``link_epic``
proposal, and accepting it on the epic's route (as the Product view's Link does) puts R-2 under E-1, signed; a
developer may not.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from roles_fakes import DEV, PO, demo  # noqa: E402

from kernel import link_suggest  # noqa: E402


class LinkSuggestTest(unittest.TestCase):
    def setUp(self):
        self.factory, self.p, self.served = demo(self, "rihma-links-")
        self.base = f"/api/projects/{self.p.pid}"

    def test_FR_ROL1_AC_3_no_epic_means_nothing_to_suggest_said_as_such(self):
        status, s = self.served.call("GET", f"{self.base}/link-suggestions")
        self.assertEqual((status, s["measured"], s["suggestions"]), (200, False, []))
        self.assertIn("no epic yet", s["why"])

    def test_FR_ROL1_AC_3_by_shared_code_first_then_words_with_confidence_and_why(self):
        self.served.call("POST", f"{self.base}/epics", {"title": "Incoming stock is right", "requirements": ["R-1"],
                                                       **PO})
        s = link_suggest.suggest(self.p)
        by = {x["item"]["id"]: x for x in s["suggestions"]}
        r2 = by["R-2"]
        self.assertEqual((r2["epic"], r2["confidence"]), ("E-1", "high"))
        self.assertIn("R-1", r2["why"])
        self.assertEqual(r2["propose"], {"op": "link_epic", "args": {"epic": "E-1", "requirements": ["R-1", "R-2"]}})
        s3 = by["own-s-3"]
        self.assertEqual((s3["epic"], s3["propose"]), ("E-1", None))
        self.assertIn("incoming", s3["why"])
        self.assertIn("own files", s3["no_op"])
        self.assertEqual(s["suggestions"][0]["item"]["id"], "R-2")                  # the surest first

    def test_FR_ROL1_AC_3_accepting_a_suggestion_links_it_signed_and_a_developer_may_not(self):
        self.served.call("POST", f"{self.base}/epics", {"title": "Incoming stock is right", "requirements": ["R-1"],
                                                       **PO})
        [r2] = [x for x in self.served.call("GET", f"{self.base}/link-suggestions")[1]["suggestions"]
                if x["item"]["id"] == "R-2"]
        args = r2["propose"]["args"]
        status, _ = self.served.call("POST", f"{self.base}/epics/{args['epic']}",
                                     {"requirements": args["requirements"], **DEV})
        self.assertEqual(status, 403)
        status, out = self.served.call("POST", f"{self.base}/epics/{args['epic']}",
                                       {"requirements": args["requirements"], **PO})
        self.assertEqual(status, 200, out)
        after = self.served.call("GET", f"{self.base}/link-suggestions")[1]
        self.assertNotIn("R-2", [x["item"]["id"] for x in after["suggestions"]])
        logged = [r["event"]["payload"] for r in self.p.ledger().records()
                  if r["event"]["kind"].startswith("epic_") and "R-2" in str(r["event"]["payload"])]
        self.assertTrue(logged)
        self.assertEqual(logged[-1].get("person"), "Pia Product")


if __name__ == "__main__":
    unittest.main()
