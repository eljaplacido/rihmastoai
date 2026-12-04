"""FR-VIZ2-AC-4 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py): every chart
says what it means, and Point & Ask on a chart asks Rihma for it.

On a `rihmasto demo` home (agent runs, tasks, checks: charts on every page), Home, Agent operations, Insights and a
project's overview, Agent operations and Health are opened. Every figure of the chart kit (figure.viz) ends in a
"What it means" caption (the server's, else a neutral one from its own numbers), and Agent operations carries the
server's line for its cost. Then Point & Ask on a chart sends "What does this chart mean?" with the chart's caption
(and its key where the server states it), and Rihma answers. Dark at 1440 px and light at 390 px; after every step
no console error, failed request or CSP violation, every control named, nothing wider than the screen. Skipped
without Chrome. The builder does not run it (the integrator does).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_parity_base import ParityUiCase  # noqa: E402

from kernel.demo import build_demo  # noqa: E402
from kernel.store import Factory  # noqa: E402

READY = "!!document.querySelector('#grid, #main .card') && !document.querySelector('[aria-busy=\"true\"], .view-loading')"
# The chart kit's figures (cockpit/static/charts.js) carry their own caption; Agent operations' line chart carries
# its card's (agentops.js impactLine). Flows (dag.js), time lanes and heatmaps are diagrams, not charts of the kit.
KIT = "#main figure.viz:is(.columns, .bars, .stack100, .segbar, .waterfall, .smx-fig, .aol)"
CAP = "figcaption[data-control=\"chart_impact\"]"
SILENT = (f"[...document.querySelectorAll('{KIT}')]"
          f".filter((f) => !f.querySelector(':scope > {CAP}') && !(f.classList.contains('aol') && f.closest('.card')"
          f" && f.closest('.card').querySelector('{CAP}')))"
          ".map((f) => f.className + ': ' + f.textContent.slice(0, 60))")
COUNT = f"document.querySelectorAll('{KIT}').length"


class ChartImpactUiTest(ParityUiCase):
    def make_factory(self):
        demo = self.tmp / "demo"
        build_demo(demo, echo=lambda *a, **k: None)
        return Factory(demo)

    def pages(self) -> list[str]:
        pid = next(p.pid for p in self.factory.projects() if not p.pid.startswith("_"))
        return ["#/home", "#/agentops", "#/insights", f"#/p/{pid}/overview", f"#/p/{pid}/agentops",
                f"#/p/{pid}/checks"]

    def test_FR_VIZ2_AC_4_every_chart_ends_in_what_it_means_and_point_and_ask_sends_the_chart(self):
        b = self.browser
        for mode, label, narrow in (("dark", "Dark", False), ("light", "Light", True)):
            self.step(f"sign in as a developer, {mode}")
            self.sign_in("developer")
            self.theme(mode, label)
            if narrow:
                self.narrow()
            drawn = 0
            for route in self.pages():
                self.step(f"{route}, {mode}")
                self.open(route, READY, route)
                self.assertEqual(b.eval(SILENT), [], f"charts with no 'What it means' line on {route}")
                drawn += b.eval(COUNT)
            self.assertGreater(drawn, 0, "the demo draws charts")

            self.step(f"the server's line on Agent operations, {mode}")
            self.open("#/agentops", f"!!document.querySelector('{CAP}[data-impact=\"cost\"]')",
                      "the cost's What it means")
            self.assertIn("What it means:", b.eval(
                "document.querySelector('figcaption[data-impact=\"cost\"]').textContent"))

            self.step(f"Point & Ask on a chart, {mode}")
            if narrow:
                b.cmd("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1,
                                                             "mobile": False})
                b.wait("window.innerWidth === 1440", "wide screen for Point & Ask")
            self.open("#/home", f"{READY} && !!document.querySelector('{KIT}')", "a chart on Home")
            n = b.eval("document.querySelectorAll('#as-log .msg.bot').length")
            b.click("#inspect-fab", what="Point & Ask")
            b.wait("document.documentElement.classList.contains('inspect-mode')", "Point & Ask on")
            b.eval(f"document.querySelector('{KIT}').click(); true")
            asked = b.wait("(() => { const m = [...document.querySelectorAll('#as-log .msg.me')].pop();"
                           " return m && m.textContent.includes('What does this chart mean?') && m.textContent; })()",
                           "the chart's question in Ask Rihma")
            self.assertIn("It says:", asked)
            b.wait(f"document.querySelectorAll('#as-log .msg.bot').length > {n}"
                   " && !document.querySelector('.msg.bot:last-child .thinking')", "Rihma's answer")
            b.eval("document.querySelector('#as-close') && document.querySelector('#as-close').click(); true")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
