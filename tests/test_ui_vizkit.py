"""The chart and drawer kit (FR-VIZ1, F5) in a real browser: headless Chrome over the DevTools protocol, as
tests/test_ui_drive.py drives it, on the neutral fixture of tests/test_devboard.py.

A developer opens a project's Trace: above the list, its items as swim lanes over the window with a now rule, one
tab stop, the arrow keys moving between marks; Enter or a click opens the drill drawer (what happened, the trail of
the same task, the record, Open the task, Show in the list) and Escape gives the focus back to the mark. A failed
gate is a critical mark in the critical colour. Then the kit itself, on the same page: lanes with expected slots (a
missed one), a span cut by the window's edge, a hatched not-connected lane, a link and a table twin; a layered flow
that aggregates thirty nodes into their groups, draws a cycle's closing edge dashed, and lays out the same however
its input is ordered; small multiples on one scale; columns with a hatched series. Dark and light, 1440 and 390
pixels wide: nothing scrolls sideways, the drawer is at the side on a wide screen and a sheet from the bottom on a
phone, and no step leaves a console error, a failed request or a CSP violation.

Skipped when Chrome is not installed (``RIHMA_CHROME`` names another browser binary) or git is missing.
"""

import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_devboard import world  # noqa: E402
import test_ui_agentobs as obs  # noqa: E402  (the module, so its TestCase is not collected here again)
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

READY = ("!!document.querySelector('.view-body') && document.querySelector('.view-body').dataset.view === 'trace'"
         " && !document.querySelector('.view-body [aria-busy=\"true\"]') && !!document.querySelector('.dv-lanes .tl-m')")
MARKS = "[...document.querySelectorAll('.dv-lanes .tl-m')]"
DRAWER_OPEN = "!!document.querySelector('#td-drawer[open] #td-h')"
FOCUSED_MARK = "(document.activeElement && document.activeElement.dataset.mark) || null"

# The kit's own pieces, drawn on the page by its modules (the CSP allows a module from the page's own origin).
KIT = r"""(async () => {
  const tl = await import('/static/timelanes.js');
  const dg = await import('/static/dag.js');
  const ch = await import('/static/charts.js');
  const box = document.createElement('div');
  box.id = 'kit-fixture';
  document.querySelector('.view-body').prepend(box);
  const from = Date.parse('2026-11-20T00:00:00Z'), to = Date.parse('2026-11-22T00:00:00Z');
  const iso = (h) => new Date(from + h * 3600e3).toISOString();
  const lanes = tl.timelanes({ from, to, now: iso(40), table: true, label: 'Kit lanes',
    bands: [{ key: 'a', label: 'Automations' }, { key: 'b', label: 'Agents' }],
    rows: [{ key: 'run', band: 'a', label: 'Nightly tests', tail: 'daily', slots: [iso(2), { at: iso(26), missed: true }],
             marks: [{ id: 'R-1', at: iso(2), tone: 'good', label: 'passed' }, { id: 'R-2', at: iso(-5), end: iso(4), label: 'long run' },
                     { id: 'R-3', at: iso(-30), label: 'before the window' }, { id: 'R-4', at: iso(30), kind: 'diamond', hollow: true, tone: 'serious', label: 'asked' }]},
           { key: 'cc', band: 'b', label: 'Claude Code', off: { note: 'Not connected, last seen 3 days ago' } }],
    links: [{ from: { row: 'run', at: iso(30) }, to: { row: 'cc', at: iso(34) }, open: true }],
    legend: [{ tone: 'good', label: 'passed' }, { tone: 'nm', label: 'not measured' }] });
  const groups = ['plan', 'build', 'check', 'ship', 'watch'];
  const nodes = Array.from({ length: 30 }, (_, i) => ({ id: 'n' + String(i).padStart(2, '0'), label: 'Step ' + i, group: groups[i % 5] }));
  const edges = nodes.slice(1).map((n, i) => ({ from: nodes[i].id, to: n.id }));
  const flow = (ns, es) => dg.dag({ nodes: ns, edges: es, label: 'Kit flow', table: true });
  const f1 = flow(nodes, edges), f2 = flow(nodes.slice().reverse(), edges.slice().reverse());
  const ungrouped = dg.dag({ nodes: nodes.map((n) => ({ id: n.id, label: n.label })), edges });
  const smx = ch.smallMultiples([{ label: 'one', values: [1, 2, 3] }, { label: 'two', values: [3, 2, 9] }, { label: 'three', values: [4] }]);
  const cols = ch.columns({ series: [{ key: 'ok', label: 'passed', color: ch.STATUS_MARK.good }, { key: 'nm', label: 'not measured', hatch: true }],
    rows: [{ label: 'Mon', values: { ok: 3, nm: 2 } }, { label: 'Tue', values: { ok: 4, nm: 0 } }] });
  box.append(lanes, f1, f2, ungrouped, smx, cols);
  await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  const rgb = (v) => { const p = document.createElement('span'); p.style.color = v; document.body.append(p);
    const c = getComputedStyle(p).color; p.remove(); return c; };
  const layout = (f) => [...f.querySelectorAll('.dag-n')].map((n) => n.dataset.node + '@' + n.getAttribute('transform')).sort().join(';');
  const off = lanes.querySelector('.tl-track.off');
  const good = lanes.querySelector('.tl-m.st-good');
  const out = {
    marks: [...lanes.querySelectorAll('.tl-m')].map((m) => m.dataset.mark),
    cut: !!lanes.querySelector('.tl-span.cut-l[data-mark="R-2"]'),
    slots: lanes.querySelectorAll('.tl-slot').length, missed: lanes.querySelectorAll('.tl-slot.missed').length,
    hatched: getComputedStyle(off).backgroundImage.includes('repeating-linear-gradient'),
    offNote: off.textContent, link: lanes.querySelectorAll('.tl-link.open').length, now: lanes.querySelectorAll('.tl-now').length,
    bands: [...lanes.querySelectorAll('.tl-band')].map((b) => b.textContent), tabStops: lanes.querySelectorAll('.tl-m[tabindex="0"]').length,
    twinRows: lanes.querySelectorAll('.viz-twin tbody tr').length, legend: lanes.querySelectorAll('.legend li').length,
    goodColour: getComputedStyle(good).backgroundColor === rgb('var(--good-mark)') || getComputedStyle(good).backgroundColor,
    flowNodes: f1.querySelectorAll('.dag-n').length, flowNote: (f1.querySelector('.viz-note') || {}).textContent || '',
    same: layout(f1) === layout(f2), flowTabStops: f1.querySelectorAll('.dag-n[tabindex="0"]').length,
    flowTwin: f1.querySelectorAll('.viz-twin tbody tr').length, back: f1.querySelectorAll('.dag-e.back').length,
    ungrouped: ungrouped.querySelectorAll('.dag-n').length,
    more: [...ungrouped.querySelectorAll('.dag-t')].map((t) => t.textContent).filter((t) => t.startsWith('+')),
    defs: document.querySelectorAll('#vk-defs #vk-hatch').length,
    tiles: smx.querySelectorAll('.smx-t').length, lines: smx.querySelectorAll('.spark').length, flat: smx.querySelectorAll('.smx-none').length,
    hatchSeg: cols.querySelectorAll('.cseg.hatch').length,
  };
  return out;
})()"""


class UiVizKitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is needed for the project's repository")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-viz-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.clock = FixedClock()
        self.factory = Factory(self.tmp / "home", clock=self.clock)
        self.p = world(self)
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)

    def step(self, name: str) -> None:
        if self.browser.step != "start":
            self.check()
        self.browser.step = name

    def check(self) -> None:
        b = self.browser
        b.eval("1")
        time.sleep(0.3)
        self.assertEqual(b.problems, [], f"console errors or failed requests during '{b.step}'")
        self.assertEqual(b.violations(), [], f"CSP violations during '{b.step}'")
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            b.screenshot(self.shots / f"vizkit-{b.step.replace(' ', '-')}.png")

    sign_in = obs.UiAgentObsTest.sign_in
    persona = obs.UiAgentObsTest.persona

    def open_trace(self) -> None:
        b = self.browser
        b.eval("location.hash = '#/home'; true")
        b.wait("!!document.querySelector('#grid')", "home")
        b.eval(f"location.hash = '#/p/{self.p.pid}/trace'; true")
        b.wait(READY, "the trace with its lanes")
        time.sleep(0.3)

    def first_mark(self) -> str:
        b = self.browser
        b.eval(f"{MARKS}.find((m) => m.tabIndex === 0).focus(); true")
        return b.eval(FOCUSED_MARK)

    def test_FR_VIZ1_AC_1_the_trace_as_lanes_opens_the_drill_drawer_by_mouse_and_keyboard(self):
        b = self.browser
        self.step("the developer opens the trace")
        self.sign_in("developer")
        self.open_trace()
        marks = b.eval(f"{MARKS}.map((m) => m.dataset.mark)")
        items = b.eval("[...document.querySelectorAll('.dv-item')].map((i) => i.dataset.ref)")
        self.assertEqual(sorted(marks), sorted(items), "every item of the window is a mark, and nothing else")
        self.assertEqual(b.eval(f"{MARKS}.filter((m) => m.tabIndex === 0).length"), 1, "one tab stop")
        self.assertEqual(b.eval("document.querySelectorAll('.dv-lanes .tl-now').length"), 1, "the now rule")
        lanes = b.eval("[...document.querySelectorAll('.dv-lanes .tl-track')].map((t) => t.dataset.row)")
        self.assertIn("agent", lanes)
        self.assertIn("rihma", lanes)
        failed = b.eval("(() => { const m = document.querySelector('.dv-lanes .tl-m.st-critical');"
                        " const want = getComputedStyle(document.documentElement).getPropertyValue('--critical-mark').trim();"
                        " const probe = document.createElement('span'); probe.style.color = want; document.body.append(probe);"
                        " const rgb = getComputedStyle(probe).color; probe.remove();"
                        " return m && {id: m.dataset.mark, same: getComputedStyle(m).backgroundColor === rgb,"
                        " label: m.getAttribute('aria-label')}; })()")
        self.assertTrue(failed and failed["same"], failed)
        self.assertIn("failing", failed["label"])

        self.step("the keyboard moves along the lanes and opens the drawer")
        start = self.first_mark()
        b.key("ArrowDown", 40)   # to the next lane, at the nearest time
        down = b.eval(FOCUSED_MARK)
        self.assertTrue(down and down != start, (start, down))
        b.key("End", 35)   # to the lane's last mark, then back along it
        b.key("ArrowLeft", 37)
        moved = b.eval(FOCUSED_MARK)
        lane = b.eval("[...document.activeElement.parentElement.querySelectorAll('.tl-m')].map((m) => m.dataset.mark)")
        self.assertEqual(moved, lane[-2] if len(lane) > 1 else lane[0], lane)
        self.assertEqual(b.eval(f"{MARKS}.filter((m) => m.tabIndex === 0).map((m) => m.dataset.mark)"), [moved])
        b.key("Enter", 13)
        b.wait(DRAWER_OPEN, "the drill drawer")
        self.assertEqual(b.eval("document.querySelector('#td-h').textContent"), moved)
        self.assertEqual(b.eval("document.activeElement.dataset.key"), "td:close")
        self.assertIn('"kind"', b.eval("document.querySelector('#td-drawer .td-rec pre').textContent"))
        self.assertGreaterEqual(b.eval("document.querySelectorAll('#td-drawer .td-step').length"), 1)
        b.key("Escape", 27)
        b.wait("!document.querySelector('#td-drawer[open]')", "the drawer closed")
        self.assertEqual(b.eval(FOCUSED_MARK), moved, "the focus goes back to the mark")

        self.step("a click on the failed gate")
        b.click(f'.dv-lanes .tl-m[data-mark="{failed["id"]}"]', what="the failed gate's mark")
        b.wait(DRAWER_OPEN, "the drawer for the failed gate")
        steps = b.eval("[...document.querySelectorAll('#td-drawer .td-step')].map((s) => s.textContent)")
        self.assertGreaterEqual(len(steps), 3, steps)
        self.assertTrue(all("T-002" in s for s in steps if "Gate round" in s), steps)
        self.assertEqual(b.eval("document.querySelector('#td-drawer [data-key=\"td:open-task\"]').getAttribute('href')"),
                         f"#/p/{self.p.pid}/tasks/T-002")
        b.click('#td-drawer [data-key="td:in-list"]', what="Show in the list")
        b.wait("!document.querySelector('#td-drawer[open]')", "the drawer closed")
        b.wait(f"!!document.querySelector('.dv-item[data-ref=\"{failed['id']}\"] details[open]')", "the item open in the list")

        for scheme in ("dark", "light"):
            for width in (1440, 390):
                self.step(f"{scheme} {width}")
                b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": scheme}]})
                b.cmd("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1,
                                                             "mobile": width < 500})
                self.open_trace()
                self.assertEqual(b.eval("document.documentElement.dataset.theme"), scheme)
                b.eval("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
                self.assertLessEqual(b.eval("document.documentElement.scrollWidth - innerWidth"), 0, (scheme, width))
                # the layout viewport itself must not grow past the screen (a phone zooms out and fixed sheets slip)
                self.assertLessEqual(b.eval("innerWidth"), width, (scheme, width))
                spill = b.eval("(() => { const c = document.querySelector('.dv-lanes'), w = c.querySelector('.tl-wrap');"
                               " return [c.scrollWidth - c.clientWidth, w.scrollWidth - w.clientWidth]; })()")
                self.assertLessEqual(max(spill), 1, (scheme, width, spill))
                self.first_mark()
                b.key("Enter", 13)
                b.wait(DRAWER_OPEN, "the drawer")
                box = b.eval("(() => { const r = document.querySelector('#td-drawer').getBoundingClientRect();"
                             " return {left: r.left, right: r.right, bottom: r.bottom, width: r.width,"
                             " iw: document.documentElement.clientWidth, ih: document.documentElement.clientHeight}; })()")
                self.assertAlmostEqual(box["right"], box["iw"], delta=1, msg=box)
                if width < 500:
                    self.assertAlmostEqual(box["bottom"], box["ih"], delta=1, msg=box)
                    self.assertAlmostEqual(box["width"], box["iw"], delta=1, msg=box)
                else:
                    self.assertLessEqual(box["width"], 561, box)
                b.key("Escape", 27)
                b.wait("!document.querySelector('#td-drawer[open]')", "the drawer closed")
        self.check()

    def test_FR_VIZ1_AC_2_the_kit_draws_lanes_a_tamed_flow_and_small_multiples(self):
        b = self.browser
        self.step("the kit on the page")
        self.sign_in("developer")
        self.open_trace()
        k = b.eval(KIT)
        self.assertEqual(sorted(k["marks"]), ["R-1", "R-2", "R-4"], "a mark before the window is not drawn")
        self.assertTrue(k["cut"], "a span cut by the window's start says so")
        self.assertEqual((k["slots"], k["missed"]), (2, 1))
        self.assertTrue(k["hatched"], "a lane that is not connected is hatched")
        self.assertIn("Not connected, last seen 3 days ago", k["offNote"])
        self.assertEqual((k["link"], k["now"], k["tabStops"]), (1, 1, 1))
        self.assertEqual(k["bands"], ["Automations", "Agents"])
        self.assertEqual(k["twinRows"], 4, "the three marks in the window and the not-connected lane")
        self.assertEqual(k["legend"], 2)
        self.assertIs(k["goodColour"], True, k["goodColour"])
        self.assertEqual(k["flowNodes"], 5, "thirty nodes aggregated into their five groups")
        self.assertIn("30 items grouped into 5", k["flowNote"])
        self.assertTrue(k["same"], "the same layout however the input is ordered")
        self.assertEqual(k["flowTabStops"], 1)
        self.assertGreaterEqual(k["back"], 1, "the cycle's closing edge is drawn back")
        self.assertGreaterEqual(k["flowTwin"], 5)
        self.assertEqual(k["ungrouped"], 24)
        self.assertEqual(k["more"], ["+7 more"])
        self.assertEqual(k["defs"], 1)
        self.assertEqual((k["tiles"], k["lines"], k["flat"]), (3, 2, 1))
        self.assertEqual(k["hatchSeg"], 1)

        self.step("the flow by keyboard")
        b.eval("document.querySelector('#kit-fixture .dag .dag-n[tabindex=\"0\"]').focus(); true")
        first = b.eval("document.activeElement.dataset.node")
        b.key("ArrowRight", 39)
        self.assertNotEqual(b.eval("document.activeElement.dataset.node"), first)
        self.check()


if __name__ == "__main__":
    unittest.main()
