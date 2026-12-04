"""FR-SRC1-AC-10..12 (M-249): a project's own requirements against its contract, brought in at once
(kernel/own_vs_contract.py, kernel/own_reqs_chat.py, cockpit/native_routes.py, docs/guides/own-sources.md).

The rules engine of tests/native_fixture.py keeps four requirements of its own (rules/*), each naming its test. Mapped
and read, they are compared with the contract: none in it, each proposed. Importing accepts them with their criteria,
signed once through the alignment; one a person rejected stays rejected. Imported results make one proven. Before a
requirements source is mapped, the comparison is not measured, never 0.
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import native_fixture as fx  # noqa: E402
from factory_fakes import FixedClock  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import alignment_records as ar  # noqa: E402
from kernel import native_apply, native_sources, native_tests, own_vs_contract  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.attach import attach  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.store import Factory  # noqa: E402

WHO = {"person": "Aino Example", "persona": "developer"}


class _Own(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gf-own-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = fx.make_repo(self.tmp / "repo")
        self.factory = Factory(self.tmp / "home", clock=FixedClock())
        self.p = attach(self.factory, "Board engine", repo=self.repo, **WHO)

    def map_requirements(self):
        key = next(d["key"] for d in native_apply.view(self.p)["detected"] if d["kind"] == "requirements")
        native_sources.map_source(self.p, key=key, **WHO)


class OwnVsContractTest(_Own):
    def test_FR_SRC1_AC_10_own_requirements_are_compared_with_the_contract_with_the_funnel(self):
        self.map_requirements()
        c = own_vs_contract.compare(self.p)
        self.assertTrue(c["measured"])
        self.assertEqual(c["funnel"], {"stated": 4, "in_contract": 0, "has_test": 0, "ran": 0, "passed": 0})
        first = c["own"][0]
        self.assertEqual((first["ref"], first["path"], first["tests"]),
                         ("RULE-001", "rules/rule_001.json", ["test_rule_001_mutant"]))
        self.assertEqual(first["state"], "not_proposed")           # the repository was not read for alignment yet
        ar.scan(self.p, **WHO)
        c = own_vs_contract.compare(self.p)
        self.assertEqual({r["state"] for r in c["own"]}, {"proposed"})
        self.assertEqual(c["importable"], 4)
        self.assertIn("4 requirement(s) in its own source: 0 in the contract", c["line"])
        self.assertEqual([s[0] for s in c["stages"]], ["stated", "in_contract", "has_test", "ran", "passed"])

    def test_FR_SRC1_AC_11_import_accepts_each_signed_once_and_a_rejected_one_stays_rejected(self):
        self.map_requirements()
        ar.scan(self.p, **WHO)
        rule3 = next(r for r in own_vs_contract.compare(self.p)["own"] if r["ref"] == "RULE-003")
        ar.decide(self.p, [rule3["item"]], "reject", reason="not ours any more", **WHO)
        with self.assertRaises(DecisionRefused):
            own_vs_contract.import_own(self.p, person="agent", persona="developer")
        before = len(self.p.ledger().of_kind("alignment_accepted"))
        out = own_vs_contract.import_own(self.p, **WHO)
        self.assertEqual(out["imported"], ["RULE-001", "RULE-002", "RULE-004"])
        self.assertEqual(out["left"], [{"ref": "RULE-003", "why": "rejected by Aino Example: not ours any more"}])
        led = self.p.ledger().of_kind("alignment_accepted")
        self.assertEqual(len(led), before + 1)                     # signed once
        self.assertEqual(led[-1]["event"]["payload"]["reason"], own_vs_contract.REASON)
        contract = {r["id"] for r in self.p.read("contract.json")["requirements"]}
        self.assertTrue({"RULE-001", "RULE-002", "RULE-004"} <= contract)
        native_tests.import_results(self.p, fx.JUNIT, produced_at="2026-11-26T03:00:00Z", **WHO)
        c = own_vs_contract.compare(self.p)
        self.assertEqual(c["funnel"], {"stated": 4, "in_contract": 3, "has_test": 3, "ran": 3, "passed": 2})
        self.assertEqual([r["ref"] for r in c["proven"]], ["RULE-001", "RULE-002"])
        self.assertEqual(own_vs_contract.import_own(self.p, **WHO)["imported"], [])

    def test_FR_SRC1_AC_12_no_mapped_source_is_not_measured_never_zero_and_chat_proposes_the_import(self):
        c = own_vs_contract.compare(self.p)
        self.assertEqual((c["measured"], c["funnel"]), (False, None))
        self.assertIn("no requirements source of its own is mapped", c["why"])
        said = ask(self.factory, "Compare its own requirements with the contract", persona="developer",
                   project_id=self.p.pid)
        self.assertTrue(said["answer"].startswith("Not measured"), said["answer"])
        self.assertFalse(said["propose"])
        self.map_requirements()
        ar.scan(self.p, **WHO)
        out = ask(self.factory, "How many of its requirements are in the contract?", persona="developer",
                  project_id=self.p.pid)
        [p] = out["propose"]
        self.assertEqual(p["args"]["op"], "import_own_requirements")
        self.assertEqual(p["args"]["call"]["path"], f"/api/projects/{self.p.pid}/own-requirements/import")
        self.assertIn("RULE-001", out["answer"])
        self.assertEqual(out["navigate"]["control"], "own_reqs")


class OwnRoutesTest(CockpitTestCase):
    def test_FR_SRC1_AC_11_the_cockpit_compares_and_imports_signed(self):
        repo = fx.make_repo(self.tmp / "own-repo")
        p = attach(self.factory, "Board engine", repo=repo, **WHO)
        status, d, _ = self.call("GET", f"/api/projects/{p.pid}/own-requirements")
        self.assertEqual((status, d["measured"]), (200, False))
        key = next(x["key"] for x in native_apply.view(p)["detected"] if x["kind"] == "requirements")
        native_sources.map_source(p, key=key, **WHO)
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/own-requirements/import",
                                   {"person": "agent", "persona": "developer"})
        self.assertIn(status, (400, 403), out)
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/own-requirements/import", {"refs": "RULE-1", **WHO})
        self.assertEqual(status, 400, out)
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/own-requirements/import", dict(WHO))
        self.assertEqual(status, 200, out)
        self.assertEqual(len(out["imported"]), 4)
        status, d, _ = self.call("GET", f"/api/projects/{p.pid}/own-requirements")
        self.assertEqual(d["funnel"]["in_contract"], 4)
        status, own, _ = self.call("GET", "/api/projects/_factory/own-requirements")
        self.assertEqual((status, own["measured"]), (200, False))        # not applicable, said so, never 0

    def test_FR_SRC1_AC_11_own_reqs_table_wrapper_and_alignment_refresh_callback(self):
        static = Path(__file__).resolve().parent.parent / "cockpit" / "static"
        own_js = (static / "own_reqs.js").read_text(encoding="utf-8")
        self.assertIn('h("div", { class: "tbl or-table" }, h("table"', own_js)
        self.assertNotIn('h("table", { class: "tbl', own_js)
        align_js = (static / "alignment.js").read_text(encoding="utf-8")
        self.assertIn('ownReqsCard(pid, () => kit.settle([\'[data-key="al-scan"]\']))', align_js)


if __name__ == "__main__":
    unittest.main()
