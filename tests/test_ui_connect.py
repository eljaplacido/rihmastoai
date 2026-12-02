"""FR-CNX1-AC-7 in a real browser (headless Chrome over the DevTools protocol): what is connected and what is needed.

A fixture home (tests/connect_fakes.py): a project whose code comes from a machine over ssh that is not in the
machines list, a project on GitHub, and a project folder with Rihmasto's hooks beside the person's own. Integrations
and data leads with the counts, the matrix of every project against what it needs and what is needed first: a cell
opens its reason and fix in the drill drawer; Fix on the projects registers the machine after one confirmation and
the machine's cell turns to not tested; Test on the machine keeps its result (the ssh test is a stand-in that says
the connection is refused); a connection's name opens who set it up and its record. A project's own view shows its
row; Settings starts with the one line; Runners lists the machine; Models shows each role's last Test and Not
priced. Dark at 1440 px, then light at 390 px; after every step no console error, failed request or CSP violation,
every control named, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import connect_fakes as cf  # noqa: E402
import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from test_ui_drive import PERSON, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import connect_items, connect_needs, itdata, machines, project_origin  # noqa: E402
from kernel.store import Factory  # noqa: E402


def refused(argv, timeout):
    """The ssh test's stand-in: nothing listens on the machine (no network is touched)."""
    return 255, "ssh: connect to host build-box port 22: Connection refused"


class ConnectUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-connect-")).resolve()
        cls.factory = Factory(cls.tmp / "home")
        cls.box = cls.factory.new_project("Tools on the box", mode="assume", maturity="demo")
        cf.origin_on_machine(cls.box)
        cls.hosted = cls.factory.new_project("Service on GitHub", mode="assume", maturity="demo")
        adopted = cls.hosted.read("adopted.json", {}) or {}
        cls.hosted.write("adopted.json", {**adopted, "origin": "https://github.com/acme/service.git"})
        cls.folder = cf.connected_folder(cls.box, cls.tmp, person="Aino")
        user_home = cls.tmp / "person-home"
        cls.patches = [mock.patch.object(connect_items, "cursor_file",
                                         lambda home=None: user_home / ".cursor" / "mcp.json"),
                       mock.patch("kernel.connect_items.shutil.which", return_value=None),
                       mock.patch("kernel.connect_actions.shutil.which", return_value=None),
                       mock.patch("kernel.reach._ssh_runner", refused),
                       mock.patch.dict("os.environ", {"GITHUB_TOKEN": "", "GH_TOKEN": ""})]
        for p in cls.patches:
            p.start()
        connect_needs.forget()
        project_origin.clear_cache()
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        for p in reversed(getattr(cls, "patches", [])):
            p.stop()
        connect_needs.forget()
        super().tearDownClass()

    def go(self, route: str, ready: str, what: str, timeout: float = 20.0) -> None:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        b.wait(ready, what, timeout=timeout)

    def connections(self) -> None:
        self.go("#/settings", "!!document.querySelector('[data-key=set-connect]')", "Settings")
        self.go("#/connections", "!!document.querySelector('.cn-tiles') && !!document.querySelector('[data-id=cn-matrix] .nvs-grid')",
                "the IT view")

    def test_FR_CNX1_AC_7_connected_vs_needed_fix_test_and_drill_dark_light_wide_narrow(self):
        b, box = self.browser, self.box
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("every project against what it needs, dark and wide")
        self.connections()
        rows = b.eval("Array.from(document.querySelectorAll('[data-id=cn-matrix] .nvs-row')).map((a) => a.textContent)")
        self.assertIn("Tools on the box", rows)
        self.assertIn("Service on GitHub", rows)
        cols = b.eval("Array.from(document.querySelectorAll('[data-id=cn-matrix] .nvs-col-t')).map((c) => c.textContent)")
        for col in ("Where it lives", "Code host", "Models", "Claude Code"):
            self.assertIn(col, cols)
        page = b.eval("document.querySelector('#main').innerText")
        self.assertNotRegex(page, r"<[a-z]+>", "a placeholder such as <name> on the page")
        self.fits()
        self.step("a cell with nothing to do says so")
        b.click('[data-id=cn-matrix] .nvs-cell[aria-label^="Tools on the box · Code host"]', what="a not applicable cell")
        b.wait("!!document.querySelector('#td-drawer[open]')", "the drill drawer")
        self.assertIn("Nothing to do here.", b.eval("document.querySelector('#td-drawer').textContent"))
        b.click('#td-drawer [data-key="td:close"]', what="Close the drawer")
        self.step("a missing machine: the cell opens its reason and fix")
        b.click('[data-id=cn-matrix] .nvs-cell[aria-label^="Tools on the box · Where it lives"]',
                what="the missing machine's cell")
        b.wait("!!document.querySelector('#td-drawer[open]')", "the drill drawer")
        drawer = b.eval("document.querySelector('#td-drawer').textContent")
        self.assertIn("not in your machines list", drawer)
        self.assertIn("Fix it", drawer)
        b.click('#td-drawer [data-key="td:close"]', what="Close the drawer")
        group = b.eval("document.querySelector('[data-key^=\"cn-group:where:add build-box\"]').textContent")
        self.assertIn("Register the machine, then Test it", group)
        self.step("Fix it: register the machine on one confirmation")
        b.click('[data-key="cn-gfix:connect.register-machine.build-box"]', what="Fix on the project")
        b.wait("!!document.querySelector('#modal [data-key=\"fx-confirm\"]')", "the confirmation")
        self.assertIn("_factory/machines.json", b.eval("document.querySelector('#modal').textContent"))
        b.click('[data-key="fx-confirm"]', what="Apply")
        self.toast("1 applied", "the batch said")
        self.assertIsNotNone(machines.get(self.factory, "build-box"))
        b.wait("!!document.querySelector('[data-key=\"cn-gfix:connect.test-machine.build-box\"]')",
               "the machine now waits on its test")
        self.step("Test the machine: its result is kept and said")
        b.click('[data-key="cn-test:machine:build-box"]', what="Test on the machine")
        self.toast("did not pass", "the test said")
        kept = itdata.kept(self.factory, "health.json")["machine:build-box"]
        self.assertEqual((kept["ok"], kept["person"]), (False, PERSON))
        b.wait("document.querySelector('[data-id=cn-matrix] .nvs-cell[data-state=\"failing\"]') !== null", "the failing cell")
        self.step("a connection's name opens who set it up and its record")
        key = f"itd-open:agent:claude:{connect_items.folder_key(str(self.folder))}"
        b.click(f'[data-key="{key}"]', what="the coding agent's name")
        b.wait("!!document.querySelector('#td-drawer[open]')", "the connection's drawer")
        drawer = b.eval("document.querySelector('#td-drawer').textContent")
        self.assertIn("Aino", drawer)
        self.assertIn("settings.local.json", drawer)
        self.assertIn("L-", drawer)
        b.click('#td-drawer [data-key="td:close"]', what="Close the drawer")
        self.fits()
        self.step("the project's own view")
        self.go(f"#/p/{box.pid}/itdata", "document.querySelectorAll('[data-id=cn-matrix] .nvs-row').length === 1"
                " && !!document.querySelector('.itd-flow')", "the project's view, its own row")
        self.assertIn("Tools on the box", b.eval("document.querySelector('[data-id=cn-matrix] .nvs-row').textContent"))
        self.step("Runners: the machines list")
        self.go("#/runners", "!!document.querySelector('[data-key=\"cn-machine:build-box\"]')", "the machine on Runners")
        self.assertIn("Not reached", b.eval("document.querySelector('[data-key=\"cn-machine:build-box\"]').textContent"))
        self.step("Models: each role's last Test and Not priced")
        self.go("#/models", "!!document.querySelector('[data-key=\"mdl-status-line\"]') && !!document.querySelector('#mdl-unpriced-h')",
                "Models", timeout=40)
        self.assertIn("never tested", b.eval("document.querySelector('[data-key=\"mdl-status-line\"]').textContent"))
        self.step("audit only, then apply again")
        self.connections()
        b.click('[data-key="cn-mode:audit"]', what="Audit only")
        self.toast("audit only", "the mode said")
        b.wait("document.querySelector('[data-id=cn-needs]').textContent.includes('Audit only: Rihma traces')",
               "the audit-only note")
        self.assertEqual(b.eval("document.querySelectorAll('[data-key^=\"cn-gfix:\"], [data-key=\"cn-local\"],"
                                " [data-key^=\"cn-runner:\"], [data-key=\"cn-test-models\"]').length"), 0)
        b.click('[data-key="cn-mode:apply"]', what="Apply")
        self.toast("Rihma offers each fix", "the mode said")
        self.step("light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        self.connections()
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
