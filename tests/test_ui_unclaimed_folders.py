"""FR-PRT1-AC-6 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

Projects: "Folders no project claims" lists a clone of Tool loans' repository that a Claude Code session worked in
(likely Tool loans: its repository has the same origin) and a repository beside Tool loans' folder. Adopt as a new
project opens New project on An existing project with that folder filled in the dialog's own field. Add as a part of
Tool loans adds the clone, signed, and it leaves the list; Not a project on the other is signed and recorded, and it
is not asked about again. Dark at 1440 px, then light at 390 px; after every step no console error, failed request or
CSP violation, every control named, nothing wider than the screen. Skipped when Chrome is not installed.
"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
import test_unclaimed_folders as tu  # noqa: E402  (its fixtures; a module, so its tests are not run from here)
from test_ui_drive import PERSON  # noqa: E402

from kernel import project_origin, project_parts  # noqa: E402
from kernel import unclaimed_folders as uf  # noqa: E402
from kernel.local_agents import _norm  # noqa: E402
from kernel.source_guard import ROOTS_ENV  # noqa: E402


class UnclaimedFoldersUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        work = cls.tmp / "work"
        main = tu.repo(work / "tool-loans", tu.ORIGIN)
        cls.project.update_meta(upstream=str(main))
        cls.clone = tu.repo(cls.tmp / "elsewhere" / "tool-loans-hotfix", tu.ORIGIN)
        cls.beside = tu.repo(work / "old-scripts")
        user, appdata = cls.tmp / "user", cls.tmp / "appdata"
        tu.session(user, "c-elsewhere", cls.clone)
        cls.patches = [mock.patch.dict(os.environ, {ROOTS_ENV: str(cls.tmp), "APPDATA": str(appdata),
                                                    "XDG_CONFIG_HOME": str(appdata)}),
                       mock.patch("pathlib.Path.home", return_value=user),
                       mock.patch.object(uf, "temporary", lambda norm: False)]
        for p in cls.patches:
            p.start()
            cls.addClassCleanup(p.stop)
        project_origin.clear_cache()

    def row(self, path: Path) -> str:
        return json.dumps(f'[data-key="unc:{_norm(path)}"]')

    def test_FR_PRT1_AC_6_add_a_folder_as_a_part_and_say_another_is_not_a_project_in_chrome(self):
        b = self.browser
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the folders no project claims, dark and wide")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/projects"})
        b.wait(f"!!document.querySelector({self.row(self.clone)})", "the clone in Folders no project claims")
        said = b.eval(f"document.querySelector({self.row(self.clone)}).textContent")
        self.assertIn("Likely Tool loans", said)
        self.assertIn("same origin", said)
        self.assertTrue(b.eval(f"!!document.querySelector({self.row(self.beside)})"))
        self.fits()
        self.step("Adopt as a new project: New project opens on An existing project, its folder filled")
        b.click(f'[data-key="unc-adopt:{_norm(self.beside)}"]', what="Adopt as a new project")
        folder = json.dumps(_norm(self.beside))
        b.wait(f"(document.querySelector('#modal [data-control=\"adopt_project\"]') || {{}}).value === {folder}",
               "the modal's folder holds the path")
        self.assertFalse(b.eval("[...document.querySelectorAll('main [data-control=\"adopt_project\"]')]"
                                ".some((x) => 'value' in x && x.value)"))       # no row's button was written to
        b.key("Escape", 27)
        b.wait("!document.querySelector('#modal [data-control=\"adopt_project\"]')", "New project closed")
        self.step("Add as a part of Tool loans")
        b.click(f'[data-key="unc-part:{_norm(self.clone)}"]', what="Add as a part of Tool loans")
        self.toast("is now a part of Tool loans", "the part added")
        b.wait(f"!document.querySelector({self.row(self.clone)})", "the clone claimed, gone from the list")
        parts = project_parts.status(self.factory.project(self.project.pid))
        self.assertIn(_norm(self.clone), {_norm(r["path"]) for r in parts})
        self.step("Not a project, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click(f'[data-key="unc-dismiss:{_norm(self.beside)}"]', what="Not a project")
        self.toast("is not asked about again", "the folder dismissed")
        b.wait(f"!document.querySelector({self.row(self.beside)})", "the folder gone from the list")
        kept = uf.dismissed(self.factory)
        self.assertEqual((kept[-1]["norm"], kept[-1]["by"]), (_norm(self.beside), PERSON))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
