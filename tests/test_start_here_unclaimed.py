"""The Start here panel carries the same nudge as Ask Rihma (FR-PRT1-AC-7, CO-4): with folders where work happened that
no project claims, GET /api/projects/<pid>/start-here has ``also`` with the text Ask Rihma says and Take me there to
Projects, Folders no project claims; with none, ``also`` is empty (never 0, never failed)."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from test_cockpit import CockpitTestCase  # noqa: E402
from test_unclaimed_folders import machine  # noqa: E402

from kernel import unclaimed_folders as uf  # noqa: E402
from kernel.assistant import ask  # noqa: E402


class StartHereUnclaimedTest(CockpitTestCase):
    def test_FR_PRT1_AC_7_the_start_here_panel_says_the_same_nudge_as_ask_rihma(self):
        m = machine(self)
        pid = m["project"].pid
        with mock.patch("pathlib.Path.home", return_value=m["user"]), \
                mock.patch.dict(os.environ, {"APPDATA": str(m["appdata"]), "XDG_CONFIG_HOME": str(m["appdata"])}):
            status, panel, _ = self.call("GET", f"/api/projects/{pid}/start-here?persona=developer")
            self.assertEqual(status, 200, panel)
            self.assertEqual(len(panel["also"]), 1, panel["also"])
            also = panel["also"][0]
            self.assertEqual(also["navigate"], {"route": "#/projects", "control": "unclaimed_folder"})
            self.assertEqual(also["label"], "Folders no project claims")
            said = ask(self.factory, "What should I do here?", persona="developer", project_id=pid)
            self.assertIn(also["text"], said["answer"])                      # the chat and the panel say the same
            for path in (m["clone"], m["beside"], m["work"]):
                uf.dismiss(self.factory, str(path), person="Aino", persona="developer", reason="not one")
            status, panel, _ = self.call("GET", f"/api/projects/{pid}/start-here?persona=developer")
        self.assertEqual((status, panel["also"]), (200, []))


if __name__ == "__main__":
    unittest.main()
