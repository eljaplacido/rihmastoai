"""What proves each control on a project's Evidence (FR-BIZ1-AC-12) and the Integrations view's detected line
(FR-ITD1-AC-10): the records behind a control with links, what is missing with its step, never "compliant"; the
route, Ask Rihma and the drill read the same."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import evidence_controls, evidence_pack  # noqa: E402
from kernel.assistant import ask  # noqa: E402


class ControlDrillTest(FactoryTestCase):
    def test_FR_BIZ1_AC_12_a_controls_records_and_what_is_missing_with_its_step_never_compliant(self):
        p = self.new(title="Loans")
        table = evidence_controls.controls(p)
        self.assertEqual([c["control"] for c in table], [c["control"] for c in evidence_pack.CONTROLS])
        p.log("decision", {"card": "C-0001", "verdict": "accept", "person": "Aino Example", "persona": "product_owner"})
        art14 = evidence_controls.drill(p, "ai-act:art14")
        self.assertEqual(art14["records"][0]["person"], "Aino Example")
        self.assertEqual(art14["records"][0]["href"], f"#/p/{p.pid}/ledger")
        art15 = evidence_controls.drill(p, "ai-act:art15")
        steps = [m["step"]["control"] for m in art15["missing"] if m.get("step")]
        self.assertIn("health_run", steps)                                # no scan yet: run the secret scan
        self.assertEqual(art15["next"]["control"], "health_run")
        art30 = evidence_controls.drill(p, "gdpr:art30")
        self.assertIn("not evidenced by the factory", art30["missing"][0]["what"])
        art12 = evidence_controls.drill(p, "ai-act:art12")
        self.assertIn("chain intact", art12["records"][0]["what"])
        for c in evidence_pack.CONTROLS:
            said = json.dumps(evidence_controls.drill(p, c["control"])).lower()
            self.assertNotIn("compliant\"", said)
            self.assertNotIn(" is compliant", said)
        with self.assertRaises(LookupError):
            evidence_controls.drill(p, "ai-act:art99")
        out = ask(self.factory, "What proves ai-act art15 on this project?", persona="compliance", project_id=p.pid)
        self.assertEqual((out["by"], out["matches"]), ("rule", ["evidence_control"]))
        self.assertIn("What is missing", out["answer"])
        self.assertEqual(out["navigate"]["control"], "health_run")
        which = ask(self.factory, "which controls are not evidenced?", persona="compliance", project_id=p.pid)
        self.assertIn("gdpr:art30", which["answer"])
        self.assertEqual(which["navigate"], {"route": f"#/p/{p.pid}/evidence", "control": "evidence_control"})

    def test_FR_ITD1_AC_10_the_detected_line_counts_detected_declared_not_declared_or_says_not_measured(self):
        got = {"measured": True, "detected_not_declared": [{"key": "a"}, {"key": "b"}], "matched": [{"key": "c"}],
               "declared_not_seen": [{"name": "crm"}], "dismissed": [], "not_measured_why": []}
        line = evidence_controls.detected_summary(got)
        self.assertEqual((line["detected"], line["declared"], line["not_declared"], line["not_seen"]), (3, 2, 2, 1))
        self.assertEqual(line["line"], "Detected in the code: 3 · declared: 2 · 2 not declared · 1 declared but "
                                       "not seen")
        self.assertEqual(line["state"], "look")
        none = evidence_controls.detected_summary({"measured": False, "not_measured_why": ["no file was read"]})
        self.assertFalse(none["measured"])
        self.assertIn("not measured", none["line"])                     # never 0, never "all declared"
        self.assertNotIn("0", none["line"])


class ControlRoutesTest(CockpitTestCase):
    def test_FR_BIZ1_AC_12_the_route_drills_a_control_and_an_unknown_one_says_so(self):
        p = self.new(title="Loans")
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/attestation/control?id=ai-act:art14")
        self.assertEqual((status, got["found"], got["control"]), (200, True, "ai-act:art14"))
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/attestation/control?id=nope")
        self.assertEqual((status, got["found"]), (200, False))
        self.assertIn("ai-act:art14", got["controls"])
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/integrations/summary")
        self.assertEqual(status, 200, got)
        self.assertIn("Detected in the code", got["line"])
        status, own, _ = self.call("GET", "/api/projects/_factory/integrations/summary")
        self.assertEqual((status, own["applies"]), (200, False))


if __name__ == "__main__":
    unittest.main()
