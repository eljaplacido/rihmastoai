"""The training template of the ML profile (FR-MLO2, D-0020): what an ML or data pipeline product starts with, a
reproducible run record the model register takes, and a test that fails until the metric's threshold is stated."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from smc_fakes import PERSON  # noqa: E402

from kernel import model_versions, training_template  # noqa: E402
from kernel.profiles import PROFILES  # noqa: E402
from kernel.store import write_text  # noqa: E402

TRAINING = ("app/config.json", "app/data_cards.json", "app/prepare.py", "app/train.py", "app/evaluate.py",
            "app/run_record.py", "app/common.py", "app/requirements.txt", "dataset/raw.jsonl", "tests/test_training.py")


def run(root, *argv):
    return subprocess.run([sys.executable, *argv], cwd=root, capture_output=True, text=True, timeout=300)


class CompileTest(FactoryTestCase):
    def test_FR_MLO2_AC_1_an_ml_pipeline_project_is_scaffolded_from_the_training_template(self):
        from kernel.compile import init_repo
        from kernel.lanes import _git

        self.assertEqual(PROFILES["ml_pipeline"]["template"], "training")
        self.assertNotIn("not built yet", PROFILES["ml_pipeline"]["note"])
        p = self.new(title="Churn model")
        p.update_meta(profile="ml_pipeline")
        bare = init_repo(p, {"revision": "r" * 24, "requirements": []})
        listed = _git(bare, "ls-tree", "-r", "--name-only", "main").split()
        for name in (*TRAINING, "app/runtime.json", "factory/faces.py"):            # served by the capability faces
            self.assertIn(name, listed)
        for name, text in training_template.files("Churn model", p.pid, "demo").items():
            if name.endswith(".py") and name.startswith(("app/", "tests/test_training")):
                for lib in ("numpy", "torch", "sklearn", "pandas", "tensorflow"):
                    self.assertNotIn(f"import {lib}", text, name)                   # no ML dependency in the kernel


class RunRecordTest(unittest.TestCase):
    def test_FR_MLO2_AC_2_a_run_reproduces_its_test_fails_first_and_its_record_registers_as_a_version(self):
        with tempfile.TemporaryDirectory(prefix="gf-train-") as tmp:
            root = Path(tmp)
            for rel, text in training_template.files("Churn model", "churn-a1", "demo").items():
                write_text(root / rel, text)
            first = run(root, "-m", "unittest", "tests.test_training")
            self.assertNotEqual(first.returncode, 0)                                 # fails first: no threshold
            self.assertIn("state the metric's threshold", first.stderr)
            config = json.loads((root / "app" / "config.json").read_text(encoding="utf-8"))
            config["threshold"] = 0.5
            write_text(root / "app" / "config.json", json.dumps(config, indent=2) + "\n")
            cards = json.loads((root / "app" / "data_cards.json").read_text(encoding="utf-8"))
            cards["datasets"][0].update(source="synthetic rows", licence="CC0-1.0", personal_data=False,
                                        retention="kept with the run record")
            write_text(root / "app" / "data_cards.json", json.dumps(cards, indent=2) + "\n")
            passed = run(root, "-m", "unittest", "tests.test_training")
            self.assertEqual(passed.returncode, 0, passed.stderr)                     # the build makes it pass
            made = run(root, "-m", "app.run_record")
            self.assertEqual(made.returncode, 0, made.stderr)
            record = json.loads((root / "run" / "run-record.json").read_text(encoding="utf-8"))
            again = json.loads(run(root, "-m", "app.run_record").stdout)
            self.assertEqual(record["weights_sha256"], again["weights_sha256"])        # bit for bit
            self.assertEqual(record["run"]["seed"], 7)
            self.assertEqual(record["evaluation"]["holdout"], "not measured")         # custody's, not the run's
            self.assertGreaterEqual(record["evaluation"]["value"], 0.5)
            from kernel.store import Factory, FixedClock

            factory = Factory(root / "home", clock=FixedClock())
            p = factory.new_project("Churn model", mode="assume", maturity="demo")
            v = model_versions.register(p, record, person=PERSON, persona="developer")
            self.assertEqual((v["version"], v["stage"]), (1, "candidate"))
            self.assertIn("the holdout is not measured", v["gate"]["why"])           # it may not be promoted yet


if __name__ == "__main__":
    unittest.main()
