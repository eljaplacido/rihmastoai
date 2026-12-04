"""The secret scan judges a kept copy's folder (an old, legacy or earlier-run copy) as it judges a demo folder, and
counts a value repeated across copies once, with its copies (FR-HLT1, SW-health-4).

The fixtures are generic: lines and paths stated by hand, and a project made in a temporary home.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import assess_precise as ap  # noqa: E402
from kernel.checks import scans  # noqa: E402
from kernel.checks import secret_hits as sh  # noqa: E402

TOKEN = 'SESSION_TOKEN = "q8Zr3vLp0XmN7tKd2WfY9hBs"'          # random-looking, of no known credential format
KNOWN = 'AWS_KEY_ID = "' + "AKIA" + 'QWERTYUIOPASDF12"'         # an AWS-shaped key, not AWS's documented example


class KeptCopyTest(unittest.TestCase):
    def test_FR_HLT1_AC_14_an_old_legacy_or_earlier_run_folder_is_a_kept_copy_likely_not_a_secret(self):
        for rel in ("legacy/app/client.py", "runs-2026-11-03/app/main.py", "app/build-run2/main.py",
                    "old/app.py", "deprecated/api/keys.py", "attic/x.py"):
            verdict, reason = ap.judge_line(rel, TOKEN)
            self.assertEqual(verdict, ap.LIKELY_NOT, rel)
            self.assertIn("an earlier run, or an old or legacy copy", reason, rel)
            self.assertIn(rel, reason, rel)

    def test_FR_HLT1_AC_14_a_known_format_in_a_kept_copy_and_a_value_in_live_code_still_need_a_look(self):
        self.assertNotEqual(ap.judge_line("legacy/app/config.py", KNOWN)[0], ap.LIKELY_NOT)
        for rel in ("app/config.py", "blueprints/auth.py", "src/oldest.py", "running/app.py"):
            self.assertNotEqual(ap.judge_line(rel, TOKEN)[0], ap.LIKELY_NOT, rel)

    def test_FR_HLT1_AC_14_a_backup_or_a_kept_copy_of_a_config_file_still_needs_a_look(self):
        """A backup holds the values the live code uses, and so does an old copy of an env or config file: a
        committed copy leaks them just as much, so neither is demoted."""
        password = 'DB_PASSWORD = "q8Zr3vLp0XmN7tKd2WfY9hBs"'
        for rel in ("backups/.env", "old/.env.production", "previous/config/settings.py", "backups/db.yml",
                    "backup/app.py", "previous/app.py", "legacy/app/config.py", "old/settings.py",
                    "attic/config.json", "runs-2026-11-03/secrets.toml", "legacy/app.ini", "old/config/db.py"):
            self.assertNotEqual(ap.judge_line(rel, password)[0], ap.LIKELY_NOT, rel)


class RepeatedTest(FactoryTestCase):
    def hits(self):
        p = self.new(title="Copies")
        one = [{"file": f"{part}/mutants.py", "line": 3, "rule": "RT-SECRET-ENTROPY", "title": "value",
                "evidence": "q8Zr****", "where": "source"} | sh.judge_one(p.pid, f"{part}/mutants.py", "x", TOKEN)
               for part in ("a", "b", "c")]
        other = {"file": "app/main.py", "line": 9, "rule": "RT-SECRET-ENTROPY", "title": "value", "evidence": "zz**",
                 "where": "source"} | sh.judge_one(p.pid, "app/main.py", "x", 'API = "Zt5wQm8rKp2LxV7nB3yH"')
        return p, one + [other]

    def test_FR_HLT1_AC_1_a_value_repeated_in_each_copy_is_one_value_to_look_at_with_its_copies(self):
        _, hits = self.hits()
        t = sh.tally(hits)
        self.assertEqual((t["look"], t["look_distinct"], t["real_distinct"]), (4, 2, 0))
        self.assertEqual(sh.said(t), "4 need a look (2 distinct values, the rest repeats in copies)")
        groups = sh.groups(hits)
        self.assertEqual([(g["count"], g["files"]) for g in groups],
                         [(3, ["a/mutants.py", "b/mutants.py", "c/mutants.py"]), (1, ["app/main.py"])])
        self.assertEqual(groups[0]["realness"], "look")

    def test_FR_HLT1_AC_1_distinct_values_are_said_plainly(self):
        _, hits = self.hits()
        t = sh.tally(hits[2:])
        self.assertEqual(sh.said(t), "2 need a look")

    def test_FR_HLT1_AC_1_the_scan_says_the_distinct_count_and_lists_one_evidence_row_per_value(self):
        _, hits = self.hits()
        t = sh.tally(hits)
        out = scans._said(t, scans._lead(hits), "", {}, found=True, measured=True, reason="")
        self.assertEqual(out["verdict"], "failed")
        self.assertIn("2 distinct values", out["summary"])
        rows = [e for e in out["evidence"] if "mutants.py" in e]
        self.assertEqual(len(rows), 1, out["evidence"])
        self.assertIn("2 more copies: b/mutants.py, c/mutants.py", rows[0])

    def test_FR_HLT1_AC_1_read_gives_the_groups_too(self):
        p, hits = self.hits()
        sh.keep(p, hits)
        now = sh.read(p)
        self.assertEqual([g["count"] for g in now["groups"]], [3, 1])
        self.assertEqual(now["tally"]["look_distinct"], 2)

    def scanned(self):
        p, hits = self.hits()
        sh.keep(p, hits[:3])                                     # one line in three copies: a/, b/ and c/
        p.write("checks.json", {"enabled": {"secrets": {"kind": "secrets"}}})
        p.path("checks").mkdir(exist_ok=True)
        p.write("checks/results.json", {"secrets": [{"verdict": "failed", "summary": "3 need a look",
                                                     "judged": sh.tally(hits[:3]), "cause": "secrets_look",
                                                     "at": "2026-11-30T10:00:00Z"}]})
        return p

    def test_FR_HLT1_AC_5_health_counts_a_value_repeated_in_copies_once_with_its_copies(self):
        from kernel import health_causes as hc

        self.scanned()
        board = hc.board(self.factory)
        look = next(g for g in board if g["id"] == "secrets_look")
        self.assertEqual(look["hits"], {"real": 0, "look": 1, "noise": 0, "repeats": 2})
        head = hc.headline(board)
        self.assertEqual(head["look"], 1)
        self.assertIn("1 value needs a look", head["line"])

    def test_FR_HLT1_AC_6_explain_lists_one_row_per_value_with_its_copies(self):
        from kernel import health_fixes

        p = self.scanned()
        out = health_fixes.explain(p, "secrets")
        self.assertEqual([(g["count"], g["files"]) for g in out["groups"]],
                         [(3, ["a/mutants.py", "b/mutants.py", "c/mutants.py"])])
        self.assertNotIn("hits", out["groups"][0])                # the group's files, not every raw hit again


if __name__ == "__main__":
    unittest.main()
