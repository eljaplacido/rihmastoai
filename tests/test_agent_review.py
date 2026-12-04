"""FR-ARV1: an agent review or audit is its own kind of work (kernel/agent_review.py), through the kernel, the real
cockpit server on a temp factory, the command line and the hand-off brief.

The machines are invented ("build-server"); nothing connects anywhere. The project's repository is a temp git
repository (tests/agent_review_fakes.py).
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
from test_agent_bridge import tree  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import agent_bridge as bridge  # noqa: E402
from kernel import agent_review as ar  # noqa: E402
from kernel import asks, handoff_state, machines  # noqa: E402
from kernel.canon import Canon, DecisionRefused  # noqa: E402
from kernel.change import submit, triage  # noqa: E402
from kernel.store import write_json  # noqa: E402

IDA = {"person": "Ida Example", "persona": "business_owner"}
DANA = {"person": "Dana Example", "persona": "developer"}
WHO = ("--person", "Ida Example", "--persona", "business_owner")
SPEC = {"requirements": [
    {"id": "FR-1", "statement": "A customer pays for an order by card", "provenance": "customer-confirmed",
     "acceptance": []},
    {"id": "FR-2", "statement": "A customer is refunded when an order is cancelled", "provenance": "customer-confirmed",
     "acceptance": []}]}


class ReviewCase(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = fx.repo_project(self.factory)
        write_json(self.p.path("spec.json"), SPEC)
        machines.add(self.factory, {"name": "build-server", "reach": "ssh", "address": "me@build-server",
                                    "os": "linux", "agents": ["codex"]}, **DANA)

    def start(self, text="Audit the payment flow for refund errors", **extra):
        return ar.start(self.p, text=text, to="codex", machine="build-server", **IDA, **extra)["review"]

    cli = test_asks.CommandLineTest.run_cli          # the command line, its output and exit code
    raw_post = test_asks.AsksTestCase.raw_post       # the reply link's own /x/ calls, outside the session

    def audit_card(self):
        """A business owner's audit request filed as a defect by mistake, triaged: it asks which requirement."""
        card = submit(self.p, persona="business_owner", person="Ida Example", kind_hint="defect",
                      text="Please audit the payment flow for SQL injection")
        tri = triage(self.p, card["id"], model=None)
        return card["id"], tri


class StartTest(ReviewCase):
    def test_FR_ARV1_AC_1_a_review_is_started_signed_as_an_ask_and_opens_no_card(self):
        spec_before = self.p.path("spec.json").read_bytes()
        r = self.start(requirements=["FR-2"])
        self.assertEqual((r["id"], r["to"], r["machine"], r["requirements"]), ("RW-0001", "codex", "build-server",
                                                                              ["FR-2"]))
        self.assertEqual(r["state"], "asked")
        ask = asks.get(self.p, r["ask"])
        self.assertEqual((ask["to"], ask["machine"]), ("codex", "build-server"))
        self.assertEqual(ask["source"], {"kind": "agent_review", "review": "RW-0001"})
        started = events(self.p, "agent_review_started")
        self.assertEqual(len(started), 1)
        self.assertEqual(started[0]["review"], "RW-0001")
        self.assertNotIn("payment", json.dumps(started[0]))                      # ids only, never its words
        self.assertEqual(Canon(self.p).cards(kind="change"), [])
        self.assertEqual(Canon(self.p).questions(), [])
        self.assertEqual(self.p.path("spec.json").read_bytes(), spec_before)
        for bad, why in (({"text": "", "to": "codex"}, "say"), ({"text": "x", "to": "codex", "machine": "nowhere"},
                                                                "nowhere"),
                         ({"text": "x", "to": "codex", "requirements": ["FR-9"]}, "FR-9")):
            with self.assertRaises(ValueError) as caught:
                ar.start(self.p, **bad, **IDA)
            self.assertIn(why, str(caught.exception).lower() if why == "say" else str(caught.exception))
        with self.assertRaises((ValueError, DecisionRefused)):
            ar.start(self.p, text="Audit it", to="codex", person="", persona="business_owner")
        self.assertEqual(len(ar.listed(self.p)), 1)

    def test_FR_ARV1_AC_2_the_brief_has_the_review_section_and_running_it_is_refused(self):
        r = self.start(requirements=["FR-2"])
        md = bridge.render(bridge.brief(self.p, change=r["id"]))
        section = md[md.index("## The review RW-0001"):]
        for words in ("Audit the payment flow", "read-only", "rihma_review_report", "FR-2", "severity"):
            self.assertIn(words.lower(), section.lower(), words)
        self.assertNotIn("Not decided yet", md)
        status, out, _ = self.call("GET", f"/api/projects/{self.p.pid}/handoff?to=codex&change=RW-0001")
        self.assertEqual(status, 200, out)
        self.assertIn("## The review RW-0001", out["markdown"])
        status, out, _ = self.call("POST", f"/api/projects/{self.p.pid}/handoff",
                                   {"to": "codex", "via": "run", "change": "RW-0001", **IDA})
        self.assertEqual(status, 409, out)
        self.assertIn("not built", out["error"])
        self.assertEqual(events(self.p, "agent_handoff"), [])

    def test_FR_ARV1_AC_3_a_copied_brief_marks_the_ask_delivered_and_the_strip_opens_the_review(self):
        r = self.start()
        status, out, _ = self.call("POST", f"/api/projects/{self.p.pid}/handoff",
                                   {"to": "codex", "via": "copy", "change": "RW-0001", **IDA})
        self.assertIn(status, (200, 201), out)
        handed = events(self.p, "agent_handoff")
        self.assertEqual(handed[-1]["change"], "RW-0001")
        self.assertEqual(asks.get(self.p, r["ask"])["state"], "delivered")
        self.assertEqual(ar.get(self.p, "RW-0001")["state"], "handed")
        hd = next(h for h in handoff_state.states(self.p) if h["task"] == "RW-0001")
        self.clock.advance(days=3)
        hd = next(h for h in handoff_state.states(self.p) if h["task"] == "RW-0001")
        hrefs = [a.get("href") for a in hd["next"]]
        self.assertIn(f"#/p/{self.p.pid}/agent_reviews", hrefs)
        self.assertFalse(any("/tasks/RW-" in str(x) for x in hrefs), hrefs)
        # An agent elsewhere: the view's Reply link (the asks route on the review's ask) answers it once.
        status, link, _ = self.call("POST", f"/api/projects/{self.p.pid}/asks/{r['ask']}/link", IDA)
        self.assertEqual(status, 200, link)
        status, body = self.raw_post("/x/api/answer", {"token": link["token"], "answer": fx.REPORT_MD})
        self.assertEqual(status, 200, body)
        self.assertEqual(self.raw_post("/x/api/answer", {"token": link["token"], "answer": "again"})[0], 403)
        self.assertEqual(asks.get(self.p, r["ask"])["answer"]["via"], "link")
        self.assertEqual(ar.get(self.p, "RW-0001")["state"], "answered")
        out = ar.file_report(self.p, "RW-0001", via="paste", from_ask=True, **IDA)
        self.assertEqual((out["review"]["report"]["via"], len(out["review"]["report"]["findings"])), ("ask:link", 4))
        hd = next(h for h in handoff_state.states(self.p) if h["task"] == "RW-0001")
        self.assertEqual(hd["current"], "done")
        self.assertFalse(any(a["id"] == "mark_done" for a in hd["next"]))


class StateTest(ReviewCase):
    def test_FR_ARV1_AC_4_the_state_is_read_from_the_records_and_reading_writes_nothing(self):
        r = self.start()
        self.assertEqual(ar.get(self.p, r["id"])["state"], "asked")
        ar.copy_brief(self.p, r["id"], to="codex", **IDA)
        self.assertEqual(ar.get(self.p, r["id"])["state"], "handed")
        asks.answer(self.p, r["ask"], "- [high] Refund swallows errors in api/pay/refund.py:4", **IDA)
        self.assertEqual(ar.get(self.p, r["id"])["state"], "answered")
        out = ar.file_report(self.p, r["id"], None, via="paste", from_ask=True, **IDA)
        self.assertEqual(out["review"]["state"], "reported")
        before = tree(self.factory.home)
        with mock.patch("subprocess.run", side_effect=AssertionError("reading ran git")), \
                mock.patch("subprocess.Popen", side_effect=AssertionError("reading ran git")):
            rows = ar.listed(self.p)
            status, got, _ = self.call("GET", f"/api/projects/{self.p.pid}/agent-reviews")
        self.assertEqual(status, 200, got)
        self.assertEqual([x["state"] for x in rows], ["reported"])
        self.assertEqual(tree(self.factory.home), before)
        from kernel import agent_review_accept as acc

        acc.dismiss(self.p, r["id"], ["F1"], reason="already fixed", **IDA)
        self.assertEqual(ar.get(self.p, r["id"])["state"], "settled")
        other = self.start(text="Review the API for missing checks", days=1)
        self.clock.advance(days=3)
        self.assertEqual(ar.get(self.p, other["id"])["state"], "expired")
        third = self.start(text="Review the login page")
        ar.withdraw(self.p, third["id"], **IDA)
        self.assertEqual(ar.get(self.p, third["id"])["state"], "withdrawn")
        self.assertEqual(set(ar.STATES), {"asked", "handed", "working", "answered", "reported", "settled",
                                          "withdrawn", "expired"})

    def test_FR_ARV1_AC_5_a_change_card_that_reads_like_a_review_is_filed_as_one(self):
        cid, tri = self.audit_card()
        qid = tri["needs_requirement"]["question"]
        self.assertEqual([s["card"] for s in ar.suggest(self.p)], [cid])
        with self.assertRaises(DecisionRefused):                     # a developer, and not its submitter
            ar.from_change(self.p, cid, to="codex", **DANA)
        out = ar.from_change(self.p, cid, to="codex", **IDA)
        rid = out["review"]["id"]
        self.assertIn("Please audit the payment flow", out["review"]["text"])
        canon = Canon(self.p)
        self.assertEqual(canon.get_card(cid)["state"], "withdrawn")
        self.assertNotIn(qid, [q["id"] for q in canon.questions("open")])
        self.assertNotIn(qid, bridge.render(bridge.brief(self.p)))
        refiled = events(self.p, "agent_review_refiled")
        self.assertEqual((refiled[0]["card"], refiled[0]["review"], refiled[0]["question"]), (cid, rid, qid))
        with self.assertRaises(ar.ReviewConflict):                    # decided now: its decision stands
            ar.from_change(self.p, cid, to="codex", **IDA)

    def test_FR_ARV1_AC_6_withdrawing_withdraws_its_ask_and_it_takes_no_report(self):
        r = self.start()
        with self.assertRaises(DecisionRefused):
            ar.withdraw(self.p, r["id"], **DANA)
        ar.withdraw(self.p, r["id"], why="asked the wrong agent", **IDA)
        self.assertEqual(asks.get(self.p, r["ask"])["state"], "withdrawn")
        with self.assertRaises(ar.ReviewConflict):
            ar.file_report(self.p, r["id"], fx.REPORT_MD, via="paste", **IDA)
        self.assertEqual(events(self.p, "agent_review_withdrawn")[0]["review"], r["id"])


class CommandLineAndRoutesTest(ReviewCase):
    def test_FR_ARV1_AC_8_the_command_line_and_the_routes_start_copy_list_and_withdraw(self):
        code, out, err = self.cli("agent-review", "start", self.p.pid, "--to", "codex", "--text", "Audit the API",
                                  "--machine", "build-server", *WHO)
        self.assertEqual(code, 0, err)
        rid = json.loads(out)["review"]["id"]
        code, out, err = self.cli("agent-review", "copy", self.p.pid, rid, "--to", "codex", "--plain", *WHO)
        self.assertEqual(code, 0, err)
        self.assertIn(f"## The review {rid}", out)
        self.assertEqual(ar.get(self.p, rid)["state"], "handed")
        code, out, _ = self.cli("agent-review", "list", "--project", self.p.pid)
        self.assertEqual([r["id"] for r in json.loads(out)["reviews"]], [rid])
        cid, _ = self.audit_card()
        code, out, err = self.cli("agent-review", "from-change", self.p.pid, cid, *WHO)
        self.assertEqual(code, 0, err)
        code, out, err = self.cli("agent-review", "withdraw", self.p.pid, "RW-0099", *WHO)
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("rihmasto agent-review withdraw: "), err)
        self.assertEqual(len(err.strip().splitlines()), 1)
        code, _, err = self.cli("agent-review", "start", self.p.pid, "--to", "codex", "--text", " ", *WHO)
        self.assertEqual(code, 2, err)
        self.assertTrue(err.startswith("rihmasto agent-review start: "), err)
        code, _, err = self.cli("agent-review", "withdraw", self.p.pid, rid, *WHO)
        self.assertEqual(code, 0, err)
        base = f"/api/projects/{self.p.pid}/agent-reviews"
        cases = [(base, {"text": "", "to": "codex", **IDA}, 400),
                 (base, {"text": "Audit it", "to": "codex", "person": "", "persona": "business_owner"}, 403),
                 (f"{base}/RW-0099/withdraw", IDA, 404),
                 (f"{base}/{rid}/report", {"text": fx.REPORT_MD, **IDA}, 409)]
        for path, body, want in cases:
            status, out, _ = self.call("POST", path, body)
            self.assertEqual(status, want, (path, out))
        started = self.start(text="Review the login page")
        status, out, _ = self.call("POST", f"{base}/{started['id']}/withdraw", DANA)
        self.assertEqual(status, 403, out)
        from cockpit import agent_review_routes, solo_routes

        posts = {name for method, _, name in agent_review_routes.ROUTES if method == "POST"}
        self.assertLessEqual(posts, set(solo_routes.NEEDS))

    def test_FR_ARV1_AC_9_what_applies_where_and_the_parity_tables_name_agent_reviews(self):
        from kernel import parity, scope_sources, scope_table

        row = next(s for s in scope_table.SURFACES if s[0] == "agent_reviews")
        self.assertEqual(row[1], "Agent reviews and audits")
        self.assertIn("project", row[2])
        self.assertEqual(scope_sources.agent_reviews(self.factory, None), "per_project")
        self.assertEqual(scope_sources.agent_reviews(self.factory, self.p), "none")
        self.start()
        self.assertEqual(scope_sources.agent_reviews(self.factory, self.p), "project")
        status, out, _ = self.call("GET", f"/api/projects/{self.p.pid}/agent-reviews")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["scope"], "project")
        self.assertIn("severity", out["format"])
        controls = {c["id"] for c in json.loads(Path("cockpit/ui_map.json").read_text(encoding="utf-8"))["controls"]
                    if c["id"].startswith("agent_review")}
        self.assertEqual(len(controls), 9)
        for c in controls:
            self.assertTrue(c in parity.READS or c in parity.CHAT, c)
        for cmd in ("start", "from-change", "copy", "report", "accept", "dismiss", "withdraw"):
            self.assertIn(f"agent-review {cmd}", parity.CLI_ROUTES)


if __name__ == "__main__":
    unittest.main()
