"""FR-STA1-AC-23, AC-24, AC-25: Ask Rihma answers how far a scan is, how ready a project is with the first fix
proposed, and proposes accepting detected native sources with one signature."""

import sys
import unittest
from pathlib import Path

HERE = str(Path(__file__).parent)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase
from native_fixture import make_repo

from kernel import assistant, scan_readiness_chat, status_chat
from kernel import progress as kprogress
from kernel.attach import attach

DANA = {"person": "Dana Example", "persona": "developer"}


class ScanReadinessChatTest(FactoryTestCase):
    def test_FR_STA1_AC_23_ask_rihma_answers_live_scan_progress_and_idle(self):
        p = self.new(title="Harbour")
        idle = scan_readiness_chat.answer(self.factory, "how far is the scan?", p, "developer")
        self.assertIsNotNone(idle)
        self.assertIn("No scan", idle["answer"])
        key = kprogress.key_for(p, "scan")
        rep = kprogress.register(key, kprogress.Reporter("scan", "Scanning Harbour"))
        rep.plan([kprogress.group("read", "Reading", [kprogress.step("s1", "Folders")])])
        rep.start("s1")
        try:
            live = status_chat.answer(self.factory, "how far is the scan?", p, "developer")
            self.assertIsNotNone(live)
            self.assertIn("running", live["answer"])
            self.assertIn("0 of 1", live["answer"])
            self.assertEqual(live["navigate"]["control"], "scan_progress")
        finally:
            rep.done("s1")
            rep.finish("done")

    def test_FR_STA1_AC_24_ask_rihma_answers_readiness_and_leaves_release_ready_alone(self):
        p = self.new(title="Harbour")
        out = status_chat.answer(self.factory, "is Harbour ready?", p, "developer")
        self.assertIsNotNone(out)
        self.assertIn("not measured", out["answer"])
        self.assertEqual(out["navigate"]["control"], "readiness_fix")
        self.assertTrue(out.get("propose"))
        self.assertIsNone(scan_readiness_chat.answer(self.factory, "is it ready to cut a release?", p, "developer"))

    def test_FR_STA1_AC_24_ask_rihma_proposes_the_named_readiness_area_fix(self):
        import board_fakes as bf

        from kernel import project_scan

        bf.stand_in(self)
        (self.main / "README.md").unlink(missing_ok=True)
        project_scan.scan(self.p, home=self.home, **DANA)
        sec = assistant.ask(self.factory, "What should be fixed first for security on this project?",
                            persona="developer", project_id=self.p.pid)
        self.assertEqual(sec["navigate"]["control"], "readiness_fix")
        self.assertEqual(sec["propose"][0]["args"]["op"], "run_assessment")
        docs = assistant.ask(self.factory, "What should be fixed first for documents on this project?",
                             persona="developer", project_id=self.p.pid)
        self.assertEqual(docs["propose"][0]["args"]["op"], "file_change")
        self.assertIn("README", docs["propose"][0]["args"]["call"]["body"]["text"])
        js = (Path(HERE).parent / "cockpit" / "static" / "readiness.js").read_text(encoding="utf-8")
        self.assertNotIn("&& false", js)

    def test_FR_STA1_AC_25_ask_rihma_proposes_accept_scan_sources(self):
        repo = self.tmp / "chat-src"
        make_repo(repo)
        proj = attach(self.factory, "Harbour Sources", repo=repo, **DANA)
        out = assistant.ask(self.factory, "accept the proposed sources", persona="developer", project_id=proj.pid,
                            person="Dana Example")
        self.assertIsNotNone(out)
        acts = [a["args"] for a in out.get("propose") or [] if (a.get("args") or {}).get("op") == "accept_scan_sources"]
        self.assertEqual(len(acts), 1, out)
        self.assertTrue(acts[0]["call"]["body"]["keys"])
        self.assertEqual(acts[0]["call"]["path"], f"/api/projects/{proj.pid}/scan/accept")


if __name__ == "__main__":
    unittest.main()
