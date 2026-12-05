"""How clear each view is (M-015, FR-CLR1): every view of the cockpit's map scored against seven criteria, read from
files only; a floor per view so a view never gets less clear; Ask Rihma answers by rule and files a view's gaps as
feedback; the Clarity by view card on Insights."""

from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import view_rubric, view_rubric_chat  # noqa: E402
from kernel.store import REPO_ROOT  # noqa: E402

# Today's score per view (7 when not named). A view below its floor fails: the integrator raises a floor as its gap
# closes. This is the rubric's own floor, not the quality baseline.
FLOOR = {"agent_sessions": 6, "assumptions": 4, "automations": 6, "board": 5, "catalogue": 5, "checks": 5, "cloud": 6,
         "connections": 6, "console": 6, "context": 6, "data_all": 5, "decide": 6, "destinations": 6,
         "devlive_all": 6, "enforcement": 6, "feedback": 6, "floor": 2, "gnomon_posture": 6, "govern_all": 6,
         "graph": 5, "graph_all": 6, "health_all": 6, "home": 5, "inbox_all": 6, "incidents": 6, "incidents_all": 5,
         "insights": 6, "itdata": 6, "map": 6, "models": 5, "outputs": 6, "overview": 6, "projects": 5, "runners": 4,
         "settings": 6, "shape": 6, "share": 6, "spec": 4, "square": 5, "swarm": 6, "trace": 6}
# The views that still miss one of R1 (purpose), R2 (something to do) or R4 (scope), each named; no other may.
GAPS = {"floor": {"R2"}, "assumptions": {"R2"}, "spec": {"R2"}, "console": {"R1"}, "runners": {"R4"},
        "data_all": {"R4"}, "models": {"R4"}, "projects": {"R4"}, "itdata": {"R4"}, "outputs": {"R4"}}


class RubricTest(unittest.TestCase):
    def test_FR_CLR1_AC_1_every_view_is_scored_on_seven_criteria_and_none_falls_below_its_floor(self):
        views = json.loads((REPO_ROOT / "cockpit" / "ui_map.json").read_text(encoding="utf-8"))["views"]
        rows = view_rubric.score()
        self.assertEqual({r["view"] for r in rows}, {v["id"] for v in views})
        self.assertEqual(len(view_rubric.CRITERIA), 7)
        for r in rows:
            self.assertEqual(sorted(r["met"] + r["missing"]), sorted(view_rubric.CRITERIA), r["view"])
            self.assertGreaterEqual(r["score"], FLOOR.get(r["view"], 7), f"{r['view']} got less clear: {r['missing']}")
            core = set(r["missing"]) & {"R1", "R2", "R4"}
            self.assertLessEqual(core, GAPS.get(r["view"], set()), f"{r['view']} misses {core}")
            self.assertEqual(view_rubric.fix(r), view_rubric.FIXES[r["missing"][0]] if r["missing"] else None)
        scores = [r["score"] for r in rows]
        self.assertEqual(scores, sorted(scores), "least clear first")

    def test_FR_CLR1_AC_1_the_tool_prints_the_table_or_json_and_writes_nothing(self):
        sys.path.insert(0, str(REPO_ROOT / "tools"))
        import view_rubric as tool

        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(tool.main(["--json", "--view", "checks"]), 0)
        rows = json.loads(out.getvalue())
        self.assertEqual(rows[0]["view"], "checks")
        self.assertIn("fix", rows[0])
        out = io.StringIO()
        with redirect_stdout(out):
            tool.main([])
        self.assertIn("/7  ", out.getvalue())

    def test_FR_CLR1_AC_3_the_clarity_card_is_on_insights_for_the_developer_and_the_ai_architect(self):
        js = (REPO_ROOT / "cockpit" / "static" / "view_clarity.js").read_text(encoding="utf-8")
        page = (REPO_ROOT / "cockpit" / "static" / "insights.js").read_text(encoding="utf-8")
        self.assertIn('from "./view_clarity.js"', page)
        self.assertIn('"data-control": "view_clarity"', js)
        self.assertIn('["developer", "ai_architect"]', js)
        self.assertIn("/api/views/clarity", js)
        synonyms = {s for c in json.loads((REPO_ROOT / "cockpit" / "ui_map.json").read_text(encoding="utf-8"))[
            "controls"] if c["id"] == "view_clarity" for s in c["synonyms"]}
        self.assertTrue({"clarity", "unclear view"} <= synonyms)


class ChatTest(FactoryTestCase):
    def test_FR_CLR1_AC_2_ask_rihma_says_what_a_view_misses_and_proposes_filing_it(self):
        p = self.new(title="Orders")
        one = view_rubric_chat.answer(self.factory, "how clear is the Health view?", p, "developer")
        self.assertEqual(one["by"], "rule")
        self.assertIn("clarity criteria", one["answer"])
        row = view_rubric.score(view_rubric.find("health", True)["id"])[0]
        if row["missing"]:
            self.assertEqual(one["propose"][0]["args"]["op"], "report_feedback")
            self.assertIn("Next step:", one["answer"])
        which = view_rubric_chat.answer(self.factory, "which views are unclear?", p, "ai_architect")
        self.assertIn("least clear first", which["answer"])
        least = view_rubric.score()[0]
        self.assertIn(least["label"], which["answer"])
        here = view_rubric_chat.answer(self.factory, "why is this view confusing?", p, "developer", view="checks")
        self.assertIn(view_rubric.score("checks")[0]["label"], here["answer"])
        self.assertIsNone(view_rubric_chat.answer(self.factory, "how are the builds going", p, "developer"))


class RouteTest(CockpitTestCase):
    def test_FR_CLR1_AC_3_the_clarity_route_reads_files_only(self):
        status, out, _ = self.call("GET", "/api/views/clarity")
        self.assertEqual((status, out["scope"]), (200, "platform"))
        self.assertEqual(out["unclear"], sum(1 for r in out["views"] if r["missing"]))
        self.assertTrue(all("fix" in r for r in out["views"]))


if __name__ == "__main__":
    unittest.main()
