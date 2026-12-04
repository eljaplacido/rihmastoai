"""FR-ITD1-AC-9 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

A project's Integrations and data view carries "What the code connects to": Tool loans' code (a part, read where it
is) shows a Compose PostgreSQL, ORDERS_DB_URL in its example environment, a driver and a Redis cache its plan does
not declare. Declare on the ORDERS_DB row declares orders_db on the open plan, signed; Not an integration on the Redis
row, with a reason, is signed and remembered. Room bookings has no folder on this machine: its card says Not measured
with why and the next step, never that everything is declared. Dark at 1440 px, then light at 390 px; after every
step no console error, failed request or CSP violation, every control named, nothing wider than the screen. Skipped
when Chrome is not installed.
"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from platform_fakes import attach, orders_code  # noqa: E402
from test_integration_detect import IDEA, analyst  # noqa: E402
from test_ui_drive import PERSON  # noqa: E402

from kernel import integration_detect as detect  # noqa: E402
from kernel.intake import intake  # noqa: E402
from kernel.source_guard import ROOTS_ENV  # noqa: E402
from kernel.spec import make_spec  # noqa: E402


class IntegrationDetectUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.patches = [mock.patch.dict(os.environ, {ROOTS_ENV: str(cls.tmp)})]
        for p in cls.patches:
            p.start()
            cls.addClassCleanup(p.stop)
        intake(cls.project, IDEA, model=analyst(), requested_by="Aino")
        make_spec(cls.project, model=analyst())
        attach(cls.project, orders_code(cls.tmp / "orders-code"))

    def sign_in(self) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in page")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-developer"]', what="the developer persona")
        b.click("#pp-done", what="Done in the person menu")
        b.wait(f"document.querySelector('#pc-name').textContent === {json.dumps(PERSON)}", "the person chip")

    def row(self, key: str) -> str:
        return json.dumps(f'[data-key="itd:{key}"]')

    def open_view(self, pid: str) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/itdata"})
        b.wait("!!document.querySelector('[data-id=\"integrations_detected_declare\"]')",
               "What the code connects to")

    def test_FR_ITD1_AC_9_declare_and_dismiss_what_the_code_connects_to_in_chrome(self):
        b = self.browser
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("what the code connects to, dark and wide")
        self.open_view(self.project.pid)
        b.wait(f"!!document.querySelector({self.row('setting:ORDERS_DB')})", "the ORDERS_DB row")
        said = b.eval(f"document.querySelector({self.row('setting:ORDERS_DB')}).textContent")
        self.assertIn("ORDERS_DB_URL", said)
        self.assertIn(".env.example:1", said)
        self.assertNotIn("change-me", b.eval("document.querySelector('#main').textContent"))   # never a value
        self.fits()
        self.step("Declare orders_db on the open plan")
        b.click('[data-key="itd-declare:setting:ORDERS_DB"]', what="Declare")
        self.toast("Declared orders_db on the plan", "the declaration")
        b.wait(f"!document.querySelector({self.row('setting:ORDERS_DB')})", "the row gone: declared")
        spec = self.factory.project(self.project.pid).read("spec.json")
        self.assertIn("orders_db", [d["name"] for d in spec["integrations"]])
        self.step("Not an integration, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.wait(f"!!document.querySelector({self.row('image:redis')})", "the Redis row")
        b.eval(f"(() => {{ const i = document.querySelector({self.row('image:redis')} + ' input[aria-label^=\"Why\"]');"
               " i.value = 'a cache, not a data source'; i.dispatchEvent(new Event('input')); return true; })()")
        b.click('[data-key="itd-dismiss:image:redis"]', what="Not an integration")
        self.toast("is noted as not an integration", "the dismissal")
        b.wait(f"!document.querySelector({self.row('image:redis')})", "the Redis row gone")
        kept = detect.dismissed(self.factory.project(self.project.pid))
        self.assertEqual(kept["image:redis"]["by"], PERSON)
        self.fits()
        self.step("a project with no folder here: not measured, never all declared")
        self.open_view(self.other.pid)
        b.wait("!!document.querySelector('[data-key=\"itd-nm\"]')", "Not measured")
        text = b.eval("document.querySelector('[data-id=\"integrations_detected_declare\"]').textContent")
        self.assertIn("Not measured", text)
        self.assertNotIn("Everything the code shows", text)
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
