"""Health says what a failure means, whether it is real, how far it reaches and its fix (FR-HLT1, FB-0016).

Secret-scan hits are judged by rule (where they sit) and by people's marks, read by one shared reader; CI is read
from the GitHub repository behind a local folder; tests that cannot be collected are not measured with their
cause; every result has a cause, setup causes open no incident, and the causes Rihma can fix are offered as fixes.
Values that look like credentials are built from parts here, so no scanner reads this file as a leak.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from console_fakes import PERSON, attached, fake_tool, git_only, git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import assess_precise as ap  # noqa: E402
from kernel import fixes as kfixes  # noqa: E402
from kernel import health_causes as hc  # noqa: E402
from kernel import health_fixes, itops_heal, project_origin, scorecard  # noqa: E402
from kernel.checks import deps, secret_hits  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

KEY = "AKIA" + "QWERTYUIOPASDF12"                      # an AWS-shaped key, not AWS's documented example
DOC_KEY = "AKIA" + "IOSFODNN7" + "EXAMPLE"             # AWS's own documented example key id
PWD = "s3cr" + "etPassw0rd99"


def origin(repo: Path, url: str) -> None:
    subprocess.run(["git", "remote", "add", "origin", url], cwd=repo, check=True, capture_output=True)
    project_origin.clear_cache()


class JudgeTest(unittest.TestCase):
    def test_FR_HLT1_AC_1_hits_are_judged_by_where_they_sit_and_a_real_shaped_key_in_source_stays(self):
        noise = [
            ("tests/fixtures/redteam/db.py", f'URL = "postgresql://app:{PWD}@db.internal:5432/app" '
                                             "# seeded: RT-SECRET-PATTERN"),
            ("tools/brain/test_hb.py", f'AWS = "{DOC_KEY}"'),
            ("src/settings.py", f'AWS = "{DOC_KEY}"'),                       # the documented key: public anywhere
            (".github/workflows/ci.yml", f"  DATABASE_URL: postgres://cockpit:{PWD}@127.0.0.1:5432/cockpit"),
            ("README.md", f"export DATABASE_URL=postgres://user:{PWD}@localhost/app"),
            ("packages/policy/src/patterns.test.ts", f'expect(scan("token={PWD}x9Zq"))'),
            ("tools/brain/test_hb.py", f'    "cli_password": "{PWD[:6]}" + "{PWD[6:]}",'),      # split so no scanner reads it
            ("tests/fixtures/vulnerable_app/settings.py", f'URL = "postgresql://app:{PWD}@db.prod.internal:5432/a"'),
            ("tests/unit/test_intake.py", f'assert strip_credentials("https://user:{PWD}@github.com/o/r") == "x"'),
            (".gitleaks.toml", f"  '''{KEY}''',"),                                  # a scanner's own allow-list
        ]
        for rel, line in noise:
            verdict, reason = ap.judge_line(rel, line)
            self.assertEqual(verdict, ap.LIKELY_NOT, (rel, reason))
            self.assertNotIn(PWD, reason)                                    # a reason never repeats the value
        for rel, line in (("src/settings.py", f'AWS_KEY_ID = "{KEY}"'),
                          ("app/db.py", f'URL = "postgresql://app:{PWD}@prod-db.acme.io:5432/app"'),
                          ("deploy/app.py", f'URL = "postgres://u:{PWD}@127.0.0.1/app"'),    # local, but in source
                          ("src/app.py", f'KEY = "{PWD[:6]}" + "{PWD[6:]}"')):               # split, but in source
            self.assertEqual(ap.judge_line(rel, line)[0], ap.POSSIBLY, rel)
        self.assertEqual(secret_hits.judge_one("p", "tests/fixtures/.aws/credentials", "RT-SECRET-FILE", "")["verdict"],
                         ap.LIKELY_NOT)
        self.assertEqual(secret_hits.judge_one("p", "deploy/prod.env", "RT-SECRET-FILE", "")["verdict"],
                         secret_hits.SECRET_FILE)
        self.assertEqual(secret_hits.realness({"verdict": secret_hits.SECRET_FILE}), "look")


class ChecksCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()

    def only_bin(self):
        git = git_only(self.tmp / "git-only")
        patcher = mock.patch.dict(os.environ, {"PATH": os.pathsep.join([str(self.bin), str(git)])})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("GITHUB_TOKEN", "GH_TOKEN"):
            os.environ.pop(name, None)

    def shop(self, files, title="Shop", url=None):
        repo = git_repo(self.tmp / title.lower().replace(" ", "-"), {"README.md": "# Shop\n", **files})
        if url:
            origin(repo, url)
        return attached(self.factory, repo, title)

    def run_check(self, p, key, **config):
        cstore.enable(p, key, person=PERSON, persona="developer", config=config or None)
        return cstore.run(p, key, person=PERSON, persona="developer")


class SecretsTest(ChecksCase):
    def test_FR_HLT1_AC_1_the_scan_fails_only_on_values_to_look_at_and_a_mark_moves_health_and_assessment_alike(self):
        p = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n',
                       "docs/setup.md": f"Example: `AWS_ACCESS_KEY_ID={DOC_KEY}`\n"})
        row = self.run_check(p, "secrets")
        self.assertEqual((row["verdict"], row["cause"]), ("failed", "secrets_look"), row)
        self.assertGreaterEqual(row["judged"]["look"], 1)
        self.assertNotIn(KEY, json.dumps(row) + p.path(secret_hits.HITS).read_text(encoding="utf-8"))
        kept = secret_hits.read(p)
        self.assertEqual(kept["files"][0]["file"], "settings.py")               # the file to look at leads
        cell = scorecard.grid(self.factory, area="health", project=p.pid)["rows"][0]["cells"]["secrets"]
        self.assertEqual(cell["state"], "look")
        with self.assertRaises(ap.SecretJudgeRefused):
            secret_hits.mark(p, ["settings.py"], "fixture", person=PERSON, persona="business_owner", reason="a demo")
        with self.assertRaises(secret_hits.MarkRefused):
            secret_hits.mark(p, ["settings.py"], "fixture", person=PERSON, persona="developer", reason="")
        out = secret_hits.mark(p, ["settings.py"], "fixture", person=PERSON, persona="developer",
                               reason="a demo key from the course material")
        self.assertEqual(out["tally"]["look"], 0)
        marks = p.read(ap.MARKS)
        self.assertEqual(marks["settings.py"]["mark"], "fixture")                # the Assessment's own marks file
        self.assertTrue(marks["settings.py"]["lines"])                           # only the lines marked
        self.assertIn("assessment_secret_marked", [r["event"]["kind"] for r in p.ledger().records()])
        cell = scorecard.grid(self.factory, area="health", project=p.pid)["rows"][0]["cells"]["secrets"]
        self.assertEqual(cell["state"], "ok", cell)                              # at once, before the next scan
        self.assertIn("judged", cell["label"])
        row = cstore.run(p, "secrets", person=PERSON, persona="developer")
        self.assertEqual((row["verdict"], row["cause"]), ("passed", "secrets_noise"), row)
        (p_repo := Path(p.meta["attached"]["repo"])).joinpath("settings.py").write_text(
            f'AWS_KEY_ID = "{KEY}"\nOTHER = "{KEY[::-1]}x"\n', encoding="utf-8")
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "more"], cwd=p_repo,
                       check=True, capture_output=True)
        row = cstore.run(p, "secrets", person=PERSON, persona="developer")
        if row["judged"]["total"] > 1:                                           # a value added later: judged anew
            self.assertEqual(row["verdict"], "failed", row)


class CiTest(ChecksCase):
    def gh(self, conclusion="failure"):
        runs = [{"name": "CI", "workflowName": "CI", "status": "completed", "conclusion": conclusion,
                 "headSha": "c" * 40, "createdAt": "2026-11-19T10:00:00Z", "url": "https://github.com/x/y/runs/1"}]
        fake_tool(self.bin, "gh", "import json, sys\n"
                                  "if sys.argv[1:3] == ['repo', 'view']:\n"
                                  "    print(json.dumps({'defaultBranchRef': {'name': 'main'}}))\n"
                                  f"else:\n    print({json.dumps(json.dumps(runs))})\n")

    def test_FR_HLT1_AC_2_ci_is_read_from_the_github_repository_behind_the_local_folder(self):
        self.only_bin()
        self.gh("failure")
        p = self.shop({}, url="https://github.com/acme/shop.git")
        row = self.run_check(p, "ci")
        self.assertEqual((row["verdict"], row["repo"], row["cause"]), ("failed", "acme/shop", "ci_failing"), row)
        self.assertEqual(row["runs"][0]["conclusion"], "failure")             # the run history others read
        self.assertIn("followed from", row["repo_how"])
        q = self.shop({}, title="Lab", url="build-box:tools")
        row = self.run_check(q, "ci")
        self.assertEqual((row["verdict"], row["cause"]), ("not measured", "ci_repo_unknown"), row)
        self.assertIn("over ssh", row["summary"])
        self.assertEqual(hc.of(row["cause"]).realness, "setup")

    def test_FR_HLT1_AC_4_ci_not_read_is_a_fix_rihma_applies_once_for_every_project_and_no_incident(self):
        self.only_bin()
        self.gh("success")
        p = self.shop({}, url="https://github.com/acme/shop.git")
        p.path("checks").mkdir(exist_ok=True)
        cstore.enable(p, "ci", person=PERSON, persona="developer")
        old = {"verdict": "not measured", "summary": "not measured: gh could not say the repository's default branch",
               "evidence": [], "at": "2026-11-20T10:00:00Z", "check": "ci", "kind": "ci"}
        p.write("checks/results.json", {"ci": [old]})
        self.assertEqual(hc.classify(p, old), "ci_repo_unknown")
        self.assertFalse(itops_heal.swept({"verdict": "not measured", "kind": "ci", "cause": "ci_repo_unknown"}))
        self.assertTrue(itops_heal.swept({"verdict": "failed", "kind": "ci", "cause": "ci_failing"}))
        fix = next(f for f in kfixes.collect(self.factory)[0] if f.id == "health.ci.read")
        self.assertEqual((fix.op, fix.projects), ("run_check", [p.pid]))
        self.assertIn("acme/shop", fix.evidence["said"])

        def run(op, pid, args, person, persona):
            return cstore.run(self.factory.project(pid), args["check"], person=person, persona=persona)
        out = kfixes.apply(self.factory, ["health.ci.read"], person=PERSON, persona="developer", run=run)
        self.assertEqual(len(out["applied"]), 1, out)
        self.assertEqual(cstore.results(p, "ci", 1)[-1]["verdict"], "passed")
        self.assertNotIn("health.ci.read", [f.id for f in kfixes.collect(self.factory)[0]])


class TestsTest(ChecksCase):
    def test_FR_HLT1_AC_3_tests_that_cannot_be_collected_are_not_measured_with_their_cause(self):
        self.only_bin()
        p = self.shop({"agent/shopkit/__init__.py": "X = 1\n",
                       "agent/tests/test_kit.py": "import shopkit\n\ndef test_x():\n    assert shopkit.X == 1\n",
                       "agent/pytest.ini": "[pytest]\npythonpath = .\n"})
        try:
            import pytest  # noqa: F401
        except ImportError:
            self.skipTest("pytest is not installed here")
        row = self.run_check(p, "tests", command="python -m pytest -q -p no:cacheprovider")
        self.assertEqual((row["verdict"], row["cause"]), ("not measured", "tests_wrong_folder"), row)
        self.assertIn("shopkit", row["summary"])
        q = self.shop({"tests/test_web.py": "import notinstalledpkg_xyz\n\ndef test_x():\n    pass\n"}, title="Web")
        row = self.run_check(q, "tests", command="python -m pytest -q -p no:cacheprovider")
        self.assertEqual((row["verdict"], row["cause"]), ("not measured", "tests_missing_deps"), row)
        self.assertFalse(itops_heal.swept({"verdict": "not measured", "kind": "tests", "cause": row["cause"]}))

    def test_FR_HLT1_AC_3_a_ci_line_that_installs_the_test_runner_is_no_test_command(self):
        from kernel import runner_ci

        def kept(line):
            return bool(runner_ci._TEST.search(line)) and not runner_ci._INSTALL.match(line)
        self.assertFalse(kept("pip install pyyaml==6.0.2 pytest"))
        self.assertFalse(kept("python -m pip install pytest"))
        self.assertTrue(kept("python -m pytest -q"))
        self.assertTrue(kept("npm test"))

    def test_FR_HLT1_AC_3_the_dependency_audit_reads_each_package_folder(self):
        root = self.tmp / "mono"
        for rel in ("game/pyproject.toml", "voice/requirements.txt", "apps/server/package-lock.json",
                    "node_modules/x/package-lock.json", "output/run/requirements.txt"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text("{}\n" if rel.endswith(".json") else "x\n", encoding="utf-8")
        self.assertEqual(sorted(deps.packages(root)), ["apps/server", "game", "voice"])


class BoardTest(ChecksCase):
    def test_FR_HLT1_AC_5_causes_group_across_projects_a_shared_repository_once_and_a_headline_by_realness(self):
        rows = {"factoryish": "acme/tool", "factoryish-b": "acme/tool", "lab": None}
        for title, repo in rows.items():
            p = self.new(title=title)
            p.write("checks.json", {"enabled": {"secrets": {"kind": "secrets"}, "ci": {"kind": "ci"}}})
            p.path("checks").mkdir(exist_ok=True)
            p.write("checks/results.json", {
                "secrets": [{"verdict": "failed", "summary": "1 needs a look, 8 judged not secret", "repo": repo,
                             "judged": {"real": 0, "look": 1, "noise": 8, "by_rule": 8, "by_person": 0, "total": 9},
                             "cause": "secrets_look", "at": "2026-11-30T10:00:00Z"}],
                "ci": [{"verdict": "not measured", "summary": "not measured: gh could not say the repository's "
                        "default branch", "at": "2026-11-30T10:00:00Z"}]})
        board = hc.board(self.factory)
        ids = [g["id"] for g in board]
        self.assertEqual(ids[0], "secrets_look")                             # needs a look before setup gaps
        look = board[0]
        self.assertEqual(look["count"], 3)
        self.assertEqual(look["shared"], {"acme/tool": [p.pid for p in self.factory.projects()
                                                         if p.meta.get("title", "").startswith("factoryish")]})
        self.assertEqual(look["hits"], {"real": 0, "look": 2, "noise": 16})  # one repository counted once
        self.assertIn("ci_repo_unknown", ids)
        head = hc.headline(board)
        self.assertEqual((head["real"], head["look"], head["noise"]), (0, 2, 16))
        self.assertIn("2 values need a look", head["line"])
        for g in board:                                                      # every cause says it in words
            self.assertTrue(g["means"] and g["fix"] and g["realness"] in hc.REALNESS)
            self.assertTrue(all(m["href"].startswith("#/p/") and "explain=" in m["href"] for m in g["projects"]))


class ExplainTest(ChecksCase):
    def test_FR_HLT1_AC_6_explain_says_meaning_realness_blast_and_fixes_and_a_gap_is_explained_too(self):
        p = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n'})
        self.run_check(p, "secrets")
        out = health_fixes.explain(p, "secrets")
        self.assertEqual(out["cause"]["id"], "secrets_look")
        self.assertTrue(out["cause"]["means"] and out["cause"]["fix"])
        self.assertEqual(out["files"][0]["file"], "settings.py")
        self.assertIn("source", " ".join(out["blast"]))
        self.assertEqual(out["how"]["person"], PERSON)
        gap = health_fixes.explain(p, "ci")                                     # suggested, not enabled
        self.assertEqual((gap["state"], gap["cause"]["id"]), ("gap", "target_gap"))
        self.assertEqual([f["id"] for f in gap["fixes"]], ["health.enable.ci"])
        with self.assertRaises(KeyError):
            health_fixes.explain(p, "probe")


class ChatTest(ChecksCase):
    def test_FR_HLT1_AC_8_ask_rihma_says_why_whether_it_is_real_and_proposes_the_fix_and_a_mark(self):
        from kernel.assistant import ask

        p = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n'})
        self.run_check(p, "secrets")
        out = ask(self.factory, "Why is the secret scan failing?", persona="developer", project_id=p.pid)
        self.assertIn("A value that may be a real key", out["answer"])
        self.assertIn("settings.py", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/checks?explain=secrets")
        out = ask(self.factory, "mark settings.py as a fixture because it is a course demo key", persona="developer",
                  project_id=p.pid)
        prop = next(x for x in out["propose"] if x.get("action") == "act")
        self.assertEqual((prop["args"]["op"], prop["args"]["files"], prop["args"]["verdict"]),
                         ("mark_check_secret", ["settings.py"], "fixture"))
        self.assertEqual(prop["args"]["call"]["path"], f"/api/projects/{p.pid}/checks/secrets/marks")
        out = ask(self.factory, "mark settings.py as a fixture", persona="developer", project_id=p.pid)
        self.assertIn("Say why", out["answer"])                                   # a reason is asked, not invented
        out = ask(self.factory, "Is anything real or just noise?", persona="it")
        self.assertTrue(out["answer"].startswith("Across your projects"), out["answer"])
        self.assertIn("needs a look", out["answer"])
        self.assertTrue(any(x.get("args", {}).get("op") == "apply_fixes" for x in out["propose"]), out["propose"])


if __name__ == "__main__":
    unittest.main()
