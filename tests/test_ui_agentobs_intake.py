"""FR-OBS2-AC-1..3 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

Agent observability on for an attached project, no external address set, step-level sessions kept in this computer's
intake (as OpenTelemetry or rihma_dev_report keep them) and a machine whose probe read only a summary. A developer
opens the Agent sessions view: the source chip says it is read from Rihmasto's intake, attributed by folder, and no
mapping card is drawn; sessions and rework are measured; failures, governance and trajectory are measured from the
step-level sessions and name the summary machine as not measured; the chain section says it is not measured. IT's
Settings card saves the marker names, the annotation key and the note, signed. Dark and light, 1440 and 390 wide;
every control named and with a data-key; nothing scrolls sideways; no console, request or CSP error. Skipped without
Chrome or git. Never run by the builder: the integrator runs it.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import test_agentobs_generic as generic  # noqa: E402
import test_ui_agentobs as ui  # noqa: E402  (a module: its own test class is not run from here)
import test_ui_shape_models as shaped  # noqa: E402  (its theme and narrow helpers)
from devlive_fakes import machine  # noqa: E402
from test_agentobs import attached, turn_on  # noqa: E402

from kernel import agentobs, devlive  # noqa: E402

UNNAMED = ("[...document.querySelectorAll('#main button, #main a.btn, #main input, #main select, #main textarea')]"
           ".filter((el) => !el.getAttribute('data-key') && !el.getAttribute('aria-label') && !el.id)"
           ".map((el) => el.outerHTML.slice(0, 80))")


class UiAgentObsIntakeTest(unittest.TestCase):
    UI = ui.UiAgentObsTest
    setUpClass = classmethod(UI.setUpClass.__func__)
    step, check, sign_in, persona = UI.step, UI.check, UI.sign_in, UI.persona
    theme, narrow = shaped.ShapeModelsUiTest.theme, shaped.ShapeModelsUiTest.narrow

    def setUp(self):
        self.UI.setUp(self)
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.tmp / "agents-home")})
        env.start()
        self.addCleanup(env.stop)
        devlive.clear_cache()

    def seed(self):
        p, folder = attached(self.factory, self.tmp)
        turn_on(p)
        here = devlive.this_name(self.factory)
        machine(self.factory, "build-server")
        cwd = str(folder)
        events = (generic.step_session("s-1", cwd, read_first=True, fail_then_fix=True)
                  + generic.step_session("s-2", cwd, read_first=False)
                  + generic.step_session("s-3", cwd, read_first=True))
        generic.keep(self.factory, here, events, "otlp", p.pid)
        generic.keep(self.factory, "build-server", generic.probe_session("p-1", "/home/dev/src/checkout"), "ssh",
                     p.pid)
        return p

    def test_FR_OBS2_AC_1_the_view_reads_the_intake_by_folder_with_its_not_measured_said_in_chrome(self):
        b = self.browser
        p = self.seed()
        self.step("a developer opens Agent sessions")
        self.sign_in("developer")
        b.eval(f"location.hash = '#/p/{p.pid}/agent_sessions'; true")
        b.wait("!!document.querySelector('.obs-bar') && !!document.querySelector('.obs-grid .viz')", "the sections")
        bar = b.eval("document.querySelector('.obs-bar').textContent")
        self.assertIn("Read from Rihmasto's intake · attributed by folder", bar)
        self.assertFalse(b.eval("!!document.querySelector('#obs-map')"), "no mapping card for the intake")
        text = b.eval("document.querySelector('#main').textContent")
        self.assertIn("the intake is a working buffer, not a hash-chained record", text)
        self.assertIn("build-server", text)                      # the summary machine, named as not measured
        self.assertEqual(b.eval(UNNAMED), [])
        self.check()
        for scheme, label in (("dark", "Dark"), ("light", "Light")):
            self.theme(scheme, label)
            self.assertLessEqual(b.eval("document.documentElement.scrollWidth - innerWidth"), 0)
            self.check()
        self.step("390 wide")
        self.narrow()
        self.assertLessEqual(b.eval("document.documentElement.scrollWidth - innerWidth"), 0)
        self.check()
        b.cmd("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False})
        b.wait("window.innerWidth === 1440", "wide screen restored")
        self.step("IT saves markers, annotation and note")
        self.persona("it")
        b.eval("location.hash = '#/settings'; true")
        b.wait("!!document.querySelector('#obs-markers')", "the agent observability settings")
        b.eval("document.querySelector('#obs-markers').value = '.agent/report.json'; "
               "document.querySelector('#obs-annotation').value = 'example.org/project'; "
               "document.querySelector('#obs-note').value = 'Ask IT for the relay token.'; true")
        b.click('[data-key="obs:save"]', what="Save agent observability settings")
        b.wait("document.querySelector('#status') && document.querySelector('#status').textContent.includes('signed')",
               "saved, signed")
        got = agentobs.settings(self.factory)
        self.assertEqual((got["markers"], got["annotation"], got["note"], got["persona"]),
                         ([".agent/report.json"], "example.org/project", "Ask IT for the relay token.", "it"))
        self.assertTrue(got["set_by"])
        self.check()


if __name__ == "__main__":
    unittest.main()
