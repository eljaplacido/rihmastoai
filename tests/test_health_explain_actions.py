"""Explain's actions (FR-HLT2-AC-6): one folder left out of a check from the drawer, kept as 'dir/**' with who and why,
the schedule untouched, refused for '..', an absolute path, a non-person, a persona that sets no checks and a check
that reads no folders; the next run drops that folder's hits and Read again brings them back. Each file opens in the
person's IDE at its line (VS Code or Cursor), from the person's own folder, and not at all when it is not on this
machine. Ask Rihma proposes the folder left out with its reason, and gives the link.

Generic fixtures: a git repository made in a temporary folder with a key-shaped value built at run time.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from console_fakes import PERSON, attached, git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import check_exclude, ide_links  # noqa: E402
from kernel.checks import secret_hits  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

PLANTED = "AKIA" + "QWERTYUIOPASDF12"   # built at run time, so no key-shaped literal ships
WHO = {"person": PERSON, "persona": "developer"}


class ActionsCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.repo = git_repo(self.tmp / "shop", {"README.md": "# Shop\n", "src/app.py": "print('hi')\n",
                                                 "fixtures/keys.py": f'\n\nAWS_KEY_ID = "{PLANTED}"\n'})
        self.p = attached(self.factory, self.repo, "Shop")
        cstore.enable(self.p, "secrets", every="1h", on_fail=["signal"], **WHO)

    def hit_files(self) -> list[str]:
        cstore.run(self.p, "secrets", **WHO)
        return sorted({h["file"] for h in secret_hits.read(self.p)["hits"]})


class FolderTest(ActionsCase):
    def test_FR_HLT2_AC_6_a_folder_is_kept_as_a_glob_signed_ledgered_and_the_schedule_kept(self):
        row = check_exclude.add(self.p, "secrets", "fixtures/", reason="made-up keys for the tests", **WHO)
        self.assertEqual((row["path"], row["by"], row["why"], row["check"]),
                         ("fixtures/**", PERSON, "made-up keys for the tests", "secrets"))
        led = self.p.ledger().of_kind(check_exclude.ADDED)[-1]["event"]["payload"]
        self.assertEqual((led["check"], led["path"], led["person"], led["persona"]),
                         ("secrets", "fixtures/**", PERSON, "developer"))
        entry = cstore.enabled(self.p)["secrets"]
        self.assertEqual((entry["every"], entry["on_fail"]), ("1h", ["signal"]))
        self.assertEqual([r["path"] for r in check_exclude.listed(self.p, "secrets")], ["fixtures/**"])

    def test_FR_HLT2_AC_6_refusals(self):
        from kernel.canon import DecisionRefused

        for bad in ("../other", "/etc", "C:/Windows", "", "."):
            with self.assertRaises(ValueError, msg=bad):
                check_exclude.add(self.p, "secrets", bad, reason="a reason", **WHO)
        with self.assertRaises(ValueError):
            check_exclude.add(self.p, "secrets", "fixtures", reason="", **WHO)
        with self.assertRaises(DecisionRefused):
            check_exclude.add(self.p, "secrets", "fixtures", reason="a reason", person="factory", persona="developer")
        with self.assertRaises(DecisionRefused):
            check_exclude.add(self.p, "secrets", "fixtures", reason="a reason", person=PERSON, persona="end_user")
        cstore.enable(self.p, "ci", **WHO)
        with self.assertRaises(ValueError):
            check_exclude.add(self.p, "ci", "fixtures", reason="a reason", **WHO)
        with self.assertRaises(ValueError):
            check_exclude.add(self.p, "licences", "fixtures", reason="a reason", **WHO)   # not enabled

    def test_FR_HLT2_AC_6_the_next_run_drops_the_folder_and_read_again_brings_it_back(self):
        self.assertEqual(self.hit_files(), ["fixtures/keys.py"])
        check_exclude.add(self.p, "secrets", "fixtures", reason="made-up keys", **WHO)
        self.assertEqual(self.hit_files(), [])
        out = check_exclude.remove(self.p, "secrets", "fixtures", reason="read them again", **WHO)
        self.assertEqual(out["state"], "revoked")
        self.assertEqual(self.p.ledger().of_kind(check_exclude.REMOVED)[-1]["event"]["payload"]["path"], "fixtures/**")
        self.assertEqual(self.hit_files(), ["fixtures/keys.py"])

    def test_FR_HLT2_AC_6_the_route_leaves_out_and_reads_again(self):
        from cockpit.health_more_routes import HealthMoreRoutes

        p = self.p

        class Api(HealthMoreRoutes):
            def _health_project(self, pid):
                return p

            def _who(self, body, pid):
                return body["person"], body["persona"]

        api = Api()
        api.factory = self.factory
        code, out = api.post_check_exclude(p.pid, "secrets", {"folder": "fixtures", "reason": "made-up keys", **WHO})
        self.assertEqual((code, out["excluded"]["path"]), (200, "fixtures/**"))
        self.assertIn("is left out from the next run", out["said"])
        code, out = api.post_check_exclude(p.pid, "secrets", {"folder": "fixtures/**", "reason": "again",
                                                               "remove": True, **WHO})
        self.assertIn("is read again", out["said"])


class IdeTest(ActionsCase):
    def test_FR_HLT2_AC_6_the_link_opens_the_file_at_its_line_in_the_persons_own_folder(self):
        url = ide_links.link(self.p, "fixtures/keys.py", 3)
        want = (self.repo.resolve() / "fixtures" / "keys.py").as_posix().lstrip("/")
        self.assertEqual(url, f"vscode://file/{want}:3")
        self.assertTrue(ide_links.link(self.p, "fixtures/keys.py", None, "cursor").startswith("cursor://file/"))
        self.assertIsNone(ide_links.link(self.p, "fixtures/gone.py", 1))
        self.assertIsNone(ide_links.link(self.p, "../shop/README.md", 1))
        with self.assertRaises(ValueError):
            ide_links.link(self.p, "README.md", 1, "notepad")

    def test_FR_HLT2_AC_6_explain_carries_each_files_link_and_folder(self):
        from kernel import health_fixes

        self.hit_files()
        d = health_fixes.explain(self.p, "secrets")
        f = next(x for x in d["files"] if x["file"] == "fixtures/keys.py")
        self.assertTrue(f["open"].startswith("vscode://file/") and f["open"].endswith("keys.py:3"), f["open"])
        self.assertEqual(f["folder"], "fixtures")
        self.assertEqual(d["excluded"], [])

    def test_FR_HLT2_AC_6_explain_renders_leave_out_button_for_hit_folders_too(self):
        root = Path(__file__).resolve().parents[1]
        cov_js = (root / "cockpit/static/health_coverage.js").read_text(encoding="utf-8")
        exp_js = (root / "cockpit/static/health_explain.js").read_text(encoding="utf-8")
        self.assertIn("export function leaveOut(", cov_js)
        self.assertIn("leaveOut(", exp_js)
        self.assertIn("f.folder", exp_js)


class ActionsChatTest(ActionsCase):
    def test_FR_HLT2_AC_6_ask_proposes_the_folder_left_out_with_its_reason(self):
        from kernel import health_acts_chat

        got = health_acts_chat.answer(self.factory, "leave fixtures out of the secrets check because they are "
                                                    "made-up keys", self.p, "developer")
        prop = got["propose"][0]["args"]
        self.assertEqual((prop["op"], prop["check"], prop["folder"], prop["reason"]),
                         ("exclude_check_folder", "secrets", "fixtures", "they are made-up keys"))
        self.assertEqual(got["navigate"]["control"], "health_exclude_folder")
        nowhy = health_acts_chat.answer(self.factory, "leave fixtures out of the secrets check", self.p, "developer")
        self.assertEqual(nowhy["propose"], [])
        self.assertIn("Say why", nowhy["answer"])

    def test_FR_HLT2_AC_6_ask_gives_the_ide_link(self):
        from kernel import health_acts_chat

        got = health_acts_chat.answer(self.factory, "open fixtures/keys.py:3 in VS Code", self.p, "developer")
        self.assertTrue(got["open"].startswith("vscode://file/") and got["open"].endswith(":3"))
        self.assertEqual(got["navigate"]["control"], "health_open_ide")
        gone = health_acts_chat.answer(self.factory, "open nowhere/x.py in my IDE", self.p, "developer")
        self.assertIn("not a file", gone["answer"])


if __name__ == "__main__":
    unittest.main()
