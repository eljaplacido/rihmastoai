"""Charts that state their impact (FR-VIZ2, kernel/chart_impact.py): one "what it means" line per chart, by rule
from its own numbers; the APIs of the main charts carry it; Ask Rihma and Point & Ask answer with the same line.
"""

import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import chart_impact as ci  # noqa: E402

DEV = "developer"


class ImpactRuleTest(unittest.TestCase):
    def test_FR_VIZ2_AC_1_trend_share_threshold_and_not_enough_data_by_rule(self):
        up = ci.impact([10, None, 20], good="down", unit="EUR", window="in the last 7 days", fix="cost.fix")
        self.assertEqual(up["said"], "Up 100% in the last 7 days: from 10 EUR to 20 EUR (1 point not measured). "
                                     "That is the wrong direction: look at why.")
        self.assertEqual((up["tone"], up["fix"]), ("warning", {"id": "cost.fix", "label": "Fix it"}))
        down = ci.impact([20, 10], good="down", unit="tokens")
        self.assertEqual((down["tone"], down["fix"]), ("good", None))
        self.assertIn("Down 50%", down["said"])
        self.assertIn("Steady", ci.impact([100, 102])["said"])
        crossed = ci.impact([80, 120], good="down", threshold=100)
        self.assertTrue(crossed["said"].startswith("Crossed 100"))
        self.assertEqual(crossed["tone"], "warning")
        # a point not measured is never zero; fewer than two measured points say so
        self.assertEqual(ci.impact([None, None])["tone"], "nm")
        self.assertIn("not enough data to say yet", ci.impact([None, 5])["said"])
        self.assertNotIn("Down", ci.impact([5, None, None])["said"])
        b = ci.bars([("Shop", 30), ("Loans", 10), ("Old", None)], unit="tokens")
        self.assertEqual(b["said"], "Shop is the largest: 30 tokens, 75% of 40 tokens (1 not measured).")
        self.assertEqual(ci.bars([("A", None)])["tone"], "nm")


class ImpactApiTest(FactoryTestCase):
    def test_FR_VIZ2_AC_2_the_main_charts_apis_carry_their_impact(self):
        from kernel import agentops, insights, signal_view, work_balance
        from kernel.checks import health

        p = self.new(title="Equipment loans")
        view = agentops.build(self.factory, pid=p.pid, context=False)
        for key in ("cost", "tokens"):
            self.assertIn("said", view["impact"][key])
            self.assertEqual(view["impact"][key]["tone"], "nm")      # no run: nothing measured, never zero
        wb = work_balance.kept_read(self.factory, pid=p.pid)
        self.assertIn("said", wb["impact"])
        # Insights usage charts, Square signal volume, and Health carry server impact
        usage = insights.read(self.factory, "usage", window="30d")
        by_key = {c["key"]: c for c in usage["charts"]}
        self.assertIn("said", by_key["by_project"]["impact"])
        self.assertIn("said", by_key["by_model"]["impact"])
        sq = signal_view.square(self.factory)
        self.assertIn("said", sq["volume"]["impact"])
        self.assertEqual(sq["volume"]["impact"]["tone"], "nm")
        ph = health.project_health(p)
        fh = health.factory_health(self.factory)
        self.assertIn("said", ph["impact"])
        self.assertIn("said", fh["impact"])

    def test_FR_VIZ2_AC_3_ask_rihma_says_what_a_chart_means_with_take_me_there(self):
        p = self.new(title="Equipment loans")
        a = ci.answer(self.factory, "what does this chart mean? [chart: tokens] It says: \"...\"", p, DEV)
        self.assertTrue(a["answer"].startswith("Tokens of the AI helpers: "))
        self.assertEqual(a["navigate"], {"route": f"#/p/{p.pid}/agentops", "control": "agent_ops_drill"})
        self.assertEqual(a["propose"][-1]["action"], "open")
        a = ci.answer(self.factory, "what does this chart mean? It says: \"Shop is the largest: 30 tokens\"", p, DEV)
        self.assertIn("Shop is the largest", a["answer"])
        self.assertIsNone(ci.answer(self.factory, "what does this word mean?", p, DEV))
        # Natural named-chart phrasing (Finding 6 & Finding 8)
        for q, prefix in (
            ("what does the cost chart tell me?", "Cost of the AI helpers: "),
            ("what does the work chart mean?", "Where the work went: "),
            ("what is the impact of the cost chart?", "Cost of the AI helpers: "),
            ("what does the tokens by project chart say?", "Tokens by project: "),
            ("what does the tokens by model chart mean?", "Tokens by model: "),
            ("what does the signals chart mean?", "Signals arriving per week: "),
            ("what does the health chart mean?", "Health checks: "),
        ):
            ans = ci.answer(self.factory, q, p, DEV)
            self.assertIsNotNone(ans, q)
            self.assertTrue(ans["answer"].startswith(prefix), (q, ans["answer"]))


class ImpactChainTest(CockpitTestCase):
    def test_FR_VIZ2_AC_3_the_whole_chain_answers_the_chart_question(self):
        p = self.new(title="Equipment loans")
        status, out, _ = self.call("POST", "/api/assistant", {"question": "What does this chart mean? [chart: cost]",
                                                               "persona": DEV, "person": "Aino Example",
                                                               "project": p.pid})
        self.assertEqual(status, 200, out)
        self.assertTrue(out["answer"].startswith("Cost of the AI helpers"), out["answer"])
        for q, prefix in (("what does the cost chart tell me?", "Cost of the AI helpers"),
                          ("what does the work chart mean?", "Where the work went")):
            status, out, _ = self.call("POST", "/api/assistant", {"question": q, "persona": DEV,
                                                                   "person": "Aino Example", "project": p.pid})
            self.assertEqual(status, 200, (q, out))
            self.assertEqual(out["by"], "rule", (q, out))
            self.assertTrue(out["answer"].startswith(prefix), (q, out["answer"]))

    def test_FR_VIZ2_AC_4_the_page_draws_a_what_it_means_caption_and_point_and_ask_sends_the_chart(self):
        js = self.page_js()
        self.assertIn('"What it means: "', js)
        self.assertRegex(js, r'data-control"\s*:\s*"chart_impact"')
        self.assertIn("[chart: ", js)
        # Finding 7: derive('columns') never treats unmeasured points as 0
        src = Path(__file__).resolve().parents[1] / "cockpit/static/chart_impact.js"
        body = src.read_text(encoding="utf-8")
        stripped = "\n".join(l for l in body.splitlines() if not l.startswith("import "))
        stripped = stripped.replace("export function ", "function ")
        script = (stripped + "\n"
                  "const col = derive('columns', {series: [{key: 'a', label: 'A'}], "
                  "rows: [{label: 'd1', values: {a: 10}}, {label: 'd2', values: {a: null}}, {label: 'd3', values: {a: null}}]});\n"
                  "if (!col.said.includes('not enough data to say yet') || col.said.includes('Down')) { console.error('BAD_COL', col); process.exit(1); }\n"
                  "const col2 = derive('columns', {series: [{key: 'a', label: 'A'}], "
                  "rows: [{label: 'd1', values: {a: ''}}, {label: 'd2', values: {a: false}}, {label: 'd3', values: {a: 10}}]});\n"
                  "if (!col2.said.includes('not enough data to say yet')) { console.error('BAD_COL2', col2); process.exit(1); }\n"
                  "const st = derive('stack100', {series: [{key: 'a', label: 'A'}, {key: 'b', label: 'B'}], "
                  "rows: [{label: 'r1', values: {a: 10, b: null}}]});\n"
                  "if (!st.said.includes('1 not measured')) { console.error('BAD_STACK', st); process.exit(1); }\n")
        if shutil.which("node"):
            res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)


if __name__ == "__main__":
    unittest.main()
