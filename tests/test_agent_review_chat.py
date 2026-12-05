"""FR-ARV1-AC-7, FR-ARV2-AC-8: Ask Rihma about agent reviews, by rule and with no model (kernel/agent_review_chat.py):
what it proposes, what it says from the real state, and what it leaves to the other answerers.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import agent_review_fakes as fx  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import agent_review as ar  # noqa: E402
from kernel import agent_review_findings as arf  # noqa: E402
from kernel import machines  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.change import submit, triage  # noqa: E402
from kernel.store import write_json  # noqa: E402

IDA = {"person": "Ida Example", "persona": "business_owner"}
SPEC = {"requirements": [{"id": "FR-2", "statement": "A customer is refunded when an order is cancelled",
                          "provenance": "customer-confirmed", "acceptance": []}]}


class ChatCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = fx.repo_project(self.factory)
        write_json(self.p.path("spec.json"), SPEC)
        machines.add(self.factory, {"name": "build-server", "reach": "ssh", "address": "me@build-server",
                                    "os": "linux", "agents": ["codex"]}, person="Dana Example", persona="developer")

    def ask(self, q, persona="business_owner"):
        return ask(self.factory, q, persona=persona, project_id=self.p.pid, model=None)

    def actions(self, q):
        return [x["action"] for x in self.ask(q).get("propose") or []]


class StartTest(ChatCase):
    def test_FR_ARV1_AC_7_ask_rihma_proposes_a_review_refiles_a_card_and_says_where_reviews_stand(self):
        out = self.ask("have codex on build-server audit the payment flow")
        prop = out["propose"][0]
        self.assertEqual(prop["action"], "agent_review_start")
        self.assertEqual((prop["args"]["to"], prop["args"]["machine"]), ("codex", "build-server"))
        self.assertIn("payment flow", prop["args"]["text"])
        self.assertEqual(self.actions("hand the security audit of the API to codex"), ["agent_review_start"])
        self.assertIn("nowhere", self.ask("have codex on nowhere audit the API")["answer"])
        self.assertEqual(ar.listed(self.p), [])                              # a proposal writes nothing
        card = submit(self.p, persona="business_owner", person="Ida Example", kind_hint="defect",
                      text="Please audit the payment flow for SQL injection")
        triage(self.p, card["id"], model=None)
        out = self.ask(f"{card['id']} is an audit, not a defect")
        self.assertEqual(out["propose"][0]["action"], "agent_review_from_change")
        self.assertEqual(out["propose"][0]["args"]["card"], card["id"])
        self.assertIn("No review or audit", self.ask("where are the agent reviews?")["answer"])
        rid = ar.start(self.p, text="Audit the payment flow", to="codex", **IDA)["review"]["id"]
        ar.copy_brief(self.p, rid, to="codex", **IDA)
        self.clock.advance(days=3)
        said = self.ask("where are the agent reviews?")["answer"]
        self.assertIn("1 handed", said)
        self.assertIn("nothing came back", said)
        # left to their own answerers
        for q, theirs in (("audit this project", "audit"), ("run the optimise audit", "agentops"),
                          ("ask codex on build-server whether main is green", "asks"),
                          ("file a bug: the refund fails", "report")):
            got = self.ask(q)
            self.assertNotIn("agent_reviews", got.get("matches") or [], q)
            self.assertIn(theirs, got.get("matches") or [], (q, got.get("matches")))
        for q in ("mark the review done", "hand T-002 to codex"):
            self.assertNotIn("agent_reviews", self.ask(q).get("matches") or [], q)


class FindingsTest(ChatCase):
    def test_FR_ARV2_AC_8_ask_rihma_reads_the_findings_and_proposes_accept_dismiss_and_the_report(self):
        rid = ar.start(self.p, text="Audit the payment flow", to="codex", **IDA)["review"]["id"]
        self.assertIn("no findings report yet", self.ask(f"what did {rid} find?")["answer"])
        ar.file_report(self.p, rid, fx.REPORT_MD, via="paste", **IDA)
        out = self.ask(f"what did {rid} find?")
        self.assertIn("4 findings: 1 critical, 1 high, 1 medium, 1 low", out["answer"])
        self.assertIn("api/pay/logging.py:12 not found", out["answer"])
        prop = out["propose"][0]
        self.assertEqual((prop["action"], prop["args"]["findings"]), ("agent_review_accept", ["F2", "F1"]))
        out = self.ask(f"accept F1 and F3 of {rid} as a defect on FR-2")
        prop = out["propose"][0]
        self.assertEqual(prop["args"]["findings"], ["F1", "F3"])
        self.assertEqual(prop["args"]["classes"], {"F1": "defect", "F3": "defect"})
        self.assertEqual(prop["args"]["requirements"], {"F1": "FR-2", "F3": "FR-2"})
        out = self.ask(f"dismiss F3 of {rid} because the README is out of scope")
        self.assertEqual(out["propose"][0]["action"], "agent_review_dismiss")
        self.assertEqual(out["propose"][0]["args"]["reason"], "the README is out of scope")
        said = ask(self.factory, f"dismiss F2 of {rid} because we accept it", persona="end_user",
                   project_id=self.p.pid, model=None)
        self.assertEqual(said["propose"], [])
        self.assertIn("critical or high", said["answer"])
        out = self.ask(f"the findings report for {rid}: - [high] Refund swallows errors in api/pay/refund.py:4")
        self.assertEqual(out["propose"][0]["action"], "agent_review_report")
        self.assertIn("1 finding: 1 high", out["answer"])
        pasted = (f"the findings report for {rid}:\n- [HIGH] Refund swallows errors\n  The refund hides a failed payment."
                  "\n  Evidence: api/pay/refund.py:4\n- [low] A typo in the README\n  Evidence: README.md:1\n")
        out = self.ask(pasted)                                         # a multi-line paste keeps its lines
        self.assertIn("2 findings: 1 high, 1 low", out["answer"])
        text = out["propose"][0]["args"]["text"]
        self.assertIn("\n- [low] A typo in the README", text)
        self.assertEqual(len(arf.parse(text)["findings"]), 2)
        out = self.ask(f"file AK-0001's answer as the report of {rid}")
        self.assertEqual(out["propose"][0]["args"], {"review": rid, "from_ask": True})
        self.assertEqual(self.actions(f"withdraw {rid}"), ["agent_review_withdraw"])
        self.assertEqual(ar.get(self.p, rid)["report"]["undecided"], 4)       # nothing was decided by asking


if __name__ == "__main__":
    unittest.main()
