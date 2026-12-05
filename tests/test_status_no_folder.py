"""SW-board-3 (FR-STA1): a project never scanned whose folder is not on this computer offers its folder, never a scan.

A scan of it would read nothing, so the Board, the status card's Scanned cell and the /status payload say to add the
folder it lives in. Everything is invented in a temporary folder; nothing reads a real project.
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).parent))

import native_fixture as fx  # noqa: E402
from factory_fakes import FixedClock  # noqa: E402

from kernel import organic_board, project_origin, project_scan, status_area  # noqa: E402
from kernel.store import Factory  # noqa: E402


def status_payload(factory, pid):
    """GET /api/projects/<pid>/status as the cockpit's Api answers it (its StatusRoutes, without a server)."""
    from cockpit.status_routes import StatusRoutes

    class Api(StatusRoutes):
        def _project(self, pid):
            return self.factory.project(pid)

    api = Api()
    api.factory = factory
    code, body = api.get_project_status(pid)
    assert code == 200
    return body


class NoFolderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gf-nofolder-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.factory = Factory(self.tmp / "home", clock=FixedClock())
        project_origin.clear_cache()

    def adopted(self, title, root):
        p = self.factory.new_project(title, mode="mixed", maturity="demo")
        p.update_meta(source_kind="adopted", upstream=str(root))
        p.write("adopted.json", {"source": str(root), "source_kind": "path", "default_branch": "main"})
        project_origin.clear_cache()
        return p

    def test_FR_STA1_AC_13_a_never_scanned_project_with_no_folder_here_offers_its_folder_never_a_scan(self):
        p = self.adopted("Gone app", self.tmp / "gone")                       # its folder is not on this computer
        self.assertEqual(project_scan.readable(p), [])
        b = organic_board.board(p)
        self.assertFalse(b["scanned"])
        self.assertTrue(b["no_folder"])
        self.assertEqual(b["empty"]["next"], "folder")
        self.assertIn(project_scan.NO_FOLDER, b["empty"]["how"])
        self.assertNotIn("Scan this project", b["empty"]["what"] + b["empty"]["how"])
        cell = status_area.cells(p)["scan"]
        self.assertEqual((cell.state, cell.label, cell.fix), ("not_measured", "no folder", None))
        self.assertIn("add the folder", cell.why)
        self.assertNotIn("Scan this project", cell.why)
        self.assertTrue(status_area.no_folder(p))
        self.assertIs(status_payload(self.factory, p.pid)["no_folder"], True)     # the card reads it (M-320)

    def test_FR_STA1_AC_13_a_never_scanned_project_whose_folder_is_here_still_offers_the_scan(self):
        here = self.tmp / "here"
        here.mkdir()
        fx.git(here, "init", "-q", "-b", "main")
        q = self.adopted("Here app", here)
        b = organic_board.board(q)
        self.assertFalse(b["no_folder"])
        self.assertNotIn("next", b["empty"])
        self.assertEqual(status_area.cells(q)["scan"].fix, status_area.FIX_ID)
        self.assertFalse(status_area.no_folder(q))
        self.assertIs(status_payload(self.factory, q.pid)["no_folder"], False)


if __name__ == "__main__":
    unittest.main()
