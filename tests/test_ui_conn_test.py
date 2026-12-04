"""FR-RCH3-AC-7 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

Settings, Machines: me@laptop is typed and tested before Add (its key is refused: the fix and the drafted ask show),
and after Add the machine's row shows it as tested. New project, An existing project: a typed repository address
reads Needs a fix (private), and changing the value clears the result. An adopted project's Watching card tests its
upstream. Dark at 1440 px, then light at 390 px; after every step no console error, failed request or CSP violation,
every control named, nothing wider than the screen. No real ssh, git or network runs: kernel/conn_test.py's probes
are fakes (tests/conn_fakes.py). Skipped when Chrome is not installed.
"""

import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import conn_fakes as cf  # noqa: E402
import rpj_fixture as fx  # noqa: E402
import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from factory_fakes import isolated_routing  # noqa: E402
from test_ui_drive import PERSON, Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import adopt, conn_test, reach  # noqa: E402
from kernel.source_guard import ROOTS_ENV  # noqa: E402
from kernel.store import Factory  # noqa: E402


def has(selector: str, text: str) -> str:
    """A wait expression: the element's text holds ``text`` (an element not drawn yet holds nothing)."""
    el = f"document.querySelector({json.dumps(selector)})"
    return f"!!{el} && {el}.textContent.includes({json.dumps(text)})"


class ConnTestUiTest(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-conn-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        inside = self.tmp / "code"
        self.factory = Factory(self.tmp / "home")
        conn_test.forget()
        self.addCleanup(conn_test.forget)
        probes, self.calls = cf.probes(ssh="auth_denied", git="repo_private")
        for patch in (mock.patch.object(conn_test, "PROBES", probes),
                      mock.patch.object(reach, "public_key", return_value=("/k.pub", cf.KEY)),
                      mock.patch.dict(os.environ, {ROOTS_ENV: str(inside)})):
            patch.start()
            self.addCleanup(patch.stop)
        src = fx.repo(inside / "webshop", {"README.md": "# Webshop\n\nA small shop.\n"})
        self.adopted = adopt.adopt(self.factory, "Webshop", source=str(src), intent="monitor", person=PERSON,
                                   persona="developer", suite_timeout=60)
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def go(self, route: str, ready: str, what: str) -> None:
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        self.browser.wait(ready, what)

    def choose(self, selector: str, value: str) -> None:
        self.browser.eval(f"(() => {{ const s = document.querySelector({json.dumps(selector)}); s.value = "
                          f"{json.dumps(value)}; s.dispatchEvent(new Event('change', {{bubbles: true}})); return true; }})()")

    def machines(self) -> None:
        self.go("#/settings", "!!document.querySelector('#set-machines-h')", "the Machines card")
        self.browser.eval("document.querySelector('#mc-address').scrollIntoView({block: 'center'})")

    def try_machine(self, name: str) -> None:
        b = self.browser
        b.type("#mc-name", name)
        self.choose("#mc-reach", "ssh")
        b.type("#mc-address", "me@" + name)
        self.choose("#mc-os", "windows")
        b.type("#mc-agents", "claude-code")
        b.click('[data-key="conn-test:machine.address"]', what="Test connection beside Address")
        b.wait(has('[data-key="conn-result:machine.address"]', "Needs a fix"), "the result")
        result = b.eval("document.querySelector('[data-key=\"conn-result:machine.address\"]').textContent")
        for words in ("refuses this machine's key", "administrators_authorized_keys", "Ask the agent on " + name,
                      "Saved for all projects", "You can save it now"):
            self.assertIn(words, result)
        self.assertEqual(b.eval("document.querySelector('#mc-address').getAttribute('aria-describedby')"),
                         b.eval("document.querySelector('[data-key=\"conn-result:machine.address\"]').id"))

    def test_FR_RCH3_AC_7_test_connection_beside_typed_fields_in_chrome_dark_wide_and_light_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("machines: test before add, dark, 1440")
        self.machines()
        self.assertTrue(b.eval("document.querySelector('[data-key=\"conn-test:machine.address\"]').disabled"))
        self.try_machine("laptop")
        b.click('[data-key="mc-add"]', what="Add the machine")
        b.wait(has(".mc-list", "laptop"), "the laptop in the list")
        b.wait(has('[data-key="part:laptop:conn:tested"]', "needs a fix"), "the machine shown as tested")

        self.step("new project: a repository address, dark, 1440")
        b.eval("location.hash = '#/projects'; true")
        b.click('[data-control="new_project"]', text="New project", what="New project")
        b.wait("!!document.querySelector('form.np-form')", "the New project dialog")
        b.click('[data-key="np-start:existing"]', what="Start from: An existing project")
        b.type('form.np-form input[aria-label="Title"]', "Orders")
        repo = "form.np-form .np-part:not([hidden]) input[maxlength=\"2000\"]"
        b.type(repo, "https://gitlab.example.com/org/orders.git")
        b.click('[data-key="conn-test:adopt.source"]', what="Test the folder or address")
        b.wait(has('[data-key="conn-result:adopt.source"]', "Needs a fix"), "Needs a fix")
        self.assertIn("private", b.eval("document.querySelector('[data-key=\"conn-result:adopt.source\"]')"
                                        ".textContent"))
        b.type(repo, "https://gitlab.example.com/org/orders-api.git")
        b.wait(has('[data-key="conn-result:adopt.source"]', "The address changed: test again"), "the result cleared")
        self.assertNotIn("Needs a fix", b.eval("document.querySelector('[data-key=\"conn-result:adopt.source\"]')"
                                               ".textContent"))
        b.key("Escape", 27)                                     # the New project dialog closes
        b.wait("!document.querySelector('#modal').open", "the dialog closed")

        self.step("watching: test the upstream, dark, 1440")
        self.go(f"#/p/{self.adopted.pid}/overview", "!!document.querySelector('#adopted-watch-h')", "Watching")
        b.click('[data-key="conn-test:watch.upstream"]', what="Test the upstream")
        b.wait(has('[data-key="conn-result:watch.upstream"]', "Works"), "the upstream works")
        self.assertIn("This project only", b.eval(
            "document.querySelector('[data-key=\"conn-result:watch.upstream\"]').textContent"))

        self.step("light, 390")
        self.theme("light", "Light")
        self.narrow()
        self.machines()
        self.try_machine("build-box")          # a name the fake resolver knows
        self.go(f"#/p/{self.adopted.pid}/overview", "!!document.querySelector('#adopted-watch-h')", "Watching, narrow")
        b.click('[data-key="conn-test:watch.upstream"]', what="Test the upstream, narrow")
        b.wait(has('[data-key="conn-result:watch.upstream"]', "Works"), "the upstream works, narrow")
        self.step("done")
        self.assertEqual(b.problems, [])
        self.assertTrue(self.calls.git)                         # the repository address went through the fake git
