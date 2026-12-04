"""`rihmasto insights since | matrix | causes | causes-resolve` (CO-7, FR-INS2-AC-12): what changed (not measured with
why when there is nothing to compare), the perspectives grid, the open incidents by cause, and resolving a cause
group signed; a project named like a word is named with --project; reading writes nothing."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import cli, incident_causes, incidents  # noqa: E402


class InsightsMoreCliTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.shop = self.new(title="Shop")

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--home", str(self.factory.home), "insights", *argv])
        return code, out.getvalue(), err.getvalue()

    def test_FR_INS2_AC_12_since_with_no_assessment_is_not_measured_with_why(self):
        code, out, _ = self.run_cli("since", self.shop.pid)
        self.assertEqual(code, 0)
        self.assertIn("Not measured: never assessed", out)
        code, out, _ = self.run_cli("since", "--project", self.shop.pid, "--json")
        self.assertEqual(json.loads(out)["state"], "not_measured")
        self.assertIsNone(json.loads(out)["counts"], "not measured is never 0")

    def test_FR_INS2_AC_12_matrix_prints_rows_by_perspective(self):
        before = len(self.shop.ledger().of_kind())
        code, out, _ = self.run_cli("matrix", "--persona", "compliance", "--json")
        self.assertEqual(code, 0)
        m = json.loads(out)
        self.assertEqual(m["scope"], "factory")
        self.assertEqual(m["persona"], "compliance")
        code, out, _ = self.run_cli("matrix", self.shop.pid)
        self.assertIn("Shop", out)
        self.assertIn("not applicable", out)       # a state in words, never a code or a 0
        self.assertNotIn(": na", out)
        self.assertEqual(len(self.shop.ledger().of_kind()), before, "reading writes nothing")

    def test_FR_INS2_AC_12_causes_and_resolving_a_group_signed(self):
        code, out, _ = self.run_cli("causes")
        self.assertIn("No open incident.", out)
        incidents.open_incident(self.factory, kind="product_not_running", where="api", message="down",
                                project=self.shop.pid)
        code, out, _ = self.run_cli("causes", "--json")
        rows = json.loads(out)["groups"]
        self.assertEqual(rows[0]["count"], 1)
        group = rows[0]["id"]
        code, _, err = self.run_cli("causes-resolve", group, "--note", "fixed")
        self.assertEqual(code, 2)
        self.assertIn("signed", err)
        code, out, err = self.run_cli("causes-resolve", group, "--note", "fixed", "--person", "Aino Example",
                                      "--persona", "operations", "--json")
        self.assertEqual(code, 0, err)
        self.assertEqual(len(json.loads(out)["resolved"]), 1)
        self.assertEqual(incident_causes.groups(self.factory), [])


if __name__ == "__main__":
    unittest.main()
