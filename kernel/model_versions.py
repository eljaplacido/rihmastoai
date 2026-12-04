"""Model versions: a register per project, a person's promotion and a one-step rollback (FR-MLO1, D-0020).

A model or adapter a project trains is registered as a **version** (``model_versions.json`` in the project folder,
written under its lock) with what makes it reproducible and judgeable:

- its weights (or adapter) digest and the base model it starts from;
- every dataset pinned by sha256, each with its **data card**: source, licence, personal data yes or no, retention;
- the **run record**: config hash, seed and command (the training template's app/run_record.py writes one,
  kernel/training_template.py);
- the **evaluation report**: the metric, its threshold and direction, the value on the visible evaluation set and
  that set's hash, the holdout's result as **pass or fail only** (its scores and data stay in holdout custody), and
  the regression against the base model and the version before, computed here;
- its **model card**: what it is for and its limits, in words.

A version is a ``candidate`` when registered. A named person **promotes** it to ``staging``, then to ``production``,
each a signed act with a reason; the **eval gate** must hold for either: the metric measured, its threshold stated
and met, the holdout passed, and no regression against the version in production. "Not measured" never passes: it
blocks and says why. A promotion to production supersedes the version that ran before. **Rollback** puts the
previous production version back in one step, signed. Every act is one record in the project's ledger
(``model_version_registered``, ``model_version_promoted``, ``model_rolled_back``, ``model_eval_measured``).

**Measure** records a re-measured evaluation of a version (the product's own evaluation run, a person, or CI on a
person's word): kernel/model_drift.py reads these to propose a retrain, which a person approves.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person
from kernel.store import Factory, Project, updating_json

FILE = "model_versions.json"
STAGES = ("candidate", "staging", "production", "superseded", "rolled_back")
NEXT = {"candidate": "staging", "staging": "production"}
REGISTRARS = ("developer", "ai_architect", "it")
PROMOTERS = {"staging": ("developer", "ai_architect", "product_owner", "business_owner", "it", "operations"),
             "production": ("product_owner", "business_owner", "it", "operations")}
STAGERS = PROMOTERS["staging"]   # who may promote at all; production is narrower (PROMOTERS["production"])
ROLLERS = ("operations", "it", "developer", "product_owner", "ai_architect")
MEASURERS = ("developer", "ai_architect", "it", "operations")
HOLDOUT = ("passed", "failed", "not measured")
NOT_MEASURED = "not measured"
TOLERANCE = 0.0     # a regression against the version in production by more than this blocks the gate
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._:/@+-]{0,119}\Z")


class ModelVersionRefused(DecisionRefused):
    """A register, promotion, rollback or measurement the rules refuse: the reason says which."""


class NoSuchVersion(KeyError, ValueError):
    """A version the register does not hold (a ValueError too, so a route answers 400, not 500)."""


# -- reading ------------------------------------------------------------------------------------------------------

def _doc(project: Project) -> dict[str, Any]:
    doc = project.read(FILE, None)
    return doc if isinstance(doc, dict) else {"versions": [], "production_history": []}


def versions(project: Project) -> list[dict[str, Any]]:
    """Every registered version, oldest first."""
    return [v for v in _doc(project).get("versions") or [] if isinstance(v, dict)]


def get(project: Project, version: int) -> dict[str, Any]:
    found = next((v for v in versions(project) if v.get("version") == version), None)
    if found is None:
        raise NoSuchVersion(f"{project.pid} has no model version {version}")
    return found


def in_production(project: Project) -> dict[str, Any] | None:
    return next((v for v in versions(project) if v.get("stage") == "production"), None)


def previous_production(project: Project) -> dict[str, Any] | None:
    """The version that ran in production before the one that runs now: what a rollback puts back."""
    by_num = {v["version"]: v for v in versions(project) if isinstance(v.get("version"), int)}
    now = in_production(project)
    for n in reversed(_doc(project).get("production_history") or []):
        v = by_num.get(n) if isinstance(n, int) else None
        if v is not None and (now is None or n != now["version"]) and v.get("stage") == "superseded":
            return v
    return None


def value_of(v: dict[str, Any]) -> float | None:
    """The newest measured value of a version's metric: its last re-measurement, else its evaluation report's."""
    evals = [e for e in v.get("evals") or [] if isinstance(e.get("value"), (int, float))]
    if evals:
        return float(evals[-1]["value"])
    got = (v.get("evaluation") or {}).get("value")
    return float(got) if isinstance(got, (int, float)) else None


def meets(evaluation: dict[str, Any], value: float | None) -> bool | None:
    """Whether ``value`` meets the evaluation's threshold in its direction; None when either is not measured."""
    threshold = evaluation.get("threshold")
    if value is None or not isinstance(threshold, (int, float)):
        return None
    return value >= threshold if evaluation.get("higher_is_better", True) else value <= threshold


def gate(project: Project, v: dict[str, Any]) -> dict[str, Any]:
    """The eval gate of a version: holds, or each reason it does not (not measured is a reason, never a pass)."""
    ev = v.get("evaluation") or {}
    value, why = value_of(v), []
    if value is None:
        why.append(f"{NOT_MEASURED}: no value of {ev.get('metric', 'its metric')} on the evaluation set")
    if not isinstance(ev.get("threshold"), (int, float)):
        why.append(f"{NOT_MEASURED}: no threshold is stated for {ev.get('metric', 'its metric')}")
    if meets(ev, value) is False:
        why.append(f"{ev.get('metric')} {value} does not meet its threshold {ev.get('threshold')}")
    holdout = ev.get("holdout", NOT_MEASURED)
    if holdout != "passed":
        why.append("the holdout failed" if holdout == "failed" else f"the holdout is {NOT_MEASURED}")
    prod = in_production(project)
    if prod is not None and prod["version"] != v["version"] and value is not None:
        theirs = value_of(prod)
        if theirs is not None and _worse(ev, value, theirs):
            why.append(f"it regresses against version {prod['version']} in production ({value} vs {theirs})")
    return {"holds": not why, "why": why, "value": value}


def _worse(ev: dict[str, Any], mine: float, theirs: float) -> bool:
    return mine < theirs - TOLERANCE if ev.get("higher_is_better", True) else mine > theirs + TOLERANCE


def view(project: Project) -> dict[str, Any]:
    """The register as the cockpit shows it: each version with its gate, what runs, what a rollback restores."""
    from kernel import model_drift

    rows = [dict(v, gate=gate(project, v)) for v in reversed(versions(project))]
    prod, prev = in_production(project), previous_production(project)
    return {"project": project.pid, "profile": project.meta.get("profile"), "versions": rows,
            "production": prod["version"] if prod else None, "rollback_to": prev["version"] if prev else None,
            "registrars": list(REGISTRARS), "promoters": {k: list(v) for k, v in PROMOTERS.items()},
            "rollers": list(ROLLERS), "measurers": list(MEASURERS), "checkers": list(model_drift.CHECKERS),
            "scope": "project"}


def trend(factory: Factory) -> dict[str, Any]:
    """The production versions' evaluations over time across projects (the eval_trend widget)."""
    rows = []
    for p in factory.projects():
        prod = in_production(p) if not p.pid.startswith("_") else None
        if prod is None:
            continue
        ev = prod.get("evaluation") or {}
        points = [ev.get("value")] + [e.get("value") for e in prod.get("evals") or []]
        rows.append({"project": p.pid, "title": p.meta.get("title"), "version": prod["version"],
                     "metric": ev.get("metric"), "threshold": ev.get("threshold"),
                     "values": [x for x in points if isinstance(x, (int, float))], "holds": gate(p, prod)["holds"]})
    if not rows:
        return {"measured": False, "why": "no model version runs in production yet: its evals appear here once a "
                                          "person promotes one and they are re-measured"}
    return {"measured": True, "rows": rows, "why": f"{len(rows)} model version(s) in production"}


# -- validating what is registered -------------------------------------------------------------------------------

def _text(value: Any, what: str, limit: int = 300, *, required: bool = True) -> str:
    text = str(value or "").strip()
    if required and not text:
        raise ModelVersionRefused(f"{what} is required")
    if len(text) > limit:
        raise ModelVersionRefused(f"{what} is at most {limit} characters")
    return text


def _sha(value: Any, what: str) -> str:
    text = str(value or "").strip().lower()
    if not _HEX.match(text):
        raise ModelVersionRefused(f"{what} is a sha256: 64 hexadecimal characters")
    return text


def _dataset(d: Any) -> dict[str, Any]:
    if not isinstance(d, dict):
        raise ModelVersionRefused("each dataset is an object with name, sha256 and its data card")
    given = d.get("card")
    card: dict[str, Any] = given if isinstance(given, dict) else {}
    personal = card.get("personal_data")
    if not isinstance(personal, bool):
        raise ModelVersionRefused(f"the data card of {d.get('name')!r} says personal_data: true or false")
    return {"name": _text(d.get("name"), "a dataset's name", 120), "sha256": _sha(d.get("sha256"), "a dataset's hash"),
            "card": {"source": _text(card.get("source"), "a data card's source"),
                     "licence": _text(card.get("licence"), "a data card's licence", 120),
                     "personal_data": personal, "retention": _text(card.get("retention"), "a data card's retention")}}


def _number(value: Any, what: str) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModelVersionRefused(f"{what} is a number")
    return float(value)


def _evaluation(ev: Any) -> dict[str, Any]:
    ev = ev if isinstance(ev, dict) else {}
    holdout = str(ev.get("holdout") or NOT_MEASURED)
    if holdout not in HOLDOUT:
        raise ModelVersionRefused("the holdout's result is passed, failed or not measured: its scores stay in custody")
    return {"metric": _text(ev.get("metric"), "the evaluation's metric", 80),
            "threshold": _number(ev.get("threshold"), "the threshold"), "value": _number(ev.get("value"), "the value"),
            "higher_is_better": ev.get("higher_is_better", True) is not False,
            "visible_set_sha256": _sha(ev.get("visible_set_sha256"), "the visible evaluation set's hash"),
            "holdout": holdout, "base_value": _number(ev.get("base_value"), "the base model's value")}


def _run(run: Any) -> dict[str, Any]:
    run = run if isinstance(run, dict) else {}
    seed = run.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ModelVersionRefused("the run record's seed is a whole number: a run is reproduced from it")
    return {"config_sha256": _sha(run.get("config_sha256"), "the run record's config hash"), "seed": seed,
            "command": _text(run.get("command"), "the run record's command", 300)}


def checked(body: dict[str, Any]) -> dict[str, Any]:
    """What a register call names, checked and in its stored shape (no person, stage or version yet)."""
    datasets = body.get("datasets")
    if not isinstance(datasets, list) or not datasets or len(datasets) > 20:
        raise ModelVersionRefused("name the datasets it was trained on (1 to 20), each pinned by sha256")
    base = _text(body.get("base_model"), "the base model", 120)
    if not _NAME.match(base):
        raise ModelVersionRefused("the base model is a plain name")
    return {"weights_sha256": _sha(body.get("weights_sha256"), "the weights or adapter digest"), "base_model": base,
            "datasets": [_dataset(d) for d in datasets], "run": _run(body.get("run")),
            "evaluation": _evaluation(body.get("evaluation")),
            "model_card": _text(body.get("model_card"), "the model card (what it is for and its limits)", 4000)}


def signer(project: Project, person: str, persona: str, may: tuple[str, ...], act: str) -> None:
    from kernel.access import require

    if not is_person(person):
        raise ModelVersionRefused(f"{person!r} is not a person: a named person {act}")
    if persona not in PERSONAS or persona not in may:
        raise ModelVersionRefused(f"a {persona} may not do that: a {' or '.join(may)} {act}")
    require(project, person, persona)


def _regression(ev: dict[str, Any], prev: dict[str, Any] | None) -> dict[str, Any]:
    value = ev.get("value")

    def delta(other: Any) -> float | None:
        return round(value - other, 6) if isinstance(value, float) and isinstance(other, (int, float)) else None

    return {"vs_base": delta(ev.get("base_value")), "vs_previous": delta(value_of(prev)) if prev else None,
            "previous": prev["version"] if prev else None}


# -- the acts -----------------------------------------------------------------------------------------------------

def register(project: Project, body: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    """Register a new version as a candidate, signed; the regression is computed against the version before."""
    signer(project, person, persona, REGISTRARS, "registers a model version")
    entry = checked(body)
    at = project.factory.clock.stamp()
    with updating_json(project.path(FILE), {"versions": [], "production_history": []}) as doc:
        rows = doc.setdefault("versions", [])
        prev = rows[-1] if rows else None
        entry["evaluation"]["regression"] = _regression(entry["evaluation"], prev)
        entry.update(version=len(rows) + 1, stage="candidate", registered_at=at, by=person, persona=persona,
                     evals=[], history=[])
        rows.append(entry)
    project.log("model_version_registered", {"version": entry["version"], "weights_sha256": entry["weights_sha256"],
                                             "datasets": [d["sha256"] for d in entry["datasets"]],
                                             "config_sha256": entry["run"]["config_sha256"], "person": person,
                                             "persona": persona})
    return dict(entry, gate=gate(project, entry))


def _moved(v: dict[str, Any], to: str, at: str, person: str, persona: str, reason: str) -> None:
    v["history"] = (v.get("history") or [])[-49:] + [{"at": at, "from": v["stage"], "to": to, "person": person,
                                                      "persona": persona, "reason": reason}]
    v["stage"] = to


def promote(project: Project, version: int, to: str, *, person: str, persona: str, reason: str) -> dict[str, Any]:
    """Promote a version one step (candidate to staging, staging to production), signed, when its gate holds."""
    if to not in PROMOTERS:
        raise ModelVersionRefused("a version is promoted to staging or production")
    signer(project, person, persona, PROMOTERS[to], f"promotes a model version to {to}")
    why = _text(reason, "the reason for the promotion", 500)
    v = get(project, version)
    if NEXT.get(v["stage"]) != to:
        raise ModelVersionRefused(f"version {version} is a {v['stage']}: it goes to {NEXT.get(v['stage'], 'nowhere')} "
                                  "next, one step at a time")
    held = gate(project, v)
    if not held["holds"]:
        raise ModelVersionRefused(f"the eval gate of version {version} does not hold: {'; '.join(held['why'])}")
    at = project.factory.clock.stamp()
    with updating_json(project.path(FILE), {"versions": [], "production_history": []}) as doc:
        for row in doc["versions"]:
            if to == "production" and row["stage"] == "production":
                _moved(row, "superseded", at, person, persona, f"version {version} was promoted")
            if row["version"] == version:
                _moved(row, to, at, person, persona, why)
        if to == "production":
            doc["production_history"] = (doc.get("production_history") or [])[-49:] + [version]
    project.log("model_version_promoted", {"version": version, "to": to, "reason": why, "person": person,
                                           "persona": persona, "value": held["value"]})
    return dict(get(project, version), gate=held)


def rollback(project: Project, *, person: str, persona: str, reason: str) -> dict[str, Any]:
    """Put the previous production version back in one step, signed; the one running now is marked rolled back."""
    signer(project, person, persona, ROLLERS, "rolls a model back")
    why = _text(reason, "the reason for the rollback", 500)
    now, back = in_production(project), previous_production(project)
    if now is None or back is None:
        raise ModelVersionRefused("there is no earlier production version to go back to" if now else
                                  "no model version runs in production")
    at = project.factory.clock.stamp()
    with updating_json(project.path(FILE), {"versions": [], "production_history": []}) as doc:
        for row in doc["versions"]:
            if row["version"] == now["version"]:
                _moved(row, "rolled_back", at, person, persona, why)
            elif row["version"] == back["version"]:
                _moved(row, "production", at, person, persona, f"rolled back from version {now['version']}: {why}")
        doc["production_history"] = (doc.get("production_history") or [])[-49:] + [back["version"]]
    project.log("model_rolled_back", {"from": now["version"], "to": back["version"], "reason": why, "person": person,
                                      "persona": persona})
    return {"project": project.pid, "from": now["version"], "to": back["version"], "reason": why}


def measure(project: Project, version: int, value: Any, *, person: str, persona: str,
            source: str = "") -> dict[str, Any]:
    """Record a re-measured value of a version's metric on its evaluation set, signed (kernel/model_drift.py)."""
    signer(project, person, persona, MEASURERS, "records a model evaluation")
    got = _number(value, "the measured value")
    if got is None:
        raise ModelVersionRefused("a measurement has a value: a run that could not measure is not recorded as one")
    get(project, version)
    entry = {"at": project.factory.clock.stamp(), "value": got, "by": person, "persona": persona,
             "source": _text(source, "where it was measured", 200, required=False) or "a person's run"}
    with updating_json(project.path(FILE), {"versions": [], "production_history": []}) as doc:
        for row in doc["versions"]:
            if row["version"] == version:
                row["evals"] = (row.get("evals") or [])[-199:] + [entry]
    project.log("model_eval_measured", {"version": version, "value": got, "person": person, "persona": persona,
                                        "source": entry["source"]})
    return dict(get(project, version), gate=gate(project, get(project, version)))
