"""FR-STA1-AC-12, FR-STA1-AC-13, FR-GNP1-AC-8 and FR-LND2-AC-10: the Board reads where the code is newest, never proposes
a scan with nothing to read, and its next step does what Start here does (sweep SW-board-1, 3 and 4).

- a project adopted from a local clone whose origin is a machine over ssh (the ssh address is rewritten by git to a
  folder of the test, so nothing leaves this machine): when the origin was fetched and the clone is behind it, the
  scan, Ask Rihma and the Gnomon posture read the fetched origin and say the clone is behind, never "0 active" from
  the stale clone;
- a project with no folder on this computer: Ask Rihma never proposes a scan; a scan that read nothing is no picture
  ("which read no folder"), with adding a folder as the next step;
- the Board's "Do this now" for a fix Health has ready carries the fix, so its confirmation opens in place.

Every name is invented.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_sweep_overview import adopted, runner_fix  # noqa: E402

from kernel import adopt, organic_board, project_scan, status_area, status_chat, upstream_chat  # noqa: E402
from kernel.gnomon_posture.read import read as posture_read  # noqa: E402
from kernel.gnomon_posture.view import build as posture  # noqa: E402
from kernel.start_here_lead import lead  # noqa: E402

ADDRESS = "gpu-box:work/agents"
NOT_RUN = {"verdict": "not measured", "reason": "not run in this test", "meaning": "", "runs": []}
GIT = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
DEV = {"person": "Aino Example", "persona": "developer"}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


class FetchedOriginTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.origin = self.tmp / "on-the-gpu-box"
        self.origin.mkdir()
        git(self.origin, "init", "-q", "-b", "main")
        commit(self.origin, {"README.md": "# Agents\n", ".gnomon/policy.toml": "[guards]\nmode = 'warn'\n"}, "start")
        self.clone = self.tmp / "clone-here"
        git(self.tmp, "clone", "-q", str(self.origin), str(self.clone))
        with mock.patch("kernel.adopt.characterise", return_value=NOT_RUN):
            self.p = adopt.adopt(self.factory, "Agents", source=str(self.clone), intent="maintain", **DEV)
        self.p.write("adopted.json", self.p.read("adopted.json") | {"origin": ADDRESS})
        git(self.p.path("repo.git"), "config", f"url.{self.origin}.insteadOf", ADDRESS)
        self.newer = commit(self.origin, {"agent.py": "def run():\n    return 1\n",
                                          ".gnomon/policy.toml": "[guards]\nmode = 'enforce'\n"}, "agent on the box")
        adopt.sync(self.p)                       # fetched from the box; the clone here stays behind

    def test_FR_STA1_AC_12_the_scan_and_ask_read_the_fetched_origin_when_the_local_clone_is_behind(self):
        s = project_scan.scan(self.p, **DEV)
        root = s["roots"][0]
        self.assertEqual(root["label"], "main (fetched from its origin)")
        self.assertEqual(root["activity"]["last"]["id"], self.newer[:7])
        self.assertIn("is 1 commit(s) behind its origin gpu-box:work/agents", s["said"])
        self.assertIn("pull there before editing", s["said"])
        asked = status_chat.answer(self.factory, "what's the status of this project?", self.p, "developer")
        self.assertIn("behind its origin", asked["answer"])
        self.assertNotEqual(git(self.clone, "rev-parse", "HEAD"), self.newer)       # the clone is never touched

    def test_FR_GNP1_AC_8_the_posture_reads_the_fetched_origin_and_says_where_to_edit(self):
        got = posture_read(self.p)
        self.assertEqual(got["files"]["policy.toml"], {"guards": {"mode": "enforce"}})       # the box's, not the clone's
        v = posture(self.factory, self.p)
        self.assertIn("fetched from its origin", v["said"])
        self.assertIn("1 commit(s) behind its origin", v["said"])
        self.assertTrue(all(str(self.clone.resolve()) in s["where"] for s in v["suggestions"] if s.get("file")))

    def test_FR_STA1_AC_12_a_clone_as_new_as_its_origin_is_read_where_it_is(self):
        git(self.clone, "pull", "-q")
        s = project_scan.scan(self.p, **DEV)
        self.assertEqual(s["roots"][0]["label"], "main")
        self.assertNotIn("behind its origin", s["said"])


    def test_FR_STA1_AC_12_a_clone_working_on_a_branch_of_its_own_is_read_where_it_is(self):
        git(self.clone, "checkout", "-q", "-b", "try-it")         # its main is behind the box, its own work is not
        mine = commit(self.clone, {"try.py": "x = 1\n"}, "a try of my own")
        adopt.sync(self.p)
        s = project_scan.scan(self.p, **DEV)
        self.assertEqual(s["roots"][0]["label"], "main")
        self.assertEqual(s["roots"][0]["activity"]["last"]["id"], mine[:7])
        self.assertNotIn("behind its origin", s["said"])

    def test_FR_STA1_AC_12_ask_whether_it_is_up_to_date_names_the_clone_behind_its_origin(self):
        a = upstream_chat.answer(self.factory, "is it up to date?", self.p, "developer")
        clone = self.clone.resolve().as_posix()             # as adopted.json keeps it: resolved (never an 8.3 short path)
        self.assertIn(f"The local copy at {clone} is 1 commit(s) behind its origin {ADDRESS}", a["answer"])
        self.assertIn("pull there before editing", a["answer"])
        self.assertNotIn("main are never changed", a["answer"])          # main takes in an accepted upstream change


class NoFolderTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.factory.new_project("Tuning run")

    def test_FR_STA1_AC_13_with_no_folder_ask_never_proposes_a_scan_and_an_empty_scan_is_no_picture(self):
        self.assertEqual(project_scan.readable(self.p), [])
        for q in ("what's on the board", "what's the status of this project?"):
            a = status_chat.answer(self.factory, q, self.p, "developer")
            self.assertIn("has no folder on this computer to read", a["answer"], q)
            self.assertEqual(a["propose"], [], q)
            self.assertEqual(a["navigate"], {"route": f"#/p/{self.p.pid}/overview", "control": "parts"}, q)
        s = project_scan.scan(self.p, **DEV)
        self.assertEqual(s["confidence"], "nothing")
        a = status_chat.answer(self.factory, "what's on the board", self.p, "developer")
        self.assertIn("which read no folder", a["answer"])
        self.assertNotIn("high confidence", a["answer"])
        self.assertIn("Next step: add the folder the project lives in", a["answer"])
        self.assertEqual(a["navigate"]["control"], "parts")


    def test_FR_STA1_AC_13_health_the_board_and_the_status_cell_offer_adding_the_folder_never_a_scan(self):
        away = self.factory.new_project("Tuning elsewhere")
        away.update_meta(upstream=str(self.tmp / "not-on-this-computer"))     # a folder it names that is not here
        for p in (self.p, away):
            self.assertEqual(status_area.scan_fixes(self.factory, p), [], p.pid)
        project_scan.scan(away, **DEV)
        empty = organic_board.board(away)["empty"]
        self.assertEqual(empty["next"], "folder")
        self.assertIn("add the folder the project lives in", empty["how"])
        cell = status_area.cells(away)["scan"]
        self.assertEqual((cell.label, cell.fix), ("no folder", None))
        self.assertNotIn("scan again", cell.why)


class DoThisNowTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = adopted(self.factory)
        patcher = mock.patch("kernel.health_fixes.provide", lambda f, p=None: [runner_fix(self.p.pid)])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_FR_LND2_AC_10_the_board_s_do_this_now_carries_the_fix_start_here_opens(self):
        for idle in (False, True):
            board = lead(self.p, {"title": "Start T-001", "why": "ready", "idle": idle, "action": {}})
            self.assertEqual(board["action"]["control"], "fixes_apply", idle)
            self.assertEqual(board["action"]["fix"]["id"], "health.tests.runner", idle)
        js = (Path(__file__).resolve().parent.parent / "cockpit" / "static" / "devboard.js").read_text(encoding="utf-8")
        self.assertIn("doStep(S.route.pid, n.action)", js)        # the same go() as Start here's own button


if __name__ == "__main__":
    unittest.main()
