"""FR-PRT1-AC-7 (CO-4) in a real browser (headless Chrome; the integrator runs it, tests/pru_ui_base.py).

A Claude Code session worked in a clone of Tool loans' repository that no project claims. Tool loans' Start here then
has one also line, the same words Ask Rihma says, with Take me there to Projects, Folders no project claims. Dark at
1440 px, then light at 390 px; no console error, failed request or CSP violation, every control named, nothing too
wide.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from pru_ui_base import PruUiCase  # noqa: E402

from kernel import project_origin  # noqa: E402
from kernel import unclaimed_folders as uf  # noqa: E402
from kernel.lanes import GIT_ID  # noqa: E402
from kernel.source_guard import ROOTS_ENV  # noqa: E402

ORIGIN = "https://github.com/example-org/tool-loans.git"


def _repo(path: Path) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "README.md").write_text(path.name, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "start"], cwd=path, check=True)
    subprocess.run(["git", "remote", "add", "origin", ORIGIN], cwd=path, check=True)
    return path


class StartHereUnclaimedUiTest(PruUiCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        main = _repo(cls.tmp / "work" / "tool-loans")
        clone = _repo(cls.tmp / "laptop-copy" / "tool-loans-hotfix")
        cls.project.update_meta(upstream=str(main))
        user = cls.tmp / "user"
        folder = user / ".claude" / "projects" / "c-hotfix"
        folder.mkdir(parents=True)
        rows = [{"type": "user", "cwd": str(clone), "message": {"content": "hi"}}]
        (folder / "s1.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        for p in (mock.patch.dict(os.environ, {ROOTS_ENV: str(cls.tmp), "APPDATA": str(cls.tmp / "appdata")}),
                  mock.patch.object(uf, "temporary", lambda norm: False), mock.patch("pathlib.Path.home", return_value=user)):
            p.start()
            cls.addClassCleanup(p.stop)
        project_origin.clear_cache()

    def test_FR_PRT1_AC_7_start_here_says_the_unclaimed_folders_with_take_me_there_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("the also line, dark and wide")
        self.open_view(pid, "overview", ".start-here .sh-also", "Start here's also line")
        line = self.text(".start-here .sh-also")
        self.assertIn("belong to no project", line)
        self.assertNotIn(" 0 folder", line)
        self.fits()
        self.step("Take me there, light and narrow")
        self.light_and_narrow()
        self.open_view(pid, "overview", ".start-here .sh-also", "Start here's also line")
        b.click('[data-key="sh-also:unclaimed_folder"]', what="Take me there")
        b.wait("location.hash.startsWith('#/projects')", "Projects")
        b.wait("!!document.querySelector('[data-control=\"unclaimed_folder\"]')", "Folders no project claims")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
