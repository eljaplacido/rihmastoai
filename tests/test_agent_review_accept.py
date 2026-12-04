"""FR-ARV2 AC-5..8: an agent review's findings accepted into the change loop in one signed act, or dismissed with a
reason, the review settled, and the same through the command line and the MCP tools (kernel/agent_review_accept.py,
kernel/agent_review_cli.py, mcp/agent_review_tools.py).
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import agent_review_fakes as fx  # noqa: E402
import test_asks  # noqa: E402  (a module: its tests are not run from here)
from agent_review_fakes import events  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import agent_review as ar  # noqa: E402
from kernel import agent_review_accept as acc  # noqa: E402
from kernel import asks  # noqa: E402
from kernel.canon import Canon, DecisionRefused  # noqa: E402
from kernel.change import _which_requirement  # noqa: E402
from kernel.modules import ModuleOff  # noqa: E402
from kernel.store import write_json  # noqa: E402
from mcp.server import RihmaMCP  # noqa: E402

IDA = {"person": "Ida Example", "persona": "business_owner"}
DANA = {"person": "Dana Example", "persona": "developer"}
SPEC = {"requirements": [
    {"id": "FR-1", "statement": "A customer pays for an order by card", "provenance": "customer-confirmed",
     "acceptance": []},
    {"id": "FR-2", "statement": "A customer is refunded when an order is cancelled", "provenance": "customer-confirmed",
     "acceptance": []}]}
REPORT = """- [critical] Refund swallows payment errors
  Evidence: api/pay/refund.py:4
  Requirement: FR-2
- [high] Card numbers can reach the log
  Evidence: api/pay/refund.py:3
- [medium] Refund page is slow
  Kind: performance
  Requirement: FR-2
- [low] The README does not say how to run the tests
  Evidence: README.md:1
"""


class AcceptCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = fx.repo_project(self.factory)
        write_json(self.p.path("spec.json"), SPEC)
        self.rid = ar.start(self.p, text="Audit the payment flow", to="codex", **IDA)["review"]["id"]
        self.sha = ar.file_report(self.p, self.rid, REPORT, via="paste", **IDA)["report"][:12]

    def finding(self, fid):
        return next(f for f in ar.get(self.p, self.rid)["report"]["findings"] if f["id"] == fid)

    cli = test_asks.CommandLineTest.run_cli          # the command line, its output and exit code


class AcceptTest(AcceptCase):
    def test_FR_ARV2_AC_5_accepted_findings_become_change_cards_that_follow_the_usual_decisions(self):
        self.assertEqual(self.finding("F1")["proposed"]["class"], "defect")
        out = acc.accept(self.p, self.rid, ["F1", "F2", "F3"], sha=self.sha, **IDA)
        made = {o["finding"]: o for o in out["opened"]}
        canon = Canon(self.p)
        for fid, o in made.items():
            card = canon.get_card(o["card"])
            self.assertEqual(card["payload"]["origin"]["review"], self.rid)
            self.assertEqual(card["payload"]["origin"]["finding"], fid)
            self.assertEqual(card["payload"]["origin"]["report"], self.sha)
            self.assertEqual(card["refs"]["origin"], "agent_review")
        # F1: a defect on FR-2 the person accepted it on: its which-requirement question is answered by that person
        tri = canon.get_card(made["F1"]["card"])["payload"]["triage"]
        qid = tri["needs_requirement"]["question"]
        self.assertEqual(canon.question(qid)["status"], "answered")
        self.assertNotIn(qid, [q["id"] for q in canon.questions("open")])
        took = _which_requirement(self.p, canon, canon.get_card(made["F1"]["card"]), tri)
        self.assertEqual((took["requirements"], took["requirement_from"]), (["FR-2"], "Ida Example"))
        self.assertIsNone(made["F1"]["question"])
        # F2 and F3: a new requirement and a change request wait on a business decision
        self.assertEqual((made["F2"]["class"], made["F2"]["needs_decision"]), ("new_requirement", True))
        self.assertEqual((made["F3"]["class"], made["F3"]["needs_decision"]), ("change_request", True))
        self.assertEqual(ar.suggest(self.p), [])                     # a finding's card is not "filed by mistake"
        accepted = events(self.p, "agent_review_finding_accepted")
        self.assertEqual([a["finding"] for a in accepted], ["F1", "F2", "F3"])
        again = acc.accept(self.p, self.rid, ["F1"], sha=self.sha, **IDA)            # its card is still open
        self.assertEqual(again["opened"], [])
        self.assertEqual(again["skipped"][0]["card"], made["F1"]["card"])
        self.assertIn("still open", again["said"])

    def test_FR_ARV2_AC_5_a_defect_naming_no_requirement_asks_and_a_developer_label_still_needs_a_decision(self):
        out = acc.accept(self.p, self.rid, ["F2"], classes={"F2": "defect"}, sha=self.sha, **IDA)
        o = out["opened"][0]
        self.assertEqual(o["class"], "defect")
        self.assertTrue(o["question"])                                       # FR-DF3: it asks which one it breaks
        self.assertIn(o["question"], [q["id"] for q in Canon(self.p).questions("open")])
        out = acc.accept(self.p, self.rid, ["F4"], classes={"F4": "defect"}, requirements={"F4": "FR-1"},
                         sha=self.sha, **DANA)
        self.assertTrue(out["opened"][0]["needs_decision"])                  # FR-P4: a developer's label
        with self.assertRaises(ar.ReviewConflict):                           # a stale report
            acc.accept(self.p, self.rid, ["F3"], sha="0" * 12, **IDA)
        with self.assertRaises(ValueError):
            acc.accept(self.p, self.rid, ["F9"], sha=self.sha, **IDA)
        with self.assertRaises(ValueError):
            acc.accept(self.p, self.rid, ["F3"], requirements={"F3": "FR-9"}, sha=self.sha, **IDA)
        with mock.patch("kernel.modules.require", side_effect=ModuleOff("the Change loop is off here")), \
                self.assertRaises(ModuleOff):
            acc.accept(self.p, self.rid, ["F3"], sha=self.sha, **IDA)

    def test_FR_ARV2_AC_6_dismissing_needs_a_reason_and_a_high_one_a_persona_that_answers_for_it(self):
        with self.assertRaises(ValueError):
            acc.dismiss(self.p, self.rid, ["F4"], reason="  ", **IDA)
        with self.assertRaises(DecisionRefused):
            acc.dismiss(self.p, self.rid, ["F2"], reason="we accept the risk", person="Eve Example",
                        persona="end_user")
        acc.dismiss(self.p, self.rid, ["F4"], reason="the README is out of scope", person="Eve Example",
                    persona="end_user")
        out = acc.dismiss(self.p, self.rid, ["F2"], reason="the log is scrubbed upstream", **DANA)
        self.assertEqual(out["dismissed"], ["F2"])
        self.assertEqual(self.finding("F2")["decision"]["reason"], "the log is scrubbed upstream")
        gone = events(self.p, "agent_review_finding_dismissed")
        self.assertEqual([g["finding"] for g in gone], ["F4", "F2"])
        self.assertNotIn("scrubbed", json.dumps(self.p.ledger().records()))

    def test_FR_ARV2_AC_7_the_review_is_settled_when_every_finding_is_decided_and_a_newer_report_starts_again(self):
        acc.accept(self.p, self.rid, ["F1", "F3"], sha=self.sha, **IDA)
        self.assertEqual(ar.get(self.p, self.rid)["state"], "reported")
        acc.dismiss(self.p, self.rid, ["F2", "F4"], reason="covered elsewhere", **IDA)
        self.assertEqual(ar.get(self.p, self.rid)["state"], "settled")
        newer = ar.file_report(self.p, self.rid, "- [low] One more typo\n  Evidence: README.md:1\n", via="paste",
                               **IDA)
        self.assertEqual(newer["review"]["state"], "reported")
        self.assertEqual(newer["review"]["reports"], 2)
        self.assertEqual(len(acc.decided(self.p, self.rid, self.sha)), 4)             # the older keeps its own
        self.assertEqual(acc.decided(self.p, self.rid, newer["report"]), {})


class CommandLineAndMcpTest(AcceptCase):
    def test_FR_ARV2_AC_8_the_command_line_shows_accepts_and_dismisses_and_mcp_files_and_lists(self):
        code, out, err = self.cli("agent-review", "show", self.p.pid, self.rid)
        self.assertEqual(code, 0, err)
        self.assertIn("F1 [critical] Refund swallows payment errors -> defect", out)
        self.assertIn("api/pay/refund.py:4: found", out)
        code, out, err = self.cli("agent-review", "accept", self.p.pid, self.rid, "F3", "--as",
                                  "F3=change_request:FR-2",
                                  "--person", "Ida Example", "--persona", "business_owner")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["opened"][0]["class"], "change_request")
        code, out, err = self.cli("agent-review", "dismiss", self.p.pid, self.rid, "F4", "--reason", "out of scope",
                                  "--person", "Ida Example", "--persona", "business_owner")
        self.assertEqual(code, 0, err)
        code, out, err = self.cli("agent-review", "dismiss", self.p.pid, self.rid, "F4", "--reason", "x", "--report",
                                  "000000000000", "--person", "Ida Example", "--persona", "business_owner")
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("rihmasto agent-review dismiss: "), err)
        rid2 = ar.start(self.p, text="Review the API for missing checks", to="codex", **IDA)["review"]["id"]
        server = RihmaMCP(self.factory, person="Dana Example", persona="developer", lanes_root=self.tmp / "no-lanes")
        listed = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "rihma_reviews", "arguments": {"pid": self.p.pid, "to": "codex"}}})["result"]["structuredContent"]
        self.assertEqual({r["id"] for r in listed["reviews"]}, {self.rid, rid2})
        self.assertTrue(all(r["waits_for"] for r in listed["reviews"]))
        got = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "rihma_review_report", "arguments": {"pid": self.p.pid, "review": rid2, "report": fx.REPORT_MD,
                                                         "agent": "codex"}}})["result"]
        self.assertFalse(got["isError"], got)
        self.assertEqual(ar.get(self.p, rid2)["state"], "reported")
        self.assertEqual(asks.get(self.p, ar.get(self.p, rid2)["ask"])["state"], "answered")
        filed = events(self.p, "agent_review_report_filed")[-1]
        self.assertEqual((filed["via"], filed["person"], filed["agent"]), ("mcp", "Dana Example", "codex"))


if __name__ == "__main__":
    unittest.main()
