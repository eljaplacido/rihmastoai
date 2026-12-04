"""What the secret scan read (FR-SCV1): 95% of the files read gives a verdict naming every file skipped; less is not
measured (scan_partial), never passed and never failed for what it did not read; a real hit fails at any coverage;
the skipped files are kept grouped by folder, carried by Explain and named by Ask Rihma."""

from __future__ import annotations

import json
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from console_fakes import PERSON, attached, git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import health_fixes, health_more_chat  # noqa: E402
from kernel.checks import scan_coverage, scans  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.redteam import static  # noqa: E402
from kernel.redteam.report import Coverage  # noqa: E402

PLANTED = "AKIA" + "QWERTYUIOPASDF12"   # built at run time, so no key-shaped literal ships


def gaps(n: int, folder: str = "assets") -> list[str]:
    return [f"{folder}/blob{i}.bin is binary, its content not read" for i in range(n)]


class CoverageCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.repo = git_repo(self.tmp / "shop", {"README.md": "# Shop\n", "src/app.py": "print('hi')\n"})
        self.p = attached(self.factory, self.repo, "Shop")
        cstore.enable(self.p, "secrets", person=PERSON, persona="developer")

    def run_with(self, files: int, skipped: list[str], *, state: str = "partial") -> dict:
        real = static.scan

        def scan(*args, **kwargs):
            got = real(*args, **kwargs)
            cover = Coverage("secrets", state, f"{files - len(skipped)} of {files} files checked", files, skipped)
            return types.SimpleNamespace(findings=got.findings, coverage=[cover])

        with mock.patch.object(static, "scan", side_effect=scan):
            return cstore.run(self.p, "secrets", person=PERSON, persona="developer")


class VerdictTest(CoverageCase):
    def test_FR_SCV1_AC_1_ninety_five_percent_read_gives_a_verdict_naming_the_skipped(self) -> None:
        row = self.run_with(100, gaps(5))
        self.assertEqual(row["verdict"], "passed", row)
        self.assertIn("(95 of 100 files checked)", row["summary"])
        self.assertIn("not checked: assets/blob0.bin (is binary, its content not read)", row["evidence"])
        self.assertEqual(row["coverage"]["skipped_total"], 5)
        self.assertTrue(row["coverage"]["verdict_given"])

    def test_FR_SCV1_AC_2_less_than_ninety_five_is_not_measured_never_failed(self) -> None:
        row = self.run_with(100, gaps(6))
        self.assertEqual(row["verdict"], "not measured", row)
        self.assertEqual(row["cause"], "scan_partial")
        self.assertFalse(row["coverage"]["verdict_given"])
        self.assertEqual(row["coverage"]["checked"], 94)

    def test_FR_SCV1_AC_3_everything_read_says_no_scope_and_a_real_hit_fails_at_any_coverage(self) -> None:
        row = self.run_with(100, [], state="measured")
        self.assertEqual(row["verdict"], "passed", row)
        self.assertNotIn("files checked)", row["summary"])
        self.assertNotIn("coverage", row)
        (self.repo / "settings.py").write_text(f'AWS_KEY_ID = "{PLANTED}"\n', encoding="utf-8")
        row = self.run_with(10, gaps(5))
        self.assertEqual(row["verdict"], "failed", row)
        self.assertNotIn(PLANTED, json.dumps(row))


class SkippedTest(CoverageCase):
    def test_FR_SCV1_AC_4_skipped_files_grouped_by_folder_parts_named(self) -> None:
        cov = scan_coverage.of(Coverage("secrets", "partial", "x", 200,
                                        gaps(3, "assets") + gaps(1, "docs/img") + ["vendor could not be listed",
                                                                                   "web: dist/app.js is 900 kB, over "
                                                                                   "the 512 kB limit"]))
        self.assertEqual(cov["folders"][0], {"folder": "assets", "count": 3})
        listed = next(g for g in cov["skipped"] if g["why"] == "could not be listed")
        self.assertEqual(listed["folder"], "vendor")
        part = next(g for g in cov["skipped"] if g["part"])
        self.assertEqual((part["part"], part["file"], part["folder"]), ("web", "dist/app.js", "web: dist"))
        self.assertEqual(scan_coverage.says(cov), "194 of 200 files read (97%); a verdict needs 95%; 6 skipped")
        many = scan_coverage.of(Coverage("secrets", "partial", "x", 1000, gaps(300)))
        self.assertEqual((len(many["skipped"]), many["skipped_total"]), (200, 300))
        self.assertEqual(scan_coverage.evidence(many)[-1], "not checked: 290 more file(s), listed in Explain")
        together = scans._together([("", Coverage("secrets", "measured", "x", 50)),
                                    ("web", Coverage("secrets", "partial", "y", 50, gaps(2)))])
        summed = scan_coverage.of(together)
        self.assertEqual((summed["checked"], summed["of"]), (98, 100))
        self.assertEqual(summed["skipped"][0]["part"], "web")

    def test_FR_SCV1_AC_5_explain_and_ask_name_the_skipped_files(self) -> None:
        self.run_with(100, gaps(6) + gaps(2, "docs"))
        d = health_fixes.explain(self.p, "secrets")
        self.assertEqual(d["coverage"]["skipped_total"], 8)
        self.assertEqual(d["coverage"]["folders"][0], {"folder": "assets", "count": 6})
        out = health_more_chat.answer(self.factory, "which files did the scan skip?", self.p, "developer")
        self.assertEqual(out["by"], "rule")
        self.assertIn("too few files read for a verdict (92 of 100", out["answer"])
        self.assertIn("assets: 6 file(s): assets/blob0.bin (is binary", out["answer"])
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/checks?explain=secrets",
                                           "control": "health_scan_coverage"})
        ops = [p["args"]["op"] for p in out["propose"]]
        self.assertIn("run_check", ops)
        self.assertIsNone(health_more_chat.answer(self.factory, "what is the weather", self.p, "developer"))


if __name__ == "__main__":
    unittest.main()
