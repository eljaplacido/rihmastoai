"""FR-MCH1-AC-9 and FR-MCH2-AC-7 in a real browser (headless Chrome over DevTools, as tests/test_ui_drive.py).

A laptop is a folder of the test reached through tests/fake_ssh.py (the person's ssh is never run; host ``sleepy`` is a
machine that is off). An adopted project whose official copy is on the laptop shows the Official copy card (machine,
path, read time, head, branches, commits) and the Work in progress card read over ssh; Read now shows its steps live,
then a commit made on the laptop; with the laptop not answering the card says not measured, last seen, the last
reading greyed and Test connection. The New project dialog's Another machine checks a folder there, and Change moves the
official copy to another machine after Check and back, refusing a machine that does not answer. Dark at 1440 px, then
light at 390 px; after every step no console error, failed request or CSP violation, every control named, nothing
wider than the screen. Skipped when Chrome is not installed.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import mch_fakes as F  # noqa: E402
import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from factory_fakes import isolated_routing  # noqa: E402
from test_ui_drive import Browser, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import machine_fetch, machines, project_origin, wip  # noqa: E402
from kernel.store import Factory  # noqa: E402

CARD = "document.querySelector('.copy-card')"
WIP = "document.querySelector('.wip-card')"


class MachineCopyUiTest(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-mch-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        wip._cache.clear()
        project_origin.clear_cache()
        self.root = self.tmp / "machines"
        patcher = mock.patch.dict(os.environ, {"RIHMA_SSH_PROGRAM": json.dumps(F.FAKE),
                                               "FAKE_SSH_ROOT": str(self.root)})
        patcher.start()                                        # the cockpit and its jobs read through the fake ssh
        self.addCleanup(patcher.stop)
        self.factory = Factory(self.tmp / "home")
        self.factory.new_project("Old intranet", maturity="demo", mode="mixed")   # past the first-run choice
        self.repo = F.machine_repo(self.root, "laptop", "C:/work/game")
        F.git(self.repo, "checkout", "-q", "-b", "feature")
        F.commit(self.repo, "src/level.py", "LEVEL = 2\n", "a second level")
        F.git(self.repo, "checkout", "-q", "main")
        F.uncommitted(self.repo, modified=1, untracked=2)
        F.register(self.factory, "laptop", "dana@laptop", os_="windows", agents=["claude-code"])
        server = F.there(self.root, "build-server", "/srv/game")
        server.parent.mkdir(parents=True)
        subprocess.run(["git", "clone", "-q", str(self.repo), str(server)], check=True, capture_output=True)
        F.register(self.factory, "build-server", "ci@build-server")
        F.register(self.factory, "sleepy-box", "sleepy")
        self.project = F.adopt_from(self.factory, "Game", "machine:laptop:C:/work/game")
        machine_fetch.refresh(self.project, force=True)
        self.server, self.bootstrap = make_server(self.factory, 0)   # Read now runs as a real job
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def overview(self) -> str:
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.project.pid}/overview"})
        b.wait(f"!!{CARD} && !!{WIP}", "the Official copy and Work in progress cards")
        b.eval(f"{CARD}.scrollIntoView({{block: 'center'}})")
        return b.eval(f"{CARD}.textContent")

    def test_FR_MCH1_AC_9_the_official_copy_card_in_chrome_dark_wide_and_light_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("overview, dark, 1440")
        card = self.overview()
        for words in ("Official copy", "laptop", "C:/work/game", "read over ssh", "Read ", "main", "feature",
                      "the game"):
            self.assertIn(words, card)
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"copy-branch:feature\"]')"))
        self.assertIn("Read over ssh from laptop", b.eval(f"{WIP}.textContent"))
        self.step("read now, dark, 1440")
        F.commit(self.repo, "src/new.py", "NEW = 1\n", "made on the laptop")
        b.click('[data-key="copy-read"]', what="Read now")
        b.wait("!!document.querySelector('[data-key=\"copy-progress\"]')", "the live steps")
        self.assertIn("Testing the connection", b.eval("document.querySelector('[data-key=\"copy-progress\"]')"
                                                       ".textContent"))
        b.wait(f"{CARD} && {CARD}.textContent.includes('made on the laptop')", "the commit made on the laptop")
        self.step("offline, dark, 1440")
        machines.add(self.factory, {"name": "laptop", "reach": "ssh", "address": "dana@sleepy", "os": "windows"},
                     person="Ilkka Example", persona="it")
        b.click('[data-key="copy-read"]', what="Read now")
        b.wait(f"{CARD} && {CARD}.textContent.includes('Not measured')", "not measured")
        card = b.eval(f"{CARD}.textContent")
        self.assertIn("Last seen", card)
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"reach:laptop\"]')"))
        b.wait(f"{WIP} && !!document.querySelector('[data-key=\"wip-last\"]')", "the last reading, greyed")
        self.step("light, 390")
        self.theme("light", "Light")
        self.narrow()
        card = self.overview()
        self.assertIn("Not measured", card)
        self.step("done")
        self.assertEqual(json.loads(json.dumps(b.problems)), [])

    def test_FR_MCH2_AC_7_adopt_from_a_machine_and_move_the_official_copy_in_chrome(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("new project, another machine, dark, 1440")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/projects"})
        b.click('[data-control="new_project"]', text="New project", what="New project")
        b.click('[data-key="np-start:existing"]', what="An existing project")
        b.click('[data-key="np-where:machine"]', what="Another machine")
        b.wait("!!document.querySelector('#np-machine-path')", "the machine's fields")
        b.eval("(() => { const s = document.querySelector('#np-machine'); s.value = 'laptop';"
               " s.dispatchEvent(new Event('input')); const p = document.querySelector('#np-machine-path');"
               " p.value = 'C:/work/game'; p.dispatchEvent(new Event('input')); })()")
        b.click('[data-key="np-machine-check"]', what="Check")
        b.wait("!!document.querySelector('[data-key=\"copy-probe\"]')", "the check's result")
        said = b.eval("document.querySelector('[data-key=\"copy-probe\"]').textContent")
        self.assertIn("git working copy on main", said)
        self.assertIn("not committed", said)
        self.step("change official copy, dark, 1440")
        b.key("Escape", 27)                                    # the New project dialog is closed first
        b.wait("!document.querySelector('#modal').open", "the dialog closed")
        self.overview()
        b.click('[data-key="copy-change"]', what="Change official copy")
        for name, path, ok in (("sleepy-box", "/srv/game", False), ("build-server", "/srv/game", True)):
            b.eval("(() => { const s = document.querySelector('#copy-machine'); s.value = '" + name + "';"
                   " s.dispatchEvent(new Event('input')); const p = document.querySelector('#copy-path');"
                   " p.value = '" + path + "'; p.dispatchEvent(new Event('input')); })()")
            b.click('[data-key="copy-check"]', what="Check it")
            b.wait("!!document.querySelector('[data-key=\"copy-probe\"]')", "the check")
            self.assertEqual(b.eval("document.querySelector('[data-key=\"copy-set\"]').disabled"), not ok)
        b.click('[data-key="copy-set"]', what="Make it official")
        b.wait(f"{CARD} && {CARD}.textContent.includes('build-server')", "the copy moved")
        self.step("and back, light, 390")
        self.theme("light", "Light")
        self.narrow()
        self.overview()
        for attempt in range(3):   # the page may draw the card again once the move's own read ends: open it again
            b.click_until('[data-key="copy-change"]', "!!document.querySelector('#copy-path')", "the change form")
            b.eval("(() => { const s = document.querySelector('#copy-machine'); s.value = 'laptop';"
                   " s.dispatchEvent(new Event('input')); const p = document.querySelector('#copy-path');"
                   " p.value = 'C:/work/game'; p.dispatchEvent(new Event('input')); })()")
            b.click('[data-key="copy-check"]', what="Check it")
            try:
                b.wait("document.querySelector('[data-key=\"copy-set\"]') && "
                       "!document.querySelector('[data-key=\"copy-set\"]').disabled", "Make it official enabled",
                       timeout=15.0)
                break
            except AssertionError:
                if attempt == 2:
                    raise
                b.problems.clear()
        b.click('[data-key="copy-set"]', what="Make it official")
        b.wait(f"{CARD} && {CARD}.textContent.includes('Where it lived before')", "the history")
        self.step("done")
        self.assertEqual(json.loads(json.dumps(b.problems)), [])


if __name__ == "__main__":
    unittest.main()
