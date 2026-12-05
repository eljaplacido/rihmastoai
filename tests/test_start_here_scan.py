"""FR-LND1-AC-10: Start here offers Scan this project when never scanned or stale, and Accept N proposals when native
sources are proposed, never telling the person to write requirements or tasks into files by hand."""

import sys
import unittest
from pathlib import Path

HERE = str(Path(__file__).parent)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import status_fakes as sf
from factory_fakes import FactoryTestCase
from native_fixture import make_repo

from kernel import project_scan, start_here, start_here_scan
from kernel.attach import attach
from kernel.store import FixedClock

DANA = {"person": "Dana Example", "persona": "developer"}


class StartHereScanTest(FactoryTestCase):
    def test_FR_LND1_AC_10_never_scanned_and_stale_offer_scan_step(self):
        p, _main, _run, home = sf.project(self.factory, self.tmp / "src")
        step = start_here_scan.scan_step(p)
        self.assertIsNotNone(step)
        self.assertEqual((step["control"], step["label"]), ("project_scan", "Scan this project"))
        from unittest import mock

        with mock.patch.object(start_here, "_sources_step", return_value=None), \
                mock.patch.object(start_here, "_findings_step", return_value=None):
            steps, _ = start_here.steps(p)
        self.assertTrue(any(s.get("control") == "project_scan" for s in steps), steps)
        project_scan.scan(p, home=home, **DANA)
        self.assertIsNone(start_here_scan.scan_step(p))
        self.factory.clock = FixedClock("2026-12-25T10:00:00Z")
        stale = start_here_scan.scan_step(p)
        self.assertIsNotNone(stale)
        self.assertEqual(stale["control"], "project_scan")

    def test_FR_LND1_AC_10_proposals_and_unread_step_offer_accept_never_write_files(self):
        repo = self.tmp / "own-src"
        make_repo(repo)
        proj = attach(self.factory, "Native Repo", repo=repo, **DANA)
        prop = start_here_scan.proposals_step(proj)
        self.assertIsNotNone(prop)
        self.assertEqual(prop["control"], "scan_accept")
        self.assertIn("Accept", prop["label"])
        unread = start_here_scan.unread_step(
            proj, lambda sid, lbl, why, route, ctrl, **kw: {"id": sid, "label": lbl, "why": why, "route": route,
                                                            "control": ctrl, **kw},
            "Alignment read no spec document", [{"kind": "issues", "path": "issues.jsonl"}])
        self.assertEqual(unread["control"], "scan_accept")
        self.assertNotIn("write what holds", unread["why"].lower())
        self.assertNotIn("into one of those", unread["why"].lower())


if __name__ == "__main__":
    unittest.main()
