"""FR-S2-AC-4: a project's own epics join the one linked work hierarchy, down to tasks, commits and tests.

On a copy of the demo's shipment webhook (R-1..R-3, T-001..T-003 merged) with a saved scan that found its own epic
CHECKOUT in planning/epics.json and items naming it (tests/epic_fakes.py): the epic tree carries the own epics as
``source="own"`` nodes with their file and line, each item resolved to its requirements, tasks (lane, tests) and
commits; an item naming an epic its files never declare makes that epic; the items under no epic are listed. A
business owner or product owner links an own epic to a canon epic or brings it in, signed and recorded as
``epic_linked`` with its source; a developer and a non-person are refused and change nothing; Ask Rihma proposes the
same signed link.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from acc_fakes import WEBHOOK, copy_home, pid_of  # noqa: E402
from epic_fakes import EPICS_FILE, own_scan  # noqa: E402
from test_acc_developer import Served  # noqa: E402

from kernel import assistant  # noqa: E402
from kernel.store import Factory  # noqa: E402

PO = {"person": "Pia Product", "persona": "product_owner"}
DEV = {"person": "Dev Tester", "persona": "developer"}


class OwnEpicsCase(unittest.TestCase):
    def setUp(self):
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is needed to build the demo home")
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-own-epics-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Factory(copy_home(self.tmp))
        self.p = self.factory.project(pid_of(self.factory, WEBHOOK))
        self.served = Served(self, self.factory)
        self.base = f"/api/projects/{self.p.pid}"

    def tree(self) -> dict:
        status, out = self.served.call("GET", f"{self.base}/epics")
        self.assertEqual(status, 200, out)
        return out

    @staticmethod
    def own(tree: dict, code: str) -> dict:
        return next(e for e in tree["epics"] if e.get("source") == "own" and e["code"] == code)


class OwnTreeTest(OwnEpicsCase):
    def test_FR_S2_AC_4_own_epics_are_in_the_tree_down_to_tasks_commits_and_tests_with_their_file_and_line(self):
        never = self.tree()
        self.assertEqual(never["own"]["scanned"], False)
        self.assertIn("not scanned", never["own"]["why"])
        self.assertFalse([e for e in never["epics"] if e.get("source") == "own"])
        own_scan(self.p)
        before = len(self.p.ledger().records())
        tree = self.tree()
        checkout = self.own(tree, "CHECKOUT")
        self.assertEqual((checkout["file"], checkout["line"], checkout["owner"]), (EPICS_FILE, 3, "Olli Owner"))
        self.assertEqual(checkout["counts"], {"items": 2, "done": 1})
        self.assertIsNone(checkout["linked_to"])
        s1 = next(i for i in checkout["items"] if i["code"] == "S-1")
        self.assertEqual((s1["path"], s1["line"], s1["requirements"]), ("planning/stories.json", 4, ["R-1"]))
        [t1] = s1["tasks"]
        self.assertEqual((t1["id"], t1["lane"]), ("T-001", "done"))
        self.assertTrue(t1["tests"] and all(t["result"] == "ok" for t in t1["tests"]), t1)
        self.assertGreater(s1["commits_total"], 0)
        self.assertTrue(all("T-001" in c["subject"] for c in s1["commits"]), s1["commits"])
        s2 = next(i for i in checkout["items"] if i["code"] == "S-2")     # named by its epic's title
        self.assertEqual([t["id"] for t in s2["tasks"]], ["T-002"])
        self.assertEqual([r["id"] for r in checkout["requirements"]], ["R-1", "R-2"])
        alerts = self.own(tree, "Alerts")                                 # an epic only its items name
        self.assertTrue(alerts["named_only"])
        self.assertEqual([i["code"] for i in alerts["items"]], ["S-4"])
        self.assertEqual([i["code"] for i in tree["own"]["loose"]], ["S-3"])
        self.assertEqual(tree["epic_links"]["level"], "advise")           # warn first, on every project
        self.assertEqual(len(self.p.ledger().records()), before)          # reading writes nothing
        said = self.ask("show the epics")["answer"]
        self.assertIn("The project's own files hold 2 epic(s): CHECKOUT (planning/epics.json:3", said)

    def ask(self, question: str, persona: str = "product_owner") -> dict:
        return assistant.ask(self.factory, question, persona=persona, project_id=self.p.pid, view="board",
                             person="Pia Product")


class OwnLinkTest(OwnEpicsCase):
    def test_FR_S2_AC_4_an_own_epic_is_linked_or_brought_in_signed_and_others_are_refused(self):
        own_scan(self.p)
        status, made = self.served.call("POST", f"{self.base}/epics", {"title": "Stock is right",
                                                                      "requirements": ["R-1", "R-2"], **PO})
        self.assertEqual(status, 201, made)
        kept = self.p.path("canon/epics.json").read_text(encoding="utf-8")
        records = len(self.p.ledger().records())
        for who in (DEV, {"person": "kernel", "persona": "product_owner"}):
            status, out = self.served.call("POST", f"{self.base}/epics/own/CHECKOUT/link", {"epic": "E-1", **who})
            self.assertEqual(status, 403, out)
        status, out = self.served.call("POST", f"{self.base}/epics/own/NOPE/link", {"epic": "E-1", **PO})
        self.assertEqual(status, 400, out)
        self.assertEqual((self.p.path("canon/epics.json").read_text(encoding="utf-8"), len(self.p.ledger().records())),
                         (kept, records))
        status, out = self.served.call("POST", f"{self.base}/epics/own/CHECKOUT/link", {"epic": "E-1", **PO})
        self.assertEqual(status, 200, out)
        self.assertEqual((out["epic"]["id"], out["brought_in"], out["source"]["said"]),
                         ("E-1", False, f"{EPICS_FILE}:3"))
        logged = self.p.ledger().of_kind("epic_linked")[-1]["event"]["payload"]
        self.assertEqual((logged["id"], logged["own"], logged["source"], logged["person"], logged["persona"]),
                         ("E-1", "CHECKOUT", f"{EPICS_FILE}:3", "Pia Product", "product_owner"))
        self.assertEqual(OwnTreeTest.own(self.tree(), "CHECKOUT")["linked_to"], "E-1")
        status, out = self.served.call("POST", f"{self.base}/epics/own/alerts/link", PO)     # brought in
        self.assertEqual(status, 200, out)
        self.assertEqual((out["epic"]["id"], out["brought_in"], out["epic"]["source"]["kind"]), ("E-2", True, "own"))
        self.assertEqual(self.p.ledger().of_kind("epic_created")[-1]["event"]["payload"]["id"], "E-2")
        self.assertTrue(self.p.ledger().of_kind("epic_linked")[-1]["event"]["payload"]["brought_in"])
        kept = json.loads(self.p.path("canon/epics.json").read_text(encoding="utf-8"))
        self.assertEqual([o["code"] for o in kept[1]["own"]], ["Alerts"])
        self.assertEqual(OwnTreeTest.own(self.tree(), "Alerts")["linked_to"], "E-2")

    def test_FR_S2_AC_4_a_refused_link_keeps_the_link_there_was_and_a_move_is_one_change(self):
        from kernel import epics as kepics
        from kernel import epics_own

        own_scan(self.p)
        for title in ("Stock is right", "Alerts"):
            self.assertEqual(self.served.call("POST", f"{self.base}/epics", {"title": title, **PO})[0], 201)
        link = f"{self.base}/epics/own/CHECKOUT/link"
        self.assertEqual(self.served.call("POST", link, {"epic": "E-1", **PO})[0], 200)
        kept = self.p.path("canon/epics.json").read_text(encoding="utf-8")
        records = len(self.p.ledger().records())
        status, out = self.served.call("POST", link, {"epic": "E-99", **PO})
        self.assertEqual(status, 400, out)
        self.assertEqual(epics_own.links(self.p), {"CHECKOUT": "E-1"})              # the link there was stays
        with mock.patch.object(kepics, "add", side_effect=kepics.EpicRefused("refused for the test")):
            with self.assertRaises(kepics.EpicRefused):
                epics_own.link_own(self.p, "CHECKOUT", None, **PO)                  # a bring-in refused
        self.assertEqual((self.p.path("canon/epics.json").read_text(encoding="utf-8"), len(self.p.ledger().records())),
                         (kept, records))
        self.assertEqual(self.served.call("POST", link, {"epic": "E-2", **PO})[0], 200)   # moved
        self.assertEqual(epics_own.links(self.p), {"CHECKOUT": "E-2"})
        out = epics_own.link_own(self.p, "CHECKOUT", None, **PO)                  # brought in: E-2 lets go of it
        self.assertEqual(epics_own.links(self.p), {"CHECKOUT": out["epic"]["id"]})
        self.assertEqual(self.p.ledger().of_kind("epic_linked")[-1]["event"]["payload"]["was"], "E-2")

    def test_FR_S2_AC_4_ask_rihma_proposes_the_same_signed_link_of_an_own_epic(self):
        own_scan(self.p)
        self.served.call("POST", f"{self.base}/epics", {"title": "Stock is right", **PO})
        ask = OwnTreeTest.ask
        out = ask(self, "link the own epic CHECKOUT to E-1")
        [prop] = out["propose"]
        self.assertEqual(prop["args"]["op"], "link_own_epic")
        self.assertEqual(prop["args"]["call"], {"method": "POST", "body": {"epic": "E-1"},
                                                "path": f"/api/projects/{self.p.pid}/epics/own/CHECKOUT/link"})
        self.assertIn(f"{EPICS_FILE}:3", out["answer"])
        self.assertEqual(self.p.ledger().of_kind("epic_linked"), [])          # a proposal writes nothing
        brought = ask(self, "bring in the own epic alerts")["propose"][0]["args"]["call"]
        self.assertEqual((brought["path"].rsplit("/", 2)[-2], brought["body"]), ("Alerts", {}))
        self.assertEqual(ask(self, "link the own epic CHECKOUT to E-1", persona="developer")["propose"], [])
        status, done = self.served.call("POST", prop["args"]["call"]["path"], {**prop["args"]["call"]["body"], **PO})
        self.assertEqual(status, 200, done)


if __name__ == "__main__":
    unittest.main()
