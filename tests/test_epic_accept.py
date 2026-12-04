"""FR-S2-AC-6: an epic is accepted by its owner, only when its criteria hold or with the gaps said and recorded.

On a copy of the demo's shipment webhook (R-1..R-3 verified at the gate): only a person as a product owner or business
owner accepts; an epic with every criterion verified is accepted with its counts; one with nothing measured is refused
unless the person says why (accepted with gaps, recorded); ``epic_accepted`` carries the counts; Reopen undoes it
(``epic_reopened``) with the acceptance kept in its history; the tree counts each epic's criteria; Ask Rihma says the
gaps and proposes the same signed accept.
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
from test_acc_developer import Served  # noqa: E402

from kernel import assistant  # noqa: E402
from kernel.store import Factory  # noqa: E402

PO = {"person": "Pia Product", "persona": "product_owner"}
BO = {"person": "Olli Owner", "persona": "business_owner"}


class EpicAcceptTest(unittest.TestCase):
    def setUp(self):
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is needed to build the demo home")
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-epic-accept-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Factory(copy_home(self.tmp))
        self.p = self.factory.project(pid_of(self.factory, WEBHOOK))
        self.served = Served(self, self.factory)
        self.base = f"/api/projects/{self.p.pid}"
        for body in ({"title": "Incoming stock is right", "requirements": ["R-1", "R-2"]}, {"title": "Alerts"}):
            self.assertEqual(self.served.call("POST", f"{self.base}/epics", {**body, **PO})[0], 201)

    def kept(self) -> list:
        return json.loads(self.p.path("canon/epics.json").read_text(encoding="utf-8"))

    def test_FR_S2_AC_6_only_a_product_owner_or_business_owner_accepts_and_the_counts_are_recorded(self):
        tree = self.served.call("GET", f"{self.base}/epics")[1]
        e1, e2 = tree["epics"]
        self.assertEqual((e1["criteria"]["counts"]["verified"], e1["criteria"]["measured"]), (2, True))
        self.assertEqual(e2["criteria"]["measured"], False)                    # not measured, never a zero to read
        before = (self.kept(), len(self.p.ledger().records()))
        for who in ({"person": "Dev Tester", "persona": "developer"}, {"person": "kernel", "persona": "product_owner"},
                    {"person": "Ida Ops", "persona": "operations"}):
            status, out = self.served.call("POST", f"{self.base}/epics/E-1/accept", who)
            self.assertEqual(status, 403, out)
        self.assertEqual((self.kept(), len(self.p.ledger().records())), before)
        status, out = self.served.call("POST", f"{self.base}/epics/E-1/accept", BO)
        self.assertEqual(status, 200, out)
        self.assertEqual((out["epic"]["state"], out["with_gaps"]), ("accepted", False))
        logged = self.p.ledger().of_kind("epic_accepted")[-1]["event"]["payload"]
        self.assertEqual((logged["id"], logged["counts"]["verified"], logged["person"], logged["persona"]),
                         ("E-1", 2, "Olli Owner", "business_owner"))
        status, out = self.served.call("POST", f"{self.base}/epics/E-1/accept", PO)
        self.assertEqual(status, 400, out)                                     # already accepted
        self.assertIn("reopen it first", out["error"])

    def test_FR_S2_AC_6_refused_on_a_gap_unless_a_reason_is_given_and_reopen_undoes_it(self):
        records = len(self.p.ledger().records())
        status, out = self.served.call("POST", f"{self.base}/epics/E-2/accept", PO)
        self.assertEqual(status, 400, out)
        self.assertIn("no criterion yet", out["error"])
        self.assertIn("accept it with gaps by saying why", out["error"])
        self.assertEqual((self.kept()[1]["state"], len(self.p.ledger().records())), ("open", records))
        status, out = self.served.call("POST", f"{self.base}/epics/E-2/accept",
                                       {"reason": "the warehouse signed it off on paper", **PO})
        self.assertEqual(status, 200, out)
        self.assertTrue(out["with_gaps"])
        accepted = self.kept()[1]["accepted"]
        self.assertEqual((accepted["with_gaps"], accepted["reason"]), (True, "the warehouse signed it off on paper"))
        logged = self.p.ledger().of_kind("epic_accepted")[-1]["event"]["payload"]
        self.assertEqual((logged["with_gaps"], logged["reason"]), (True, "the warehouse signed it off on paper"))
        status, _ = self.served.call("POST", f"{self.base}/epics/E-2/reopen", {"person": "Dev Tester",
                                                                               "persona": "developer"})
        self.assertEqual(status, 403)
        status, out = self.served.call("POST", f"{self.base}/epics/E-2/reopen", {"reason": "alerts changed", **PO})
        self.assertEqual(status, 200, out)
        kept = self.kept()[1]
        self.assertEqual((kept["state"], "accepted" in kept, kept["history"][0]["reason"]),
                         ("open", False, "the warehouse signed it off on paper"))
        self.assertEqual(self.p.ledger().of_kind("epic_reopened")[-1]["event"]["payload"]["reason"], "alerts changed")
        status, out = self.served.call("POST", f"{self.base}/epics/E-2/reopen", PO)
        self.assertEqual(status, 400, out)

    def test_FR_S2_AC_6_ask_rihma_says_the_gaps_and_proposes_the_same_signed_accept(self):
        def ask(question: str, persona: str = "product_owner") -> dict:
            return assistant.ask(self.factory, question, persona=persona, project_id=self.p.pid, view="board",
                                 person="Pia Product")

        gaps = ask("accept E-2")
        self.assertEqual(gaps["propose"], [])
        self.assertIn("nothing measured yet", gaps["answer"])
        self.assertIn("accept E-2 with gaps because", gaps["answer"])
        [prop] = ask("accept E-2 with gaps because the warehouse signed it off")["propose"]
        self.assertEqual((prop["args"]["op"], prop["args"]["call"]["path"], prop["args"]["call"]["body"]),
                         ("accept_epic", f"/api/projects/{self.p.pid}/epics/E-2/accept",
                          {"reason": "the warehouse signed it off"}))
        [clean] = ask("accept E-1")["propose"]
        self.assertEqual(clean["args"]["call"]["body"], {})
        self.assertIn("2 verified", ask("accept E-1")["answer"])
        self.assertEqual(ask("accept E-1", persona="developer")["propose"], [])
        self.assertEqual(self.p.ledger().of_kind("epic_accepted"), [])        # proposals write nothing
        status, _ = self.served.call("POST", clean["args"]["call"]["path"], {**clean["args"]["call"]["body"], **PO})
        self.assertEqual(status, 200)
        [back] = ask("reopen E-1")["propose"]
        self.assertEqual(back["args"]["op"], "reopen_epic")

    def test_FR_S2_AC_6_a_card_or_embed_named_e_nnn_is_not_taken_for_an_epic(self):
        def ask(question: str) -> dict:
            return assistant.ask(self.factory, question, persona="product_owner", project_id=self.p.pid,
                                 view="inbox", person="Pia Product")

        for q in ("accept C-0002 [embed E-001] A warehouse user asks", "accept the request from embed E-001",
                  "accept E-9", "reopen E-001"):
            out = ask(q)
            self.assertNotIn("epics", out.get("matches") or [], (q, out))
            self.assertNotIn("no epic", out["answer"], q)
        card = ask("accept C-0002 [embed E-001] A warehouse user asks")
        self.assertIn("C-0002", card["answer"] + str(card["propose"]))          # the card's decision, not an epic
        self.assertEqual(ask("accept E-2")["matches"], ["epics"])                # a real epic is still answered


if __name__ == "__main__":
    unittest.main()
