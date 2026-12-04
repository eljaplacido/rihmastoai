"""Stage 8, model versions and the causal layer on the command line (FR-STG8, FR-MLO1, FR-MLO3, FR-CAU1).

    rihmasto maintain show <pid> [--json]                          stage-8 health and the steps by rule
    rihmasto maintain enter <pid> --reason R --person P --persona X  Move to maintain (signed)
    rihmasto maintain retire <pid> --reason R --person P --persona X retire it: archived, records kept (signed)
    rihmasto maintain effect <pid> [--release N] [--json]          did the release help: paired effect and ladder
    rihmasto claim-check <pid> --file F [--json]                   the claim check on a text (reads only)
    rihmasto model-version list <pid> [--json]                     the register, each version's gate, the drift
    rihmasto model-version register <pid> --record run/run-record.json --person P --persona X
    rihmasto model-version promote <pid> <n> --to staging|production --reason R --person P --persona X
    rihmasto model-version rollback <pid> --reason R --person P --persona X
    rihmasto model-version measure <pid> <n> --value V [--source S] --person P --persona X
    rihmasto model-version drift <pid> --person P --persona X      read drift; file a retrain proposal when it drifts

Each prints its answer in a line or a few (``--json``: its record). A refusal is one line and exit 2.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel.asks_cli import _signed  # --person and --persona, required

Args = argparse.Namespace


def _cmd(sub: Any, name: str, help_: str, *, signed: bool = False, json_: bool = False) -> argparse.ArgumentParser:
    p: argparse.ArgumentParser = sub.add_parser(name, help=help_)
    p.add_argument("pid")
    if signed:
        _signed(p)
    if json_:
        p.add_argument("--json", action="store_true")
    return p


def add_parsers(sub: Any) -> None:
    m = sub.add_parser("maintain", help="a project in service: stage-8 health, move to maintain, retire (FR-STG8)"
                       ).add_subparsers(dest="sub", required=True)
    _cmd(m, "show", "stage-8 health and the steps by rule", json_=True)
    _cmd(m, "enter", "move it into maintain and evolve (signed)", signed=True).add_argument("--reason", required=True)
    _cmd(m, "retire", "retire it: archived, its records kept (signed)", signed=True).add_argument("--reason",
                                                                                               required=True)
    _cmd(m, "effect", "did the release help: paired effect and decision ladder", json_=True).add_argument(
        "--release", type=int, default=None)
    c = _cmd(sub, "claim-check", "the claim check on a text: numbers and causal words against the records", json_=True)
    c.add_argument("--file", required=True, help="the text to check")
    v = sub.add_parser("model-version", help="a project's model versions: register, promote, roll back (FR-MLO1)"
                       ).add_subparsers(dest="sub", required=True)
    _cmd(v, "list", "the register, each version's eval gate, the drift", json_=True)
    _cmd(v, "register", "register a training run's record as a candidate (signed)", signed=True).add_argument(
        "--record", required=True, help="the run record (app/run_record.py writes run/run-record.json)")
    pr = _cmd(v, "promote", "promote a version one step, when its eval gate holds (signed)", signed=True)
    pr.add_argument("version", type=int)
    pr.add_argument("--to", required=True, choices=("staging", "production"))
    pr.add_argument("--reason", required=True)
    _cmd(v, "rollback", "the previous production version back, in one step (signed)", signed=True).add_argument(
        "--reason", required=True)
    me = _cmd(v, "measure", "record a re-measured evaluation of a version (signed)", signed=True)
    me.add_argument("version", type=int)
    me.add_argument("--value", type=float, required=True)
    me.add_argument("--source", default="")
    _cmd(v, "drift", "read the drift; file a retrain proposal when it drifts (signed)", signed=True)


def _show(f: Any, a: Args) -> dict[str, Any]:
    from kernel import maintain_chat, stage8

    h = stage8.maintain_health(f, f.project(a.pid))
    return h | {"said": "; ".join(maintain_chat._lines(h)) + ". Next: " + "; ".join(n["why"] for n in h["next"])}


def _enter(f: Any, a: Args) -> dict[str, Any]:
    from kernel import maintain_stage

    out = maintain_stage.enter(f.project(a.pid), person=a.person, persona=a.persona, reason=a.reason)
    return out | {"said": f"{a.pid} is in maintain and evolve (stage 8): {out['why']}"}


def _retire(f: Any, a: Args) -> dict[str, Any]:
    from kernel import stage8

    out = stage8.retire(f, f.project(a.pid), person=a.person, persona=a.persona, reason=a.reason)
    return out | {"said": f"{a.pid} is retired and archived (restorable, its records kept)."}


def _effect(f: Any, a: Args) -> dict[str, Any]:
    from kernel.causal_effects import release_effect

    out = release_effect(f.project(a.pid), a.release)
    return out | {"said": f"{out['effect']['why']}. Ladder: {out['ladder']['rung']}, {out['ladder']['why']}."}


def _claims(f: Any, a: Args) -> dict[str, Any]:
    from kernel import claim_check

    out = claim_check.check(f, f.project(a.pid), Path(a.file).read_text(encoding="utf-8"))
    return out | {"said": out["verdict"] + "".join(f"\n  {p}" for p in out["problems"])}


def _list(f: Any, a: Args) -> dict[str, Any]:
    from kernel import model_drift, model_versions

    project = f.project(a.pid)
    view = model_versions.view(project) | {"drift": model_drift.read(f, project)}
    rows = [f"v{v['version']} {v['stage']}: " + ("gate holds" if v["gate"]["holds"] else "; ".join(v["gate"]["why"]))
            for v in view["versions"]]
    return view | {"said": "\n".join(rows) or "No model version registered yet."}


def _register(f: Any, a: Args) -> dict[str, Any]:
    from kernel import model_versions

    record = json.loads(Path(a.record).read_text(encoding="utf-8"))
    out = model_versions.register(f.project(a.pid), record, person=a.person, persona=a.persona)
    return out | {"said": f"Registered version {out['version']} as a candidate."}


def _promote(f: Any, a: Args) -> dict[str, Any]:
    from kernel import model_versions

    out = model_versions.promote(f.project(a.pid), a.version, a.to, person=a.person, persona=a.persona,
                                 reason=a.reason)
    return out | {"said": f"Version {a.version} is in {a.to}."}


def _rollback(f: Any, a: Args) -> dict[str, Any]:
    from kernel import model_versions

    out = model_versions.rollback(f.project(a.pid), person=a.person, persona=a.persona, reason=a.reason)
    return out | {"said": f"Rolled back from version {out['from']} to {out['to']}."}


def _measure(f: Any, a: Args) -> dict[str, Any]:
    from kernel import model_versions

    out = model_versions.measure(f.project(a.pid), a.version, a.value, person=a.person, persona=a.persona,
                                 source=a.source or "the command line")
    return out | {"said": f"Recorded {a.value} for version {a.version}."}


def _drift(f: Any, a: Args) -> dict[str, Any]:
    from kernel import model_drift

    out = model_drift.check(f, f.project(a.pid), person=a.person, persona=a.persona)
    return out | {"said": out["why"] + (f"; retrain proposal {out['card']}" if out.get("card") else "")}


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "maintain show": _show, "maintain enter": _enter, "maintain retire": _retire, "maintain effect": _effect,
    "claim-check": _claims, "model-version list": _list, "model-version register": _register,
    "model-version promote": _promote, "model-version rollback": _rollback, "model-version measure": _measure,
    "model-version drift": _drift,
}


def handlers(show: Callable[[Any], Any], say: Callable[..., Any] | None = None
             ) -> dict[str, Callable[[Any, Args], int]]:
    """Each command prints its answer's words, or its record with ``--json``; a refusal is one line, exit 2."""
    from kernel import devcli

    words = show if say is None else (lambda res: say(res.get("said", res)))

    def command(name: str) -> Callable[[Any, Args], int]:
        return lambda f, a: devcli._run(show if getattr(a, "json", False) else words, name, COMMANDS[name])(f, a)

    return {name: command(name) for name in COMMANDS}
