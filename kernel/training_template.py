"""The training template (FR-MLO2, D-0020): the files an ML or data pipeline product starts with.

kernel/compile.py scaffolds a project whose profile names ``"template": "training"`` (kernel/profiles.py
``ml_pipeline``) with these files, on top of the small-capability template (kernel/capability_template.py), so the
trained model is served by the same faces:

- ``app/config.json``: the pinned seed, the hyper-parameters, the metric, its direction and its threshold (none until a
  person states it in a criterion), and where the data is;
- ``app/prepare.py``: splits ``dataset/raw.jsonl`` into a training and a fixed evaluation set by a stable hash of each
  row, and pins both by sha256;
- ``app/train.py``: a small, seeded logistic regression in the standard library, written to ``model/model.json``;
  replace it with the product's own (its dependencies go in ``app/requirements.txt``: the kernel has none);
- ``app/evaluate.py``: the metric on the fixed evaluation set, with that set's hash;
- ``app/run_record.py``: one reproducible run record (config hash, seed, command, dataset hashes, the model's digest
  and the evaluation), in the shape Rihmasto's model register takes (kernel/model_versions.py ``register``), with
  ``app/data_cards.json``: each dataset's source, licence, personal data and retention, filled in by a person;
- ``tests/test_training.py``: a run reproduces bit for bit, and the metric meets its threshold on the fixed
  evaluation set. That test **fails first**: no threshold is stated until a criterion states it, and the build makes
  it pass.

Nothing here imports a machine-learning library: the starter runs anywhere Python does.
"""

from __future__ import annotations

import json
from typing import Any

TEMPLATE = "training"
CONFIG = {"seed": 7, "metric": "accuracy", "higher_is_better": True, "threshold": None,
          "hyper": {"epochs": 300, "learning_rate": 0.5}, "label": "label",
          "data": {"raw": "dataset/raw.jsonl", "train": "dataset/train.jsonl", "eval": "dataset/eval.jsonl",
                   "eval_share": 0.25}}
DATA_CARDS = {"datasets": [{"name": "raw", "file": "dataset/raw.jsonl", "source": "", "licence": "",
                            "personal_data": None, "retention": ""}],
              "note": "Fill each card in before a version is registered: Rihmasto refuses a dataset without its card."}

COMMON_PY = '''"""Shared by prepare, train and evaluate: the config, the rows and their hashes."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def config():
    return json.loads((ROOT / "app" / "config.json").read_text(encoding="utf-8"))


def rows(rel):
    path = ROOT / rel
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def write_rows(rel, items):
    path = ROOT / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\\n" for r in items), encoding="utf-8", newline="\\n")
'''

PREPARE_PY = '''"""Split the raw data into a training set and a fixed evaluation set, by a stable hash of each row."""
import hashlib
import json

from app.common import config, rows, sha256, write_rows


def split():
    cfg = config()
    train, held = [], []
    for r in rows(cfg["data"]["raw"]):
        h = int(hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        (held if h < cfg["data"]["eval_share"] else train).append(r)
    write_rows(cfg["data"]["train"], train)
    write_rows(cfg["data"]["eval"], held)
    return {name: sha256(cfg["data"][name]) for name in ("raw", "train", "eval")}


if __name__ == "__main__":
    print(json.dumps(split(), indent=2))
'''

TRAIN_PY = '''"""Train the starter model: a seeded logistic regression over the numeric features (replace it)."""
import hashlib
import json
import math
import random

from app.common import ROOT, config, rows


def features(row, label):
    return [float(v) for k, v in sorted(row.items()) if k != label]


def train():
    cfg = config()
    rnd = random.Random(cfg["seed"])
    data = rows(cfg["data"]["train"])
    label = cfg["label"]
    width = len(features(data[0], label))
    w = [rnd.uniform(-0.01, 0.01) for _ in range(width + 1)]
    lr = cfg["hyper"]["learning_rate"]
    for _ in range(cfg["hyper"]["epochs"]):
        for r in data:
            x = features(r, label) + [1.0]
            p = 1 / (1 + math.exp(-sum(a * b for a, b in zip(w, x))))
            w = [a - lr * (p - float(r[label])) * b / len(data) for a, b in zip(w, x)]
    model = {"weights": [round(a, 10) for a in w], "label": label}
    path = ROOT / "model" / "model.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(model, sort_keys=True)
    path.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode()).hexdigest()


if __name__ == "__main__":
    print(train())
'''

EVALUATE_PY = '''"""The metric on the fixed evaluation set, with that set's hash."""
import json
import math

from app.common import ROOT, config, rows, sha256
from app.train import features


def evaluate():
    cfg = config()
    model = json.loads((ROOT / "model" / "model.json").read_text(encoding="utf-8"))
    data = rows(cfg["data"]["eval"])
    right = 0
    for r in data:
        z = sum(a * b for a, b in zip(model["weights"], features(r, model["label"]) + [1.0]))
        right += int((1 / (1 + math.exp(-z)) >= 0.5) == bool(r[model["label"]]))
    value = right / len(data) if data else None
    return {"metric": cfg["metric"], "value": value, "threshold": cfg["threshold"],
            "higher_is_better": cfg["higher_is_better"], "visible_set_sha256": sha256(cfg["data"]["eval"])}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
'''

RUN_RECORD_PY = '''"""One reproducible run: prepare, train, evaluate, and the record Rihmasto's model register takes."""
import hashlib
import json
import sys

from app.common import ROOT, config, sha256
from app.evaluate import evaluate
from app.prepare import split
from app.train import train

COMMAND = "python -m app.run_record"


def run():
    cfg = config()
    hashes = split()
    digest = train()
    ev = evaluate()
    cards = json.loads((ROOT / "app" / "data_cards.json").read_text(encoding="utf-8"))["datasets"]
    record = {
        "weights_sha256": digest, "base_model": "logistic-regression-starter",
        "datasets": [{"name": c["name"], "sha256": hashes.get(c["name"]) or sha256(c["file"]),
                      "card": {k: c[k] for k in ("source", "licence", "personal_data", "retention")}} for c in cards],
        "run": {"config_sha256": hashlib.sha256((ROOT / "app" / "config.json").read_bytes()).hexdigest(),
                "seed": cfg["seed"], "command": COMMAND},
        "evaluation": {**ev, "holdout": "not measured"},
        "model_card": "A starter logistic regression on the raw data's numeric features. Limits: replace it, and "
                      "state what it is for, what it must not be used for, and the data it has not seen.",
    }
    path = ROOT / "run" / "run-record.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\\n", encoding="utf-8")
    return record


if __name__ == "__main__":
    json.dump(run(), sys.stdout, indent=2)
'''

TEST_TRAINING_PY = '''"""The training run's own tests: it reproduces, and the metric meets its threshold on the
fixed evaluation set."""
import json
import unittest

from app.common import config
from app.run_record import run


class TrainingTest(unittest.TestCase):
    def test_a_run_reproduces_bit_for_bit(self):
        first, second = run(), run()
        self.assertEqual(first["weights_sha256"], second["weights_sha256"])
        self.assertEqual(first["run"], second["run"])
        self.assertEqual([d["sha256"] for d in first["datasets"]], [d["sha256"] for d in second["datasets"]])

    def test_the_metric_meets_its_threshold_on_the_fixed_evaluation_set(self):
        cfg, ev = config(), run()["evaluation"]
        self.assertIsNotNone(cfg["threshold"], "state the metric's threshold in a criterion, then in app/config.json")
        self.assertIsNotNone(ev["value"], "the evaluation set is empty: not measured")
        ok = ev["value"] >= cfg["threshold"] if cfg["higher_is_better"] else ev["value"] <= cfg["threshold"]
        self.assertTrue(ok, json.dumps(ev))


if __name__ == "__main__":
    unittest.main()
'''


def raw_rows(n: int = 48) -> str:
    """A small synthetic data set the starter trains on (two features, a label from their sum): no real data."""
    out = []
    for i in range(n):
        a, b = (i * 37 % 100) / 100, (i * 61 % 100) / 100
        out.append(json.dumps({"a": a, "b": b, "label": int(a + b > 1.0)}, sort_keys=True))
    return "\n".join(out) + "\n"


def training_files(base: dict[str, str], title: str, pid: str, maturity: str) -> dict[str, str]:
    """The small-capability template's files (``base``, already a capability's) with a training product's added."""
    readme = base["README.md"] + (
        "\n## Training\n\n`python -m app.run_record` prepares the data, trains, evaluates and writes "
        "`run/run-record.json`, which Rihmasto registers as a model version (Releases, Model versions). Fill in "
        "`app/data_cards.json` and state the metric's threshold first: `tests/test_training.py` fails until it "
        "holds. A model's own dependencies go in `app/requirements.txt`.\n")
    outputs = ("# a training run's outputs (app/run_record.py)", "model/", "run/", "dataset/train.jsonl",
               "dataset/eval.jsonl")
    ignore = base.get(".gitignore", "") + "".join(line + chr(10) for line in outputs)
    return {**base, "README.md": readme, ".gitignore": ignore,
            "app/config.json": json.dumps(CONFIG, indent=2) + "\n",
            "app/data_cards.json": json.dumps(DATA_CARDS, indent=2) + "\n",
            "app/requirements.txt": "# the model's own dependencies, pinned (the starter needs none)\n",
            "app/common.py": COMMON_PY, "app/prepare.py": PREPARE_PY, "app/train.py": TRAIN_PY,
            "app/evaluate.py": EVALUATE_PY, "app/run_record.py": RUN_RECORD_PY,
            "dataset/raw.jsonl": raw_rows(), "tests/test_training.py": TEST_TRAINING_PY}


def files(title: str, pid: str, maturity: str, look: str = "neutral", *, sign_in: bool = False) -> dict[str, str]:
    """Every file of a training product: the small capability's (kernel/scaffold.py) plus the training's."""
    from kernel import scaffold

    base = scaffold.files(title, pid, maturity, look=look, template="capability", sign_in=sign_in)
    return training_files(base, title, pid, maturity)


def describe() -> dict[str, Any]:
    """What the template holds, for the profile's note and the guide."""
    return {"template": TEMPLATE, "files": sorted(training_files({"README.md": ""}, "", "", "demo"))}
