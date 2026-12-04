"""Fixtures for stage 8, the model register and the causal layer (FR-STG8, FR-MLO1, FR-MLO3, FR-CAU2).

``write_rows`` gives tests/test_brief_ln.py the signed writes of cockpit/maintain_routes.py and
cockpit/model_versions_routes.py; ``cli_writes`` gives tests/test_access.py the signed commands of kernel/stages_cli.py.
``record`` is a run record as app/run_record.py writes one; ``in_service`` makes a project at stage 7 whose release
was promoted to production, optionally with a production probe round on it.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from write_sweep_smc import _sha as sha  # noqa: E402  (a word's sha256, as the write sweep's run record)

PERSON = "Aino Example"


def record(value: float = 0.9, *, threshold: float = 0.8, holdout: str = "passed", **more: Any) -> dict[str, Any]:
    """A run record whose eval gate holds by default."""
    doc = {"weights_sha256": sha(f"weights {value}"), "base_model": "logistic-regression",
           "datasets": [{"name": "train", "sha256": sha("train rows"),
                         "card": {"source": "synthetic rows", "licence": "CC0-1.0", "personal_data": False,
                                  "retention": "kept with the run record"}}],
           "run": {"config_sha256": sha("config"), "seed": 7, "command": "python app/train.py"},
           "evaluation": {"metric": "accuracy", "threshold": threshold, "value": value, "higher_is_better": True,
                          "visible_set_sha256": sha("eval rows"), "holdout": holdout, "base_value": 0.5},
           "model_card": "A small classifier for tests: what it is for and its limits."}
    doc.update(more)
    return doc


def in_production(project: Any, versions: int = 2, person: str = PERSON) -> None:
    """``versions`` model versions registered and promoted through to production, one after the other."""
    from kernel import model_versions as mv

    for n in range(versions):
        v = mv.register(project, record(0.9, weights_sha256=sha(f"weights {n}")), person=person,
                        persona="developer")["version"]
        mv.promote(project, v, "staging", person=person, persona="developer", reason="its gate holds")
        mv.promote(project, v, "production", person=person, persona="product_owner", reason=f"round {n + 1}")


def in_service(project: Any, *, release: int = 2, probe: str | None = None) -> None:
    """A project at stage 7: ``release`` promoted to production; ``probe`` a production probe round's verdict on it."""
    from kernel.store import write_json

    at = project.factory.clock.stamp()
    write_json(project.path("releases", f"{release}.json"),
               {"release": release, "maturity": "production", "state": "done", "revision": "abc123", "steps": [],
                "promoted": {"environment": "production", "at": at, "by": PERSON}})
    project.update_meta(stage=7, maturity="production")
    if probe:
        folder = project.path("ops")
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "probes.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"environment": "production", "slot": "current", "release": release, "verdict": probe,
                                 "at": project.factory.clock.stamp(), "checks": 1}) + "\n")


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The signed writes: the model register on the built project, maintain and retire on a project in service, a
    cause of an open incident stated as a hypothesis."""
    from unittest import mock

    from kernel import incidents

    b = w["built"]
    with mock.patch("kernel.access.require", lambda *a, **k: None):   # the fixture's own setup, as with access open
        in_production(b, 2)                                   # a rollback has a version to go back to
    service = case.new(mode="assume", maturity="production", title="Service desk")
    in_service(service, probe="passed")
    iid = incidents.open_incident(case.factory, kind="server_error", where="/api/x", message="boom",
                                  project=b.pid)["id"]
    base = f"/api/projects/{b.pid}/model-versions"

    def signed(persona: str, **more: Any) -> Any:
        return lambda who, got: {**more, "person": who, "persona": persona}

    return [("post_model_version_register", "POST", f"{base}/register", signed("developer", record=record(0.92))),
            ("post_model_version_promote", "POST", f"{base}/3/promote",
             signed("developer", to="staging", reason="its gate holds")),
            ("post_model_version_measure", "POST", f"{base}/2/measure", signed("operations", value=0.7,
                                                                             source="the weekly eval")),
            ("post_model_drift_check", "POST", f"{base}/drift-check", signed("operations")),
            ("post_model_version_rollback", "POST", f"{base}/rollback", signed("operations", reason="it drifts")),
            ("post_maintain_enter", "POST", f"/api/projects/{service.pid}/maintain/enter",
             signed("product_owner", reason="it runs and was measured")),
            ("post_project_retire", "POST", f"/api/projects/{service.pid}/retire",
             signed("business_owner", reason="replaced by the new desk")),
            ("post_incident_cause", "POST", f"/api/incidents/{iid}/cause",
             signed("developer", cause="a missing index on the loans table"))]


def cli_writes(pid: str, tmp: Any = None) -> dict[str, list[str]]:
    who = ["--person", "Mallory Example"]
    record_file = str((tmp or ".") / "run-record.json") if tmp is not None else "run-record.json"
    return {"maintain enter": ["maintain", "enter", pid, "--reason", "in service", *who, "--persona", "developer"],
            "maintain retire": ["maintain", "retire", pid, "--reason", "replaced", *who, "--persona", "it"],
            "model-version register": ["model-version", "register", pid, "--record", record_file, *who,
                                       "--persona", "developer"],
            "model-version promote": ["model-version", "promote", pid, "1", "--to", "staging", "--reason", "holds",
                                      *who, "--persona", "developer"],
            "model-version rollback": ["model-version", "rollback", pid, "--reason", "drifts", *who,
                                       "--persona", "operations"],
            "model-version measure": ["model-version", "measure", pid, "1", "--value", "0.8", *who,
                                      "--persona", "developer"],
            "model-version drift": ["model-version", "drift", pid, *who, "--persona", "developer"]}


def cli(factory: Any, *argv: str) -> tuple[int, str, str]:
    """``rihmasto --home <home> argv...``: its exit code, what it printed and what it said on stderr."""
    from kernel.cli import main

    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(["--home", str(factory.home), *argv])
    return code, out.getvalue(), err.getvalue()
