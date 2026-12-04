"""Every record tab with its own now vs should (FR-TAB1): one generic reader per tab in the scorecard's shape, each
against an explicit target said with where it comes from; not measured never failed or 0; the cockpit's route, Ask
Rihma and the command line read the same."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import tab_compare  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.cli import main  # noqa: E402
from kernel.scorecard import STATES  # noqa: E402
from kernel.tab_compare_rules import TARGETS  # noqa: E402


class TabCompareTest(FactoryTestCase):
    def test_FR_TAB1_AC_1_each_record_tab_compares_its_records_with_a_target_in_the_scorecards_shape(self):
        p = self.new(title="Loans")
        for view in tab_compare.VIEWS:
            got = tab_compare.compare(p, view)
            self.assertTrue(got["applies"], view)
            self.assertEqual(len(got["rows"]), 1, view)
            cells = got["rows"][0]["cells"]
            self.assertEqual([c["key"] for c in got["columns"]], list(cells), view)
            for key, cell in cells.items():
                self.assertIn(cell["state"], STATES, (view, key))
                self.assertTrue(cell["why"], (view, key))
                self.assertNotEqual(cell["state"], "failing", (view, key))
            self.assertIn(got["target"]["source"], ("shipped default", "its area"), view)
        spec = tab_compare.compare(p, "spec")["rows"][0]["cells"]["tested"]
        self.assertEqual(spec["state"], "na")                     # no contract yet: said, never "0 of 0"
        self.assertIn("no contract yet", spec["why"])
        p.write("contract.json", {"requirements": [], "tasks": []})
        empty_spec = tab_compare.compare(p, "spec")["rows"][0]["cells"]["tested"]
        self.assertEqual(empty_spec["state"], "na")               # empty contract: na, never "0 of 0"
        self.assertNotEqual(empty_spec["label"], "0 of 0")
        self.assertIn("no acceptance criteria", empty_spec["why"])
        self.assertFalse(tab_compare.compare(p, "overview")["applies"])    # its own view already compares
        self.assertFalse(tab_compare.compare(p, "nowhere")["applies"])

    def test_FR_TAB1_AC_2_an_old_wait_is_past_its_target_and_ask_rihma_names_the_next_step(self):
        p = self.new(title="Loans")
        Canon(p).card("change", "Show overdue loans first", refs={})
        self.clock.advance(days=TARGETS["changes"]["oldest_days"] + 2)
        got = tab_compare.compare(p, "changes")
        oldest = got["rows"][0]["cells"]["oldest"]
        self.assertIn(oldest["state"], ("look", "gap"))
        self.assertIn("target", oldest["why"])
        out = ask(self.factory, "are the changes on target?", persona="developer", project_id=p.pid)
        self.assertEqual((out["by"], out["matches"]), ("rule", ["tab_compare"]))
        self.assertIn("Oldest wait", out["answer"])
        self.assertIn("Next:", out["answer"])
        self.assertEqual(out["navigate"]["control"], "tab_compare")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(main(["--home", str(self.factory.home), "readiness", "compare", p.pid, "changes",
                                   "--json"]), 0)
        line = json.loads(said.getvalue())         # the command line's own clock: the same columns, its own age
        self.assertEqual([c["key"] for c in line["columns"]], [c["key"] for c in got["columns"]])


class TabCompareRouteTest(CockpitTestCase):
    def test_FR_TAB1_AC_1_the_route_serves_a_tabs_strip_and_rihmastos_own_records_say_it_does_not_apply(self):
        p = self.new(title="Loans")
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/compare?view=questions")
        self.assertEqual((status, got["applies"], got["label"]), (200, True, "Questions"))
        status, own, _ = self.call("GET", "/api/projects/_factory/compare?view=questions")
        self.assertEqual((status, own["applies"]), (200, False))


if __name__ == "__main__":
    unittest.main()
