"""Paths left out of the secret scan by a person (FR-HLT2-AC-2): each needs why, records who, is applied by the next
scan and named in its evidence, is listed on Explain and can be revoked; the whole tree, '..', an absolute path, a
missing why or a persona that does not judge secrets are refused. Ask Rihma proposes the exclusion and its revoke.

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

from kernel.checks import secret_exclude as sx  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

PLANTED = "AKIA" + "QWERTYUIOPASDF12"   # built at run time, so no key-shaped literal ships
WHO = {"person": PERSON, "persona": "developer"}


class ExcludeCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.repo = git_repo(self.tmp / "shop", {"README.md": "# Shop\n", "src/app.py": "print('hi')\n",
                                                 "tests/fixtures/keys.py": f'AWS_KEY_ID = "{PLANTED}"\n'})
        self.p = attached(self.factory, self.repo, "Shop")
        cstore.enable(self.p, "secrets", **WHO)

    def files_hit(self) -> list[str]:
        row = cstore.run(self.p, "secrets", **WHO)
        from kernel.checks import secret_hits

        return sorted({h["file"] for h in secret_hits.read(self.p)["hits"]}), row


class ExcludeTest(ExcludeCase):
    def test_FR_HLT2_AC_2_an_exclusion_needs_why_and_records_who(self):
        with self.assertRaises(ValueError):
            sx.exclude(self.p, "tests/fixtures", why="", **WHO)
        row = sx.exclude(self.p, "tests/fixtures/", why="made-up keys for the tests", **WHO)
        self.assertEqual((row["path"], row["by"], row["persona"], row["state"]),
                         ("tests/fixtures", PERSON, "developer", "active"))
        led = self.p.ledger().of_kind(sx.EXCLUDED)[-1]["event"]["payload"]
        self.assertEqual((led["path"], led["why"], led["person"]), ("tests/fixtures", "made-up keys for the tests",
                                                                    PERSON))

    def test_FR_HLT2_AC_2_the_whole_tree_dotdot_absolute_paths_and_other_personas_are_refused(self):
        for bad in ("/", ".", "**", "../other", "/etc", "C:/Users", "~/keys"):
            with self.assertRaises(ValueError, msg=bad):
                sx.exclude(self.p, bad, why="no reason at all", **WHO)
        with self.assertRaises(sx.ExcludeRefused):
            sx.exclude(self.p, "tests", why="a good reason", person=PERSON, persona="end_user")
        with self.assertRaises(sx.ExcludeRefused):
            sx.exclude(self.p, "tests", why="a good reason", person="factory", persona="developer")

    def test_FR_HLT2_AC_2_the_next_scan_leaves_it_out_names_it_and_revoke_reads_it_again(self):
        hit, _ = self.files_hit()
        self.assertEqual(hit, ["tests/fixtures/keys.py"])
        sx.exclude(self.p, "tests/fixtures", why="made-up keys for the tests", **WHO)
        hit, row = self.files_hit()
        self.assertEqual(hit, [])
        self.assertTrue(any(e.startswith("left out of the scan: tests/fixtures (by Dana Developer as developer")
                            and e.endswith("made-up keys for the tests)") for e in row["evidence"]), row["evidence"])
        out = sx.revoke(self.p, "tests/fixtures", why="the fixtures are read again", **WHO)
        self.assertEqual((out["state"], out["revoked"]["by"]), ("revoked", PERSON))
        hit, row = self.files_hit()
        self.assertEqual(hit, ["tests/fixtures/keys.py"])
        self.assertFalse(any(e.startswith("left out of the scan") for e in row["evidence"]))
        with self.assertRaises(KeyError):
            sx.revoke(self.p, "tests/fixtures", why="again", **WHO)

    def test_FR_HLT2_AC_2_explain_lists_what_is_left_out(self):
        from kernel import health_fixes

        self.files_hit()
        sx.exclude(self.p, "docs", why="written examples only", **WHO)
        d = health_fixes.explain(self.p, "secrets")
        self.assertEqual([(r["path"], r["by"], r["why"]) for r in d["excluded"]],
                         [("docs", PERSON, "written examples only")])

    def test_FR_HLT2_AC_2_the_routes_exclude_and_revoke_signed(self):
        from cockpit.secret_routes import SecretRoutes

        class Api(SecretRoutes):
            def __init__(self, p):
                self.p = p

            def _health_project(self, pid):
                return self.p

            def _who(self, body, pid):
                return body["person"], body["persona"]

        api = Api(self.p)
        code, out = api.post_secret_exclude(self.p.pid, {"path": "vendor", "why": "third-party code", **WHO})
        self.assertEqual((code, out["listed"][0]["path"]), (200, "vendor"))
        code, out = api.post_secret_exclude_revoke(self.p.pid, {"path": "vendor", "why": "read again", **WHO})
        self.assertEqual((code, out["revoked"]["state"]), (200, "revoked"))


class ExcludeChatTest(ExcludeCase):
    def test_FR_HLT2_AC_2_ask_rihma_proposes_the_exclusion_with_its_why_and_asks_for_one(self):
        from kernel import secret_chat

        got = secret_chat.answer(self.factory, "leave tests/fixtures out of the secret scan because they hold "
                                               "made-up keys", self.p, "developer")
        self.assertEqual(len(got["propose"]), 1, got)
        prop = got["propose"][0]
        self.assertEqual(prop["args"]["op"], "exclude_secret_path")
        self.assertEqual((prop["args"]["path"], prop["args"]["why"]), ("tests/fixtures", "they hold made-up keys"))
        asked = secret_chat.answer(self.factory, "leave tests/fixtures out of the secret scan", self.p, "developer")
        self.assertEqual(asked["propose"], [])
        self.assertIn("Say why", asked["answer"])

    def test_FR_HLT2_AC_2_ask_rihma_lists_and_revokes_and_refuses_an_unknown_path(self):
        from kernel import secret_chat

        sx.exclude(self.p, "tests/fixtures", why="made-up keys", **WHO)
        listed = secret_chat.answer(self.factory, "what is left out of the secret scan?", self.p, "developer")
        self.assertIn("tests/fixtures: by Dana Developer", listed["answer"])
        got = secret_chat.answer(self.factory, "stop excluding tests/fixtures because it is real code now", self.p,
                                 "developer")
        self.assertEqual(got["propose"][0]["args"]["op"], "revoke_secret_exclusion")
        unknown = secret_chat.answer(self.factory, "stop excluding src", self.p, "developer")
        self.assertEqual(unknown["propose"], [])
        self.assertIn("is not left out", unknown["answer"])

    def test_FR_HLT2_AC_2_ask_rihma_does_not_steal_unrelated_phrases_and_revokes_folder_globs(self):
        from kernel import check_exclude, secret_chat

        for phrase in ("include metrics again", "read docs again", "scan routes again"):
            self.assertIsNone(secret_chat.answer(self.factory, phrase, self.p, "developer"), phrase)
        check_exclude.add(self.p, "secrets", "tests/fixtures", reason="made-up keys", **WHO)
        for phrase in ("stop excluding tests/fixtures", "stop excluding tests/fixtures/",
                       "read tests/fixtures in the secret scan again"):
            got = secret_chat.answer(self.factory, phrase, self.p, "developer")
            self.assertIsNotNone(got, phrase)
            self.assertEqual(got["propose"][0]["args"]["op"], "revoke_secret_exclusion", phrase)
            self.assertEqual(got["propose"][0]["args"]["path"], "tests/fixtures/**", phrase)


if __name__ == "__main__":
    unittest.main()
