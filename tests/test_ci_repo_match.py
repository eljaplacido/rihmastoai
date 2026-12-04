"""Read CI from the right repository (FR-HLT2-AC-3): a project with no followed GitHub repository gets the one the
signed-in account sees by its name, proposed when it is the only exact match; several are listed and never guessed;
gh missing says why; naming one writes the CI check's settings signed and runs it once; Health's fixes and Ask Rihma
offer it, per project and across projects.

The GitHub command line is a fake runner (kernel/checks/ci_repo_match.py RUNNER): nothing reaches GitHub.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel.checks import ci_repo_match as crm  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

WHO = {"person": "Dana Example", "persona": "developer"}


def gh(repos: dict[str, list[dict]], orgs: tuple[str, ...] = (), verdict: str = "ok"):
    """A fake ``gh``: ``repo list [owner]`` answers ``repos[owner or ""]``; ``api user/orgs`` the orgs."""
    seen: list[list[str]] = []

    def run(args, values):
        seen.append([*args, *values])
        if verdict != "ok":
            return {"code": 1, "out": "", "err": "", "verdict": verdict}
        if args[:2] == ["api", "user/orgs"]:
            return {"code": 0, "out": "\n".join(orgs), "err": "", "verdict": "ok"}
        rows = repos.get(values[0] if values else "", [])
        return {"code": 0, "out": json.dumps(rows), "err": "", "verdict": "ok"}
    return run, seen


def repo(slug: str, archived: bool = False) -> dict:
    return {"nameWithOwner": slug, "name": slug.split("/")[1], "isArchived": archived}


class MatchCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        crm._CACHE.clear()
        self.addCleanup(crm._CACHE.clear)
        self.p = self.new(title="Shop")

    def fake(self, repos, orgs=(), verdict="ok"):
        run, seen = gh(repos, orgs, verdict)
        patcher = mock.patch.dict(crm.RUNNER, {"gh": run})
        patcher.start()
        self.addCleanup(patcher.stop)
        return seen


class MatchTest(MatchCase):
    def test_FR_HLT2_AC_3_an_exact_name_match_is_proposed_and_an_org_is_read_too(self):
        seen = self.fake({"": [repo("dana/notes")], "acme": [repo("acme/shop"), repo("acme/shop-old", True)]},
                         orgs=("acme",))
        m = crm.matches(self.p)
        self.assertEqual(m["proposed"], "acme/shop")
        self.assertEqual(m["matches"], [{"repo": "acme/shop", "how": "name", "strength": 1.0}])
        self.assertIn(["repo", "list", "--limit", "400", "--json", "nameWithOwner,name,isArchived", "acme"], seen)

    def test_FR_HLT2_AC_3_several_equal_matches_are_listed_never_guessed_and_similar_is_never_proposed(self):
        self.fake({"": [repo("dana/shop"), repo("acme/shop")]})
        m = crm.matches(self.p)
        self.assertIsNone(m["proposed"])
        self.assertEqual([x["repo"] for x in m["matches"]], ["acme/shop", "dana/shop"])
        crm._CACHE.clear()
        loans = self.new(title="Equipment loans")
        self.fake({"": [repo("acme/equipment-loans-app")]})
        m = crm.matches(loans)
        self.assertEqual((m["proposed"], m["matches"][0]["how"]), (None, "similar"))

    def test_FR_HLT2_AC_3_gh_missing_or_signed_out_says_why(self):
        self.fake({}, verdict="no_tool")
        m = crm.matches(self.p)
        self.assertEqual((m["proposed"], m["matches"]), (None, []))
        self.assertIn("not installed", m["why"])

    def test_FR_HLT2_AC_3_without_looking_nothing_calls_github(self):
        seen = self.fake({"": [repo("acme/shop")]})
        m = crm.matches(self.p, look=False)
        self.assertEqual((seen, m["proposed"]), ([], None))
        self.assertIn("not read", m["why"])

    def test_FR_HLT2_AC_3_naming_the_repository_writes_the_setting_signed_and_runs_once(self):
        cstore.enable(self.p, "ci", every="1h", on_fail=["signal"], **WHO)
        with mock.patch.object(cstore, "run", return_value={"verdict": "passed"}) as ran:
            out = crm.set_repo(self.p, "ci", "acme/shop", how="matched by name", **WHO)
        self.assertEqual(out["result"], {"verdict": "passed"})
        ran.assert_called_once()
        entry = cstore.enabled(self.p)["ci"]
        self.assertEqual((entry["config"]["repo"], entry["every"], entry["on_fail"]), ("acme/shop", "1h", ["signal"]))
        led = self.p.ledger().of_kind("check_repo_set")[-1]["event"]["payload"]
        self.assertEqual((led["repo"], led["how"], led["person"]), ("acme/shop", "matched by name", "Dana Example"))
        for bad in ("shop", "../x/y", "a/b/c"):
            with self.assertRaises(ValueError, msg=bad):
                crm.set_repo(self.p, "ci", bad, run=False, **WHO)
        with self.assertRaises(ValueError):
            crm.set_repo(self.p, "secrets", "acme/shop", run=False, **WHO)

    def test_FR_HLT2_AC_3_health_offers_the_match_as_a_fix(self):
        from kernel import health_fixes

        self.fake({"": [repo("acme/shop")]})
        cstore.enable(self.p, "ci", **WHO)
        row = cstore.run(self.p, "ci", **WHO)
        self.assertEqual(row.get("cause"), "ci_repo_unknown", row)
        crm.visible()                                    # read once, as Explain or Ask Rihma reads it
        fixes = [f for f in health_fixes.provide(self.factory, self.p) if f.id == "health.ci.match"]
        self.assertEqual(len(fixes), 1)
        self.assertEqual(fixes[0].as_dict()["op"], "set_ci_repo")
        self.assertIn("acme/shop", fixes[0].as_dict()["evidence"]["said"])


    def test_FR_HLT2_AC_3_configured_repo_is_followed_in_matches_explain_and_chat(self):
        from kernel import ci_repo_chat, health_fixes

        self.fake({"": [repo("acme/shop")]})
        cstore.enable(self.p, "ci", **WHO)
        crm.set_repo(self.p, "ci", "acme/shop", how="matched by name", run=False, **WHO)
        m = crm.matches(self.p)
        self.assertEqual((m["followed"], m["proposed"], m["matches"]), ("acme/shop", None, []))
        d = health_fixes.explain(self.p, "ci")
        self.assertEqual(d["repo"]["slug"], "acme/shop")
        got = ci_repo_chat.answer(self.factory, "why is CI not measured?", self.p, "developer")
        self.assertIn("acme/shop", got["answer"])
        self.assertEqual(got["propose"], [])

    def test_FR_HLT2_AC_3_empty_repo_list_gives_no_match_reason_never_several_match(self):
        from kernel import ci_repo_chat

        self.fake({"": []})
        m = crm.matches(self.p)
        self.assertIn("no GitHub repository", m["why"] or "")
        got = ci_repo_chat.answer(self.factory, "CI of all projects", None, "developer")
        self.assertNotIn("several match", got["answer"])
        self.assertIn("no GitHub repository", got["answer"])


class MatchChatTest(MatchCase):
    def test_FR_HLT2_AC_3_ask_why_ci_is_not_measured_proposes_the_match(self):
        from kernel import ci_repo_chat

        self.fake({"": [repo("acme/shop")]})
        got = ci_repo_chat.answer(self.factory, "why is CI not measured?", self.p, "developer")
        self.assertIn("acme/shop", got["answer"])
        self.assertEqual(got["propose"][0]["args"]["op"], "set_ci_repo")
        self.assertEqual(got["propose"][0]["args"]["repo"], "acme/shop")
        self.assertEqual(got["navigate"]["control"], "ci_repo_set")
        named = ci_repo_chat.answer(self.factory, "read CI from acme/storefront", self.p, "developer")
        self.assertEqual(named["propose"][0]["args"]["repo"], "acme/storefront")

    def test_FR_HLT2_AC_3_ask_ci_of_all_projects_answers_each_with_a_proposal_each(self):
        from kernel import ci_repo_chat

        self.new(title="Blog")
        self.new(title="Wiki")
        self.fake({"": [repo("acme/shop"), repo("acme/blog"), repo("dana/blog")]})
        got = ci_repo_chat.answer(self.factory, "CI of all projects", None, "developer")
        self.assertIn("- Shop: none followed; GitHub has acme/shop", got["answer"])
        self.assertIn("- Blog: none followed", got["answer"])
        self.assertIn("- Wiki: none followed (no GitHub repository", got["answer"])
        self.assertEqual([p["args"]["repo"] for p in got["propose"]], ["acme/shop"])

    def test_FR_HLT2_AC_3_ask_with_none_found_says_how_to_name_it(self):
        from kernel import ci_repo_chat

        self.fake({}, verdict="no_tool")
        got = ci_repo_chat.answer(self.factory, "which GitHub repo is this project for?", self.p, "developer")
        self.assertEqual(got["propose"], [])
        self.assertIn("read CI from <owner/name>", got["answer"])


if __name__ == "__main__":
    unittest.main()
