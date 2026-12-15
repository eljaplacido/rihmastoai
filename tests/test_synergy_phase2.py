"""Phase 2 tests: disjoint parallel dispatch with serialized rebase, pytest/src gate, and brownfield adopt."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import adopt, gate  # noqa: E402
from kernel.dispatch import build  # noqa: E402
from kernel.dispatch_parallel import scopes_disjoint, select_disjoint_batch  # noqa: E402
from kernel.lanes import GIT_ID, Lanes  # noqa: E402


def _seed_contract_project(factory, tmp_dir: Path, contract: dict, base_files: dict[str, str], *, tag: str):
    p = factory.new_project(f"Parallel {tag}", mode="assume", maturity="demo")
    p.write("spec.json", {"title": p.meta["title"], "summary": "Parallel build", "interface": []})
    p.write("contract.json", contract)
    seed = tmp_dir / f"seed-{tag}"
    seed.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=seed, check=True)
    for rel, content in base_files.items():
        dst = seed / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8", newline="\n")
    subprocess.run(["git", "add", "-A"], cwd=seed, check=True)
    subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "seed"], cwd=seed, check=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(p.path("repo.git"))], check=True)
    return p


class SynergyPhase2Test(FactoryTestCase):
    def test_FR_SYG2_AC_1_disjoint_write_scopes_dispatch_in_parallel_and_land_via_serialized_rebase(self) -> None:
        self.assertTrue(scopes_disjoint(["app/alpha.py", "tests/test_alpha.py"], ["app/beta.py", "tests/test_beta.py"]))
        self.assertFalse(scopes_disjoint(["app/**", "tests/test_a.py"], ["app/beta.py", "tests/test_b.py"]))
        self.assertFalse(scopes_disjoint([], ["app/beta.py"]))

        contract = {
            "schema": "gnomonfactory.contract/1",
            "contract": "parallel-demo",
            "revision": "sha256:" + "0" * 64,
            "requirements": [
                {"id": "R-1", "statement": "Alpha module", "provenance": "customer-confirmed", "decided_by": "Aino",
                 "acceptance": [{"id": "R-1-AC-1", "given": "x", "when": "called", "then": "returns alpha",
                                 "check": {"kind": "test"}}]},
                {"id": "R-2", "statement": "Beta module", "provenance": "customer-confirmed", "decided_by": "Aino",
                 "acceptance": [{"id": "R-2-AC-1", "given": "y", "when": "called", "then": "returns beta",
                                 "check": {"kind": "test"}}]},
            ],
            "tasks": [
                {"id": "T-001", "title": "Build alpha", "criteria": ["R-1-AC-1"], "depends_on": [],
                 "scope": {"write": ["app/alpha.py", "tests/test_alpha.py"]}},
                {"id": "T-002", "title": "Build beta", "criteria": ["R-2-AC-1"], "depends_on": [],
                 "scope": {"write": ["app/beta.py", "tests/test_beta.py"]}},
            ],
        }
        self.assertEqual(select_disjoint_batch(contract, ["T-001", "T-002"], 2), ["T-001", "T-002"])
        p = _seed_contract_project(self.factory, self.tmp, contract, {
            "app/__init__.py": "",
            "tests/__init__.py": "",
            "tests/test_seed.py": "import unittest\nclass S(unittest.TestCase):\n    def test_ok(self):\n        pass\n",
        }, tag="p1")

        barrier = threading.Barrier(2, timeout=15)

        def concurrent_cell(lane_dir: Path, prompt: str) -> dict:
            barrier.wait()  # proves both tasks run simultaneously in separate leased lanes
            if "# Envelope T-001" in prompt:
                (lane_dir / "app" / "alpha.py").write_text("VAL = 'alpha'\n", encoding="utf-8", newline="\n")
                (lane_dir / "tests" / "test_alpha.py").write_text(
                    "import unittest\nfrom app.alpha import VAL\nclass TA(unittest.TestCase):\n"
                    "    def test_R_1_AC_1_alpha(self):\n        self.assertEqual(VAL, 'alpha')\n",
                    encoding="utf-8", newline="\n",
                )
            else:
                (lane_dir / "app" / "beta.py").write_text("VAL = 'beta'\n", encoding="utf-8", newline="\n")
                (lane_dir / "tests" / "test_beta.py").write_text(
                    "import unittest\nfrom app.beta import VAL\nclass TB(unittest.TestCase):\n"
                    "    def test_R_2_AC_1_beta(self):\n        self.assertEqual(VAL, 'beta')\n",
                    encoding="utf-8", newline="\n",
                )
            return {"code": 0, "bucket": "result", "stop_reason": "done", "tool_steps": 2, "model": "local"}

        out = build(p, lanes=Lanes(self.tmp / "lanes", size=2), cell_runner=concurrent_cell,
                    verifier_runner=lambda _: '```json\n{"findings": []}\n```')
        self.assertTrue(out["all_merged"], out)
        self.assertEqual(p.ledger().of_kind("merge_rejected"), [])
        merged = [r["event"]["payload"] for r in p.ledger().of_kind("merged")]
        self.assertEqual(len(merged), 2)
        self.assertIn("rebased_from", merged[1])

        p2 = _seed_contract_project(self.factory, self.tmp, contract, {
            "app/__init__.py": "",
            "tests/__init__.py": "",
            "tests/test_seed.py": "import unittest\nclass S(unittest.TestCase):\n    def test_ok(self):\n        pass\n",
        }, tag="p2")
        round_calls = {"n": 0}
        b2 = threading.Barrier(2, timeout=15)

        def breaking_second_cell(lane_dir: Path, prompt: str) -> dict:
            round_calls["n"] += 1
            if round_calls["n"] <= 2:
                b2.wait()
            if "# Envelope T-001" in prompt:
                (lane_dir / "app" / "alpha.py").write_text("FLAG = False\n", encoding="utf-8", newline="\n")
                (lane_dir / "tests" / "test_alpha.py").write_text(
                    "import unittest\nfrom app.alpha import FLAG\nclass TA(unittest.TestCase):\n"
                    "    def test_R_1_AC_1_alpha(self):\n        self.assertFalse(FLAG)\n",
                    encoding="utf-8", newline="\n",
                )
            elif round_calls["n"] <= 2:
                (lane_dir / "app" / "beta.py").write_text("OK = True\n", encoding="utf-8", newline="\n")
                (lane_dir / "tests" / "test_beta.py").write_text(
                    "import pathlib, unittest\nfrom app.beta import OK\nclass TB(unittest.TestCase):\n"
                    "    def test_R_2_AC_1_beta(self):\n"
                    "        self.assertTrue(OK)\n"
                    "        self.assertFalse(pathlib.Path('app/alpha.py').exists())\n",
                    encoding="utf-8", newline="\n",
                )
            else:
                (lane_dir / "app" / "beta.py").write_text("OK = True\n", encoding="utf-8", newline="\n")
                (lane_dir / "tests" / "test_beta.py").write_text(
                    "import unittest\nfrom app.beta import OK\nclass TB(unittest.TestCase):\n"
                    "    def test_R_2_AC_1_beta(self):\n        self.assertTrue(OK)\n",
                    encoding="utf-8", newline="\n",
                )
            return {"code": 0, "bucket": "result", "stop_reason": "done", "tool_steps": 2, "model": "local"}

        out2 = build(p2, lanes=Lanes(self.tmp / "lanes2", size=2), cell_runner=breaking_second_cell,
                     verifier_runner=lambda _: '```json\n{"findings": []}\n```')
        self.assertTrue(out2["all_merged"], out2)
        self.assertEqual([r["event"]["payload"]["task"] for r in p2.ledger().of_kind("merge_rejected")], ["T-002"])

    def test_FR_SYG2_AC_2_gate_runs_pytest_with_src_layout_and_non_python_runner(self) -> None:
        if importlib.util.find_spec("pytest") is not None:
            repo = self.tmp / "pytest-src"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
            (repo / "pyproject.toml").write_text("[tool.pytest.ini_options]\ntestpaths = ['tests']\n",
                                                 encoding="utf-8", newline="\n")
            (repo / "src" / "pkg").mkdir(parents=True)
            (repo / "src" / "pkg" / "__init__.py").write_text("", encoding="utf-8", newline="\n")
            (repo / "src" / "pkg" / "calc.py").write_text("def add(a, b):\n    return 0\n",
                                                          encoding="utf-8", newline="\n")
            (repo / "tests").mkdir()
            (repo / "tests" / "test_calc.py").write_text(
                "def test_seed():\n    assert 1 == 1\n", encoding="utf-8", newline="\n")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
            subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "base"], cwd=repo, check=True)
            base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True,
                                  check=True).stdout.strip()
            (repo / "src" / "pkg" / "calc.py").write_text("def add(a, b):\n    return a + b\n",
                                                          encoding="utf-8", newline="\n")
            (repo / "tests" / "test_calc.py").write_text(
                "from pkg.calc import add\ndef test_r_1_ac_1_adds_numbers():\n    assert add(2, 3) == 5\n",
                encoding="utf-8", newline="\n",
            )
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
            subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "head"], cwd=repo, check=True)
            head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True,
                                  check=True).stdout.strip()
            contract = {
                "requirements": [{"id": "R-1", "statement": "Add", "provenance": "customer-confirmed",
                                  "acceptance": [{"id": "R-1-AC-1", "given": "2,3", "when": "add", "then": "5",
                                                  "check": {"kind": "test"}}]}],
                "tasks": [{"id": "T-1", "title": "Add", "criteria": ["R-1-AC-1"]}],
            }
            res = gate.judge(repo, contract, "T-1", base, head,
                             verifier_runner=lambda _: '```json\n{"findings": []}\n```')
            self.assertTrue(res.warranted, res)

        ext = self.tmp / "non-py"
        (ext / ".rihmasto").mkdir(parents=True)
        (ext / "app.test.js").write_text("test('R-1-AC-1 works', () => {});\n", encoding="utf-8", newline="\n")
        (ext / ".rihmasto" / "test_runner.json").write_text(
            json.dumps({"ecosystem": "custom", "runner": "custom", "tool": Path(sys.executable).name,
                        "command": [sys.executable, "-c", "print('1 passed')"]}),
            encoding="utf-8", newline="\n",
        )
        run = gate.run_suite(ext)
        if shutil.which(Path(sys.executable).name):
            self.assertEqual(run["exit"], 0)
            self.assertEqual(run["tests"].get("R-1-AC-1 works"), "ok")

    def test_FR_SYG2_AC_3_adopt_snapshots_zero_commit_git_folder_and_preserves_gnomon_metadata(self) -> None:
        folder = self.tmp / "zero-commit-repo"
        folder.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=folder, check=True)
        (folder / ".gitignore").write_text("ignored.log\n", encoding="utf-8", newline="\n")
        (folder / "ignored.log").write_text("secret=not_taken\n", encoding="utf-8", newline="\n")
        (folder / "service.py").write_text("def health():\n    return 'ok'\n", encoding="utf-8", newline="\n")
        (folder / "tests").mkdir()
        (folder / "tests" / "test_service.py").write_text(
            "import unittest\nfrom service import health\n"
            "class T(unittest.TestCase):\n    def test_ok(self):\n        self.assertEqual(health(), 'ok')\n",
            encoding="utf-8", newline="\n",
        )
        (folder / ".gnomon" / "skills" / "triage").mkdir(parents=True)
        (folder / ".gnomon" / "skills" / "triage" / "SKILL.md").write_text(
            "---\nname: triage\ndescription: Triage incoming failures quickly\n---\nInstructions.\n",
            encoding="utf-8", newline="\n",
        )
        (folder / ".gnomon" / "policy.toml").write_text(
            "[verify]\ncommand = \"python -m unittest discover -s tests\"\ntimeout_ms = 60000\n",
            encoding="utf-8", newline="\n",
        )

        p = adopt.adopt(self.factory, "Zero commit app", source=str(folder), intent="improve",
                        person="Aino", persona="developer", which=lambda _: None)
        adopted = p.read("adopted.json")
        self.assertEqual(adopted["took"], "snapshot")
        self.assertEqual(adopted["upstream_gnomon"]["verify"]["command"], "python -m unittest discover -s tests")
        self.assertEqual([s["name"] for s in adopted["upstream_gnomon"]["skills"]], ["triage"])
        self.assertEqual(p.read("agent_context.json")["skills"][0]["name"], "triage")
        on_main = subprocess.run(["git", "ls-tree", "-r", "--name-only", "main", "--", ".gnomon"],
                                 cwd=p.path("repo.git"), capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(sorted(on_main), [".gnomon/config.toml", ".gnomon/policy.toml", ".gnomon/roles.toml",
                                           ".gnomon/system.md", ".gnomon/tools.toml"])
        # Also test committed repo with .gnomon/: removed from main (FR-X1-AC-1) while metadata is preserved
        subprocess.run(["git", "add", "-A", "-f", ".gnomon", "service.py", "tests", ".gitignore"], cwd=folder, check=True)
        subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "committed baseline"], cwd=folder, check=True)
        p2 = adopt.adopt(self.factory, "Committed app", source=str(folder), intent="improve",
                         person="Aino", persona="developer", which=lambda _: None)
        self.assertEqual(p2.read("adopted.json")["took"], "commit")
        self.assertEqual(p2.read("adopted.json")["upstream_gnomon"]["verify"]["command"],
                         "python -m unittest discover -s tests")
        self.assertIn(".gnomon/skills/triage/SKILL.md", _git_ls_tree_removed(p2))


def _git_ls_tree_removed(project) -> list[str]:
    return project.ledger().of_kind("surface_compiled")[-1]["event"]["payload"]["removed_upstream_surface"]


if __name__ == "__main__":
    unittest.main()
