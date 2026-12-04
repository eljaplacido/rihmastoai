"""FR-BTC1: the hand-off brief states the project's own test command (kernel/brief_tests.py, kernel/agent_bridge.py).

Each project's repository is a temp git repository at ``repo.git`` with a CI workflow or none
(tests/agent_review_fakes.py); git is patched where a test needs it to fail or to count its calls.
"""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import agent_review_fakes as fx  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import agent_bridge as bridge  # noqa: E402
from kernel import brief_tests, runner_ci, runner_record  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.cli import main  # noqa: E402
from mcp.server import RihmaMCP  # noqa: E402

NO_CI = {k: v for k, v in fx.FILES.items() if not k.startswith(".github/")}


def tests_of(project) -> list:
    return bridge.brief(project)["tests"]


class BriefTestsCase(CockpitTestCase):
    def setUp(self):
        super().setUp()
        runner_ci._SEEN.clear()

    def adopted(self, files, baseline_runs):
        p = fx.repo_project(self.factory, files, title="Shop admin")
        p.update_meta(source_kind="adopted")
        p.write("adopted.json", {"baseline": "HEAD", "default_branch": "main"})
        p.write("baseline.json", {"revision": "a" * 40, "runs": baseline_runs})
        return p


class CommandTest(BriefTestsCase):
    def test_FR_BTC1_AC_1_the_ci_command_in_its_folder_is_the_first_line_with_its_setup(self):
        p = fx.repo_project(self.factory)
        lines = tests_of(p)
        self.assertTrue(lines[0].startswith("`pytest -q` in api (stated in .github/workflows/ci.yml:"), lines)
        self.assertIn("Set up first: `pip install -r requirements.txt` in api", lines[1])
        self.assertNotIn("unittest discover", json.dumps(lines))
        self.assertIn("workspace submit", lines[-1])

    def test_FR_BTC1_AC_2_a_persons_mapping_comes_first_and_the_ci_is_said_beside_it(self):
        p = fx.repo_project(self.factory)
        runner_record.keep(p, [{"cwd": "api", "command": "make test"}], runs="here", results="", note="",
                           person="Dana Example", persona="developer")
        lines = tests_of(p)
        self.assertIn("make test", lines[0])
        self.assertIn("Its CI runs `pytest -q` in api", lines[1])

    def test_FR_BTC1_AC_3_an_adopted_project_puts_its_ci_first_with_the_baselines_verdict(self):
        p = self.adopted(fx.FILES, [{"command": ["pytest", "-q"], "verdict": "passed"}])
        lines = tests_of(p)
        self.assertTrue(lines[0].startswith("`pytest -q` in api"), lines)
        self.assertIn("passed at the adoption's baseline", lines[0])
        q = self.adopted(NO_CI, [{"command": ["npm", "test"], "verdict": "failed"}])
        lines = tests_of(q)
        self.assertIn("npm test", lines[0])
        self.assertNotIn("unittest discover", json.dumps(lines))

    def test_FR_BTC1_AC_4_with_no_repository_or_git_unreadable_the_earlier_lines_stay_and_nothing_is_invented(self):
        bare = self.factory.new_project("Bare", mode="mixed", maturity="demo")
        self.assertIsNone(brief_tests.lines(bare))
        self.assertEqual(tests_of(bare)[0], "python -m unittest discover -s tests (the paved road's product suite)")
        p = fx.repo_project(self.factory, title="Unreadable")
        with mock.patch("kernel.repo_structure._git", return_value=b""):
            self.assertIsNone(brief_tests.lines(p))
            self.assertNotIn("pytest", json.dumps(tests_of(p)))
        q = self.adopted(NO_CI, [])
        self.assertIn("No test command is known", tests_of(q)[0])
        from kernel import repo_structure

        real, calls = repo_structure._git, []

        def count(cwd, *args, **kw):
            calls.append(args[0])
            return real(cwd, *args, **kw)
        r = fx.repo_project(self.factory, title="Counted")
        before = sorted(x.name for x in r.dir.rglob("*"))
        with mock.patch("kernel.repo_structure._git", count):
            brief_tests.lines(r)
            first = len(calls)
            brief_tests.lines(r)
        self.assertLess(len(calls) - first, first)                         # remembered per commit
        self.assertTrue(set(calls) <= {"rev-parse", "ls-tree", "show", "cat-file"}, calls)
        self.assertEqual(sorted(x.name for x in r.dir.rglob("*")), before)

    def test_FR_BTC1_AC_5_a_built_project_keeps_the_paved_road_unless_its_repository_has_a_workflow(self):
        built = self.factory.new_project("Room bookings", mode="mixed", maturity="demo")
        self.assertIn("the paved road's product suite", tests_of(built)[0])
        with_ci = fx.repo_project(self.factory, {"tests/test_x.py": "x = 1\n", ".github/workflows/ci.yml": (
            "jobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n      - run: python -m pytest tests\n")},
            title="Built with CI")
        lines = tests_of(with_ci)
        self.assertTrue(lines[0].startswith("`python -m pytest tests` in the repository's root"), lines)

    def test_FR_BTC1_AC_6_the_dialog_mcp_command_line_and_chat_give_the_same_lines(self):
        p = fx.repo_project(self.factory)
        want = tests_of(p)
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/handoff?to=codex")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["brief"]["tests"], want)
        server = RihmaMCP(self.factory, person="Dana Example", persona="developer", lanes_root=self.tmp / "no-lanes")
        got = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "rihma_handoff", "arguments": {"pid": p.pid}}})["result"]["structuredContent"]
        for line in want:
            self.assertIn(line, got["markdown"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = main(["--home", str(self.factory.home), "handoff", p.pid])
        self.assertEqual(code, 0)
        for line in want:
            self.assertIn(line, buf.getvalue())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            main(["--home", str(self.factory.home), "agent-review", "tests", p.pid])
        self.assertEqual(json.loads(buf.getvalue())["lines"], want[:-1])
        said = ask(self.factory, "which test command does the brief give?", persona="developer", project_id=p.pid,
                   model=None)
        self.assertIn("`pytest -q` in api", said["answer"])
        self.assertIn("CI workflow", said["answer"])


if __name__ == "__main__":
    unittest.main()
