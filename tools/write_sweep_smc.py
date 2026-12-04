"""The write sweep's resolvers for stage 8, model versions and the causal layer (tools/write_sweep.py, FR-SWP1).

Each reads the record its operation acts on the way its own view reads it and returns the project and the arguments;
with none it raises NotPressed("nothing"):

- move to maintain: a project at stage 7 with a release in production (kernel/maintain_stage.py);
- retire: a project in service (stage 7 or 8), pressed last of all (tools/write_sweep_args.py LAST): it archives it;
- a cause of an incident: an open incident of Rihmasto's own (kernel/incidents.py), stated as a hypothesis;
- the model register: a run record registered on the main project, then promoted to staging, re-measured and checked
  for drift there; a rollback needs a version that ran in production before, which a sweep's home seldom has.
"""

from __future__ import annotations

import hashlib
import os
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_areas import _main  # the main project of the home, or NotPressed
from write_sweep_args import NotPressed, _projects

Found = tuple[Any, dict[str, Any]]
REASON = "the write sweep"


def _sha(word: str) -> str:
    return hashlib.sha256(word.encode("utf-8")).hexdigest()


def record() -> dict[str, Any]:
    """A run record as app/run_record.py writes one (kernel/training_template.py), its gate holding."""
    return {"weights_sha256": _sha("sweep weights"), "base_model": "logistic-regression",
            "datasets": [{"name": "train", "sha256": _sha("sweep train"),
                          "card": {"source": "synthetic rows the sweep made", "licence": "CC0-1.0",
                                   "personal_data": False, "retention": "kept with the run record"}}],
            "run": {"config_sha256": _sha("sweep config"), "seed": 7, "command": "python app/train.py"},
            "evaluation": {"metric": "accuracy", "threshold": 0.8, "value": 0.9, "higher_is_better": True,
                           "visible_set_sha256": _sha("sweep eval"), "holdout": "passed", "base_value": 0.5},
            "model_card": "A small classifier the write sweep registered: for checking the register only."}


def maintain_enter(f: Any) -> Found:
    from kernel.maintain_stage import MEASURED, promoted

    p = next((p for p in _projects(f) if p.meta.get("stage") == MEASURED and promoted(p) is not None), None)
    if p is None:
        raise NotPressed("nothing", "a project at stage 7 with a release in production")
    return p, {"reason": REASON}


def retire(f: Any) -> Found:
    found = sorted((p for p in _projects(f) if (p.meta.get("stage") or 0) >= 7), key=lambda p: -p.meta["stage"])
    if not found:
        raise NotPressed("nothing", "a project in service (stage 7 or 8)")
    return found[0], {"reason": REASON}


def incident_cause(f: Any) -> Found:
    from kernel import incidents

    rows = [i for i in incidents.incidents(f) if i["state"] not in incidents.DONE]
    if not rows:
        raise NotPressed("nothing", "an open incident")
    pid = rows[0].get("project")
    return (f.project(pid) if pid and not str(pid).startswith("_") else None), {
        "incident": rows[0]["id"], "cause": "a hypothesis the write sweep stated"}


def _version(p: Any, stage: str | None = None) -> dict[str, Any]:
    from kernel import model_versions

    found = [v for v in model_versions.versions(p) if stage is None or v["stage"] == stage]
    if not found:
        raise NotPressed("nothing", f"a model version{' in ' + stage if stage else ''}")
    return found[-1]


def model_register(f: Any) -> Found:
    return _main(f), {"record": record()}


def model_promote(f: Any) -> Found:
    from kernel import model_versions

    p = _main(f)
    v = next((v for v in reversed(model_versions.versions(p)) if v["stage"] in model_versions.NEXT
              and model_versions.gate(p, v)["holds"]), None)
    if v is None:
        raise NotPressed("nothing", "a model version whose eval gate holds")
    return p, {"version": v["version"], "to": model_versions.NEXT[v["stage"]], "reason": REASON}


def model_rollback(f: Any) -> Found:
    from kernel import model_versions

    p = _main(f)
    if model_versions.in_production(p) is None or model_versions.previous_production(p) is None:
        raise NotPressed("nothing", "a model version that ran in production before the one that runs")
    return p, {"reason": REASON}


def model_measure(f: Any) -> Found:
    p = _main(f)
    return p, {"version": _version(p)["version"], "value": 0.88, "source": REASON}


def model_drift(f: Any) -> Found:
    p = _main(f)
    _version(p)
    return p, {}


SMC = {"move_to_maintain": maintain_enter, "retire_project": retire, "state_incident_cause": incident_cause,
       "register_model_version": model_register, "promote_model_version": model_promote,
       "rollback_model_version": model_rollback, "measure_model_version": model_measure,
       "check_model_drift": model_drift}
