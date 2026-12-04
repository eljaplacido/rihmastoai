"""Where a project lives and which project a folder is (FR-WHR1-AC-7): one panel, its route, Ask Rihma's answer and the
MCP tool read the same resolver; any folder finds its project through the index, the most specific folder first;
reading only, and only for a folder the cockpit may read."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import project_origin, project_parts, where_view  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.lanes import GIT_ID  # noqa: E402
from kernel.source_guard import ROOTS_ENV  # noqa: E402


def repo(path: Path) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "README.md").write_text("orders", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "start"], cwd=path, check=True)
    return path


def placed(case) -> tuple:
    case.enterContext(mock.patch.dict(os.environ, {ROOTS_ENV: str(case.tmp)}))
    project_origin.clear_cache()
    code = repo(case.tmp / "work" / "orders")
    (code / "src" / "api").mkdir(parents=True)
    p = case.new(title="Orders")
    project_parts.add(p, str(code), person="Aino Example", persona="developer")
    project_origin.clear_cache()
    return p, code


class WhereTest(FactoryTestCase):
    def test_FR_WHR1_AC_7_one_panel_says_where_it_lives_and_any_folder_finds_its_project(self):
        p, code = placed(self)
        v = where_view.view(p, sessions=False)
        self.assertTrue(v["measured"])
        self.assertIn(os.path.normcase(str(code.resolve())), [os.path.normcase(f["path"]) for f in v["folders"]])
        self.assertTrue(any(f["here"] for f in v["folders"]))
        self.assertIn("source", v["origin"])
        self.assertIn("current", v["branches"])
        inside = where_view.which(self.factory, str(code / "src" / "api"))
        self.assertEqual((inside["pid"], inside["match"]), (p.pid, "inside"))
        self.assertEqual(inside["route"], f"#/p/{p.pid}/overview")
        same = where_view.which(self.factory, str(code))
        self.assertEqual((same["pid"], same["match"]), (p.pid, "same"))
        stray = self.tmp / "elsewhere"
        stray.mkdir()
        none = where_view.which(self.factory, str(stray))
        self.assertIsNone(none["pid"])
        self.assertEqual(none["step"]["control"], "adopt_project")
        out = ask(self.factory, f"which project is {code / 'src'}?", persona="developer")
        self.assertEqual((out["by"], out["matches"]), ("rule", ["where_lives"]))
        self.assertIn(p.pid, out["answer"])
        self.assertEqual(out["navigate"], {"route": f"#/p/{p.pid}/overview", "control": "where_lives"})
        panel = ask(self.factory, "which machines run its CI?", persona="developer", project_id=p.pid)
        self.assertEqual(panel["matches"], ["where_lives"])
        self.assertIn("Folders:", panel["answer"])

    def test_FR_WHR1_AC_7_the_mcp_tool_reads_the_same_index(self):
        from mcp.server import RihmaMCP

        p, code = placed(self)
        server = RihmaMCP(self.factory, person="Aino Example", persona="developer")
        self.assertEqual(server.tool_which_project(str(code / "src"))["pid"], p.pid)
        self.assertEqual(server.tool_readiness(p.pid)["project"], p.pid)
        blocked = RihmaMCP(self.factory, person="Aino Example", persona="stakeholder").tool_which_project(str(code))
        self.assertTrue(blocked.get("refused"))
        self.assertIsNone(blocked["pid"])

    def test_FR_WHR1_AC_7_forbidden_personas_and_control_chars_are_refused(self):
        _p, code = placed(self)
        for persona in ("stakeholder", "compliance", "operations", "ai_architect"):
            got = where_view.which(self.factory, str(code), persona=persona)
            self.assertTrue(got.get("refused"), (persona, got))
            self.assertIsNone(got["pid"], persona)
        bad = where_view.which(self.factory, f"{code}\x00/etc/passwd", persona="developer")
        self.assertTrue(bad.get("refused"), bad)
        self.assertIsNone(bad["pid"])
        chat = ask(self.factory, f"which project is {code}?", persona="stakeholder")
        self.assertTrue(chat["which"].get("refused"), chat)
        self.assertIsNone(chat["which"]["pid"])


class WhereRoutesTest(CockpitTestCase):
    def test_FR_WHR1_AC_7_the_routes_read_the_panel_and_the_folder_and_rihmastos_own_records_answer(self):
        p, code = placed(self)
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/where")
        self.assertEqual((status, got["applies"]), (200, True), got)
        status, got, _ = self.call("GET", "/api/where?folder=" + str(code / "src").replace("\\", "/"))
        self.assertEqual((status, got["pid"]), (200, p.pid), got)
        status, denied, _ = self.call("GET", "/api/where?persona=stakeholder&folder="
                                      + str(code / "src").replace("\\", "/"))
        self.assertEqual((status, denied.get("refused"), denied["pid"]), (200, True, None), denied)
        status, own, _ = self.call("GET", "/api/projects/_factory/where")
        self.assertEqual((status, own["applies"]), (200, False))

    def test_FR_WHR1_AC_7_get_where_enforces_caller_persona_when_access_is_enforced(self):
        import test_access

        from cockpit.server import Api, ApiError
        from kernel import access as kaccess

        p, code = placed(self)
        test_access.write_access(self.factory)
        acc = kaccess.load(self.factory)
        mallory = kaccess.identity(acc, test_access.MALLORY)
        aino = kaccess.identity(acc, test_access.AINO)
        api_mallory = Api(self.server, access=acc, identity=mallory)
        with self.assertRaises(ApiError) as ctx:
            api_mallory.get_where({"folder": str(code), "persona": "developer"})
        self.assertEqual(ctx.exception.status, 403)
        status, got = api_mallory.get_where({"folder": str(code)})
        self.assertEqual((status, got.get("refused"), got["pid"]), (200, True, None), got)
        api_aino = Api(self.server, access=acc, identity=aino)
        status, ok = api_aino.get_where({"folder": str(code)})
        self.assertEqual((status, ok["pid"]), (200, p.pid), ok)


if __name__ == "__main__":
    unittest.main()
