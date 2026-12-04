"""The claim check: agent-written prose keeps to what was measured (FR-G9, FR-CAU1). It reads only."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from smc_fakes import in_service  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import claim_check  # noqa: E402


class NumbersTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(maturity="production", title="Loans desk")
        in_service(self.p, release=3, probe="passed")
        self.p.log("gate", {"verdict": "passed", "pass_rate": 0.87, "checks": 42})

    def test_FR_G9_AC_1_a_number_the_records_do_not_hold_fails_and_one_they_hold_passes(self):
        ok = claim_check.check(self.factory, self.p, "Release 3 passed 42 checks; the pass rate is 87 %.")
        self.assertEqual((ok["verdict"], ok["problems"]), ("passed", []))
        self.assertEqual([n["text"] for n in ok["numbers"]], ["3", "42", "87 %"])       # 0.87 is 87 %
        bad = claim_check.check(self.factory, self.p, "Release 3 passed 45 checks with 99.9% uptime.")
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["problems"], ["the number 45 is not in the records",
                                           "the number 99.9% is not in the records"])

    def test_FR_G9_AC_1_ids_dates_and_times_are_not_claims(self):
        got = claim_check.check(self.factory, self.p, "R-17 and AC-9 shipped on 2026-11-22 at 12:00, see I-0042.")
        self.assertEqual((got["passed"], got["numbers"]), (True, []))


class CausalTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(maturity="production", title="Loans desk")
        from test_causal_core import probe

        before = {"R-1-AC-1": "failed", "R-1-AC-2": "failed", "R-2-AC-1": "passed"}
        after = {"R-1-AC-1": "passed", "R-1-AC-2": "passed", "R-2-AC-1": "passed"}
        for i in range(4):
            probe(self.p, 1, i % 2 == 0, before, f"2026-11-22T0{i}:00:00Z")
            probe(self.p, 2, True, after, f"2026-11-23T0{i}:00:00Z")

    def test_FR_G9_AC_2_causal_wording_fails_unless_it_cites_a_measured_effect(self):
        from kernel.causal_effects import release_effect
        from kernel.store import write_json

        for text in ("The new index improved the latency.", "The outage was caused by the cache.",
                     "Virhe johtui välimuistista.", "Uusi versio paransi tuloksia."):
            with self.subTest(text=text):
                got = claim_check.check(self.factory, self.p, text)
                self.assertFalse(got["passed"])
                self.assertIn("no measured paired effect", got["problems"][0])
        eff = release_effect(self.p)["effect"]
        self.assertTrue(eff["measured"])
        cited = claim_check.check(self.factory, self.p, f"The fix reduced failures: paired effect {eff['why']}.")
        self.assertTrue(cited["passed"], cited["problems"])
        lo, hi = eff["interval"]
        exact = claim_check.check(self.factory, self.p,
                                  f"Release 2 reduced failures: paired effect {eff['effect']}, 95 % interval "
                                  f"{lo} to {hi}.")
        self.assertTrue(exact["passed"], exact["problems"])
        invented = claim_check.check(self.factory, self.p, "The fix reduced failures: interval -0.5 to -0.4.")
        self.assertFalse(invented["passed"])                                         # the effect's numbers too
        plain = claim_check.check(self.factory, self.p, "After the release the probe passed.")
        self.assertTrue(plain["passed"])                                              # what happened after: fine
        write_json(self.p.path("ops", "canary", "2.json"),
                   {"release": 2, "decision": "promote",
                    "canary_sequence": {"difference": -0.0123, "interval": [-0.0456, 0.0189], "candidate_n": 317}})
        canary = claim_check.check(self.factory, self.p,
                                   "Canary on release 2 checked 317 samples with difference -0.0123.")
        self.assertTrue(canary["passed"], canary["problems"])


class SurfacesTest(CockpitTestCase):
    def test_FR_G9_AC_3_the_claim_check_runs_from_ask_rihma_the_route_and_the_cli_and_records_nothing(self):
        from kernel.assistant import ask
        from kernel.cli import main

        p = self.new(maturity="production", title="Loans desk")
        p.log("gate", {"checks": 42})
        before = len(p.ledger().records())
        answer = ask(self.factory, "check this claim: the release improved things by 30 %", persona="developer",
                     project_id=p.pid, person="Aino")
        self.assertIn("does not keep to the records", answer["answer"])
        self.assertIn("30 %", answer["answer"])
        self.assertEqual(answer["claim_check"]["verdict"], "failed")
        self.assertEqual(ask(self.factory, "tarkista väite: 42 tarkistusta", persona="developer", project_id=p.pid,
                             person="Aino")["claim_check"]["verdict"], "passed")
        status, body, _ = self.call("POST", f"/api/projects/{p.pid}/claim-check", {"text": "It ran 42 checks."})
        self.assertEqual((status, body["verdict"]), (200, "passed"))
        status, _, _ = self.call("POST", f"/api/projects/{p.pid}/claim-check", {"text": " "})
        self.assertEqual(status, 400)
        notes = self.tmp / "notes.md"
        notes.write_text("Because of the fix, errors fell by 12.", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--home", str(self.factory.home), "claim-check", p.pid, "--file", str(notes), "--json"])
        self.assertEqual((code, json.loads(out.getvalue())["verdict"]), (0, "failed"))
        self.assertEqual(len(p.ledger().records()), before, "the claim check records nothing")


if __name__ == "__main__":
    unittest.main()
