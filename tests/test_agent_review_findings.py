"""FR-ARV2 AC-1..4: an agent review's findings report filed, parsed by rule, its evidence checked once and read-only,
kept masked, and each finding's class proposed (kernel/agent_review_findings.py, kernel/agent_review_report.py).

A temp git repository stands for the project's code; git is patched where a test needs it to fail or to watch what
it is given. The secrets in the reports are made-up examples.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import agent_review_fakes as fx  # noqa: E402
import rpj_fixture  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import agent_review as ar  # noqa: E402
from kernel import agent_review_findings as arf  # noqa: E402
from kernel import asks  # noqa: E402

IDA = {"person": "Ida Example", "persona": "business_owner"}
KEY = "AKIAQWERTYUIOPASDFGH"
TOKEN = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
CAMEL = "api/pay/RefundHandlerV2Service.py"


class FindingsCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        arf._TREES.clear()
        files = dict(fx.FILES) | {CAMEL: "class RefundHandlerService:\n    pass\n"}
        self.p = fx.repo_project(self.factory, files)
        self.head = rpj_fixture.git(self.p.path("repo.git"), "rev-parse", "HEAD").strip()

    def review(self):
        return ar.start(self.p, text="Audit the payment flow", to="codex", **IDA)["review"]["id"]

    def verdicts(self, report: str, revision=None) -> dict:
        found = arf.verify(self.p, arf.parse(report)["findings"], revision)
        return {e["text"]: (e["verdict"], e["why"]) for f in found["findings"] for e in f["evidence"]}


class FilingTest(FindingsCase):
    def test_FR_ARV2_AC_1_a_report_is_filed_masked_by_its_sha_and_answers_the_ask(self):
        rid = self.review()
        report = (f"Revision: {self.head}\n\n- [high] Hard-coded key {KEY} in {CAMEL}\n  Evidence: {CAMEL}:1\n"
                  f"- [medium] A token {TOKEN} in the docs\n  Evidence: docs/MissingGuideV2File.md:3\n")
        out = ar.file_report(self.p, rid, report, via="paste", **IDA)
        rep = out["review"]["report"]
        self.assertEqual(out["review"]["state"], "reported")
        self.assertEqual(len(rep["sha256"]), 64)
        for secret in (KEY, TOKEN):
            self.assertNotIn(secret, rep["text"])
            self.assertNotIn(secret, json.dumps(rep))
        self.assertIn(self.head, rep["text"])                         # the revision stays readable
        self.assertIn(CAMEL, rep["text"])                             # a path in the repository stays readable
        self.assertNotIn("MissingGuideV2File", rep["text"])             # one that is not there is masked like text
        on_disk = b"".join(p.read_bytes() for p in self.factory.home.rglob("*") if p.is_file())
        for secret in (KEY, TOKEN):
            self.assertNotIn(secret.encode(), on_disk)
        ask = asks.get(self.p, ar.get(self.p, rid)["ask"])
        self.assertEqual(ask["state"], "answered")
        answers = [m for m in ch.read(self.p)["messages"] if m["kind"] == "answer"]
        self.assertEqual(len(answers), 1)
        filed = [r["event"]["payload"] for r in self.p.ledger().records()
                 if r["event"]["kind"] == "agent_review_report_filed"]
        self.assertEqual((filed[0]["sha256"], filed[0]["via"]), (rep["sha256"], "paste"))
        self.assertEqual(filed[0]["by_severity"], {"high": 1, "medium": 1})
        self.assertNotIn("Hard-coded", json.dumps(filed))
        with self.assertRaises(ValueError):
            ar.file_report(self.p, rid, "x" * (ar.MAX_REPORT + 1), via="paste", **IDA)

    def test_FR_ARV2_AC_1_an_agent_name_that_cannot_post_is_refused_before_anything_is_kept(self):
        rid = self.review()
        report = "- [high] Refund swallows errors\n  Evidence: api/pay/refund.py:4\n"
        with self.assertRaises(ar.AgentReviewRefused):
            ar.file_report(self.p, rid, report, via="mcp", agent="Codex Agent", **IDA)
        row = ar.get(self.p, rid)
        self.assertEqual((row["state"], row["reports"]), ("asked", 0))
        self.assertFalse([m for m in ch.read(self.p)["messages"] if m["kind"] == "answer"])
        kinds = [r["event"]["kind"] for r in self.p.ledger().records()]
        self.assertNotIn("agent_review_report_filed", kinds)
        with mock.patch.object(ch, "post", side_effect=ch.ChannelRefused("the channel is unreadable")):
            with self.assertRaises(ch.ChannelRefused):                 # a post that still fails takes the report back
                ar.file_report(self.p, rid, report, via="mcp", agent="codex", **IDA)
        self.assertEqual(ar.get(self.p, rid)["reports"], 0)
        out = ar.file_report(self.p, rid, report, via="mcp", agent="Codex", **IDA)    # case alone is no reason
        self.assertEqual((out["review"]["reports"], out["review"]["report"]["agent"]), (1, "codex"))

    def test_FR_ARV2_AC_1_a_revision_that_did_not_resolve_is_masked_like_any_text(self):
        rid = self.review()
        secret = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b"              # 40 hex, not a commit of the repository
        out = ar.file_report(self.p, rid, f"Commit: {secret}\n\n- [low] A typo\n  Evidence: README.md:1\n",
                             via="paste", **IDA)
        rep = out["review"]["report"]
        self.assertIsNone(rep["revision"])
        self.assertEqual(rep["which"], "repository")
        self.assertNotIn(secret, rep["text"])
        self.assertNotIn(secret, json.dumps(ar.get(self.p, rid)))
        out = ar.file_report(self.p, rid, f"Commit: {self.head}\n\n- [low] A typo\n  Evidence: README.md:1\n",
                             via="paste", **IDA)
        self.assertIn(self.head, out["review"]["report"]["text"])     # one that resolved stays readable

    def test_FR_ARV2_AC_2_json_and_markdown_give_the_same_ranked_findings(self):
        md, js = arf.parse(fx.REPORT_MD), arf.parse(fx.report_json())
        self.assertEqual(md["findings"], js["findings"])
        self.assertEqual([f["id"] for f in md["findings"]], ["F1", "F2", "F3", "F4"])     # stable, report order
        self.assertEqual([f["severity"] for f in arf.ranked(md["findings"])], ["critical", "high", "medium", "low"])
        for word, want in (("P0", "critical"), ("blocker", "critical"), ("major", "high"), ("minor", "low"),
                           ("informational", "info"), ("", "not stated"), ("whatever", "not stated")):
            self.assertEqual(arf.severity(word), want, word)
        mixed = arf.parse(json.dumps({"findings": [{"title": "Something odd in the logs"},
                                                   {"title": "A typo", "severity": "low"}]}))["findings"]
        self.assertEqual([f["severity"] for f in arf.ranked(mixed)], ["low", "not stated"])
        deep = arf.parse("[" * 60000)                                  # nested past what json can read: no crash
        self.assertTrue(deep["unstructured"])
        self.assertEqual(deep["findings"], [])
        bad = arf.parse("The code looks fine overall, nothing stood out to me.")
        self.assertTrue(bad["unstructured"])
        self.assertEqual(arf.headline(bad["findings"]), "no findings could be read")
        rid = self.review()
        out = ar.file_report(self.p, rid, "Looks fine overall.", via="paste", **IDA)
        self.assertTrue(out["review"]["report"]["unstructured"])
        self.assertIn("whole", out["said"].lower())


class EvidenceTest(FindingsCase):
    def test_FR_ARV2_AC_3_each_file_evidence_is_checked_once_read_only(self):
        report = ("- [high] One\n  Evidence: api/pay/refund.py:4\n  Evidence: api/pay/refund.py:99\n"
                  "  Evidence: api/pay/nothere.py:1\n  Evidence: https://example.com/x\n  Evidence: see the logs\n")
        got = self.verdicts(report)
        self.assertEqual(got["api/pay/refund.py:4"][0], "found")
        self.assertEqual(got["api/pay/refund.py:99"], ("not found", f"line 99 is past its 5 lines at {self.head[:12]}"))
        self.assertEqual(got["api/pay/nothere.py:1"][0], "not found")
        self.assertEqual(got["https://example.com/x"][0], "not measured")
        self.assertIn("link", got["https://example.com/x"][1])
        self.assertEqual(got["see the logs"][0], "not measured")
        found = arf.verify(self.p, arf.parse(report)["findings"], self.head)
        self.assertEqual((found["checked_at"], found["which"]), (self.head, "report"))
        found = arf.verify(self.p, arf.parse(report)["findings"], "0" * 40)          # a bad revision falls back
        self.assertEqual((found["checked_at"], found["which"]), (self.head, "repository"))
        with mock.patch("kernel.repo_structure._git", return_value=b""):              # git cannot read it
            arf._TREES.clear()
            got = self.verdicts(report)
        self.assertEqual(got["api/pay/refund.py:4"][0], "not measured")
        self.assertIn("git could not read", got["api/pay/refund.py:4"][1])
        from kernel import repo_structure

        real = repo_structure._git

        def no_show(cwd, *args, **kw):                                 # only reading the file fails
            return b"" if args and args[0] == "show" else real(cwd, *args, **kw)
        with mock.patch("kernel.repo_structure._git", no_show):
            arf._TREES.clear()
            got = self.verdicts(report)
        self.assertEqual(got["api/pay/refund.py:4"], ("not measured", "not checked: git could not read the file"))
        self.assertEqual(got["api/pay/refund.py:99"][0], "not measured")
        self.assertEqual(got["api/pay/nothere.py:1"][0], "not found")    # existence is still read from the listing
        clock = {"t": 0.0}

        def late(cwd, *args, **kw):                                    # the time runs out between the size and the read
            out = real(cwd, *args, **kw)
            if args and args[0] == "cat-file":
                clock["t"] = 1000.0
            return out
        with mock.patch("kernel.repo_structure._git", late), mock.patch.object(arf, "CLOCK", lambda: clock["t"]):
            arf._TREES.clear()
            got = self.verdicts(report)
        self.assertEqual(got["api/pay/refund.py:4"], ("not measured", "not checked: the time for checks ran out"))
        ticks = iter([0.0] + [1000.0] * 50)
        with mock.patch.object(arf, "CLOCK", lambda: next(ticks)):                    # the time ran out
            arf._TREES.clear()
            got = self.verdicts(report)
        self.assertEqual(got["api/pay/refund.py:4"][0], "not measured")
        self.assertIn("time", got["api/pay/refund.py:4"][1])
        many = "- [low] Many\n" + "".join(f"  Evidence: README.md:{i}\n" for i in range(1, 9)) * 9
        rows = arf.verify(self.p, arf.parse(many)["findings"])["findings"][0]["evidence"]
        self.assertTrue(all(len(f["evidence"]) <= arf.MAX_EVIDENCE for f in arf.parse(many)["findings"]))
        self.assertTrue(rows)
        nobody = self.factory.new_project("Elsewhere", mode="mixed", maturity="demo")
        out = arf.verify(nobody, arf.parse(report)["findings"])
        self.assertIn("no copy of the repository", out["findings"][0]["evidence"][0]["why"])

    def test_FR_ARV2_AC_3_no_agent_path_is_ever_an_argument_to_git(self):
        bad = ["--output=x.txt:1", "../../etc/passwd:1", "/etc/passwd:1", "C:\\x\\y.py:1", "$(touch x).py:1",
               "a/../b.py:2"]
        report = "- [high] Bad paths\n" + "".join(f"  Evidence: {b}\n" for b in bad) + "  Evidence: README.md:1\n"
        calls = []
        from kernel import repo_structure

        real = repo_structure._git

        def spy(cwd, *args, **kw):
            calls.append(args)
            return real(cwd, *args, **kw)
        with mock.patch("kernel.repo_structure._git", spy):
            arf._TREES.clear()
            got = self.verdicts(report)
        for b in bad:
            self.assertEqual(got[b][0], "not measured", b)
        for args in calls:
            for a in args:
                self.assertFalse(a.startswith("-") and a not in ("--verify", "-q", "-r", "--name-only", "-z", "-s"),
                                 args)
                if ":" in a and not a.startswith("-"):
                    sha, _, path = a.partition(":")
                    self.assertEqual(sha, self.head)
                    self.assertTrue(arf.path_ok(path), a)
        self.assertTrue(any(a[0] == "ls-tree" for a in calls))
        many = "- [low] Many\n" + "".join(f"- [low] F{i}\n  Evidence: README.md:1\n" for i in range(70))
        rows = [e for f in arf.verify(self.p, arf.parse(many)["findings"])["findings"] for e in f["evidence"]]
        self.assertEqual(rows[-1]["verdict"], "not measured")
        self.assertIn(f"more than {arf.MAX_CHECKS}", rows[-1]["why"])

    def test_FR_ARV2_AC_4_the_proposed_class_follows_the_rules(self):
        live = {"FR-1", "FR-2"}

        def cls(**f):
            return arf.proposed({"severity": "high", "kind": "", "title": "x", "summary": "", **f}, live, live)
        self.assertEqual(cls(kind="bug", requirement="FR-2"), {"class": "defect", "requirement": "FR-2",
                                                               "why": "a fault against FR-2, a live requirement"})
        self.assertEqual(cls(kind="security", requirement="FR-1-AC-3")["class"], "defect")
        self.assertEqual(cls(kind="infra")["class"], "infra_change")
        self.assertEqual(cls(kind="question")["class"], "question")
        self.assertEqual(cls(kind="performance", requirement="FR-2")["class"], "change_request")
        self.assertEqual(cls(kind="docs")["class"], "new_requirement")
        self.assertEqual(cls(kind="bug", requirement="FR-9")["class"], "new_requirement")
        self.assertEqual(arf.requirement("FR-2-AC-3"), "FR-2")


if __name__ == "__main__":
    unittest.main()
