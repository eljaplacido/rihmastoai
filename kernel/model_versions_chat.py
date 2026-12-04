"""Ask Rihma about a project's model versions (FR-MLO1, FR-MLO3), by rule from the register; nothing is written here.

- "which model version runs", "what model is in production": the version, its metric against its threshold, what a
  rollback would restore, and the next step by rule (a candidate whose gate holds is offered for promotion);
- "promote model version 3 to staging" (Finnish "nosta malliversio 3 tuotantoon"): the eval gate read first; when it
  holds, the signed ``promote_model_version`` with the reason ("because ..."), else why not and what to do;
- "roll back the model" ("palauta edellinen malli"): ``rollback_model_version`` to the previous production version;
- "record eval 0.91 for model version 2": ``measure_model_version``;
- "is the model drifting" ("ajautuuko malli"): kernel/model_drift.py's reading, and ``check_model_drift`` to file the
  retrain proposal when it drifts and none is open.

- "register this run record: {...}" (the JSON app/run_record.py wrote, pasted): ``register_model_version``, checked
  first as the register checks it, so a dataset without its card is named before anything is offered.

A persona whose act it is not is told whose it is.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.ask_do import offer, out

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "register_model_version": ("Register a model version", "POST", "/api/projects/{pid}/model-versions/register",
                               ("record",), ("record",), "model_version_register"),
    "promote_model_version": ("Promote a model version", "POST",
                              "/api/projects/{pid}/model-versions/{version}/promote", ("version", "to", "reason"),
                              ("to", "reason"), "model_version_promote"),
    "rollback_model_version": ("Roll the model back to the previous production version", "POST",
                               "/api/projects/{pid}/model-versions/rollback", ("reason",), ("reason",),
                               "model_version_rollback"),
    "measure_model_version": ("Record a model evaluation", "POST",
                              "/api/projects/{pid}/model-versions/{version}/measure", ("version", "value"),
                              ("value", "source"), "model_version_measure"),
    "check_model_drift": ("Check the model for drift and propose a retrain", "POST",
                          "/api/projects/{pid}/model-versions/drift-check", (), (), "model_drift_check"),
}
WHICH = re.compile(r"\b(?:which|what)\s+(?:model(?:\s+version)?|version\s+of\s+the\s+model)\s+(?:runs|is\s+(?:live|"
                   r"running|in\s+production))|\bmodel\s+versions?\b.*\?|\bmikä\s+malli(?:versio)?\s+on\s+tuotannossa",
                   re.I)
PROMOTE = re.compile(r"\b(?:promote|nosta)\s+(?:the\s+)?(?:model\s+)?(?:malli)?versio(?:n)?\s*(?P<v>\d+)\s+(?:to\s+)?"
                     r"(?P<to>staging|production|tuotantoon|testiin)\b", re.I)
ROLLBACK = re.compile(r"\b(?:roll\s*back|revert)\s+(?:the\s+)?model\b|\bpalauta\s+edellinen\s+malli", re.I)
MEASURE = re.compile(r"\brecord\s+(?:an?\s+)?(?:eval(?:uation)?|measurement)\s+(?:of\s+)?(?P<value>\d+(?:\.\d+)?)\s+"
                     r"for\s+(?:model\s+)?version\s+(?P<v>\d+)\b", re.I)
DRIFT = re.compile(r"\b(?:is\s+the\s+model\s+drifting|model\s+drift|does\s+the\s+model\s+still\s+hold|"
                   r"check\s+(?:the\s+)?"
                   r"model\s+for\s+drift)\b|\bajautuuko\s+malli", re.I)
REGISTER = re.compile(r"\bregister\s+(?:this|the|a)\s+(?:run\s+record|model\s+version)\b\s*:?\s*(?P<json>\{.*\})?",
                      re.I | re.S)
BECAUSE = re.compile(r"\b(?:because|since|koska)\s+(?P<r>.{3,300})$", re.I)
TO = {"tuotantoon": "production", "testiin": "staging"}


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/model_versions"


def _say(text: str, project: Any, control: str = "model_versions") -> dict[str, Any]:
    return out(text, _route(project), control)


def _reason(q: str) -> str:
    m = BECAUSE.search(q)
    return m.group("r").strip().rstrip(".") if m else f"asked Rihma: {q.strip()[:200]}"


def _whose(persona: str, may: tuple[str, ...], what: str) -> str | None:
    if persona in may:
        return None
    return (f"{what} is for the {' or '.join(m.replace('_', ' ') for m in may)} persona, not "
            f"{persona.replace('_', ' ')}: switch persona in the person chip, or ask one of them")


def _act(factory: Any, project: Any, persona: str, name: str, args: dict[str, Any], summary: str, head: str,
         control: str) -> dict[str, Any]:
    from kernel.ask_do import op

    return offer(head, [op(factory, name, args, persona, project, summary)], _route(project), control)


def _which(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import model_versions as mv

    view = mv.view(project)
    if not view["versions"]:
        return _say(f"{project.meta.get('title')} has no model version registered yet. Register the run record a "
                    "training run wrote (Model versions, Register a version; or rihmasto model-version register): "
                    "its weights, datasets with their cards, run and evaluation.", project, "model_version_register")
    prod = mv.in_production(project)
    now = (f"Version {prod['version']} runs in production ({_metric(prod)})" if prod else "No version runs in "
           "production yet")
    back = f"; a rollback would restore version {view['rollback_to']}" if view["rollback_to"] else ""
    ready = next((v for v in view["versions"] if v["stage"] in mv.NEXT and v["gate"]["holds"]), None)
    if ready is None:
        waiting = next((v for v in view["versions"] if v["stage"] in mv.NEXT), None)
        tail = (f" Version {waiting['version']} ({waiting['stage']}) waits: {'; '.join(waiting['gate']['why'])}."
                if waiting else "")
        return _say(f"{now}{back}.{tail}", project)
    to = mv.NEXT[ready["stage"]]
    whose = _whose(persona, mv.PROMOTERS[to], f"promoting to {to}")
    head = f"{now}{back}. Version {ready['version']} ({ready['stage']}) passes its eval gate."
    if whose:
        return _say(f"{head} Its promotion {whose}.", project, "model_version_promote")
    return _act(factory, project, persona, "promote_model_version",
                {"version": ready["version"], "to": to, "reason": f"its eval gate holds ({_metric(ready)})"},
                f"Promote version {ready['version']} to {to}", head, "model_version_promote")


def _metric(v: dict[str, Any]) -> str:
    from kernel import model_versions as mv

    ev, value = v.get("evaluation") or {}, mv.value_of(v)
    return f"{ev.get('metric')} {value if value is not None else 'not measured'} against {ev.get('threshold')}"


def _promote(factory: Any, project: Any, persona: str, version: int, to: str, q: str) -> dict[str, Any]:
    from kernel import model_versions as mv

    try:
        v = mv.get(project, version)
    except KeyError as exc:
        return _say(f"{exc.args[0]}.", project)
    if mv.NEXT.get(v["stage"]) != to:
        return _say(f"Version {version} is a {v['stage']}: it goes to {mv.NEXT.get(v['stage'], 'nowhere')} next, one "
                    "step at a time.", project, "model_version_promote")
    held = mv.gate(project, v)
    if not held["holds"]:
        return _say(f"Version {version}'s eval gate does not hold: {'; '.join(held['why'])}. Record a measurement or "
                    "register a version that meets it.", project, "model_version_promote")
    whose = _whose(persona, mv.PROMOTERS[to], f"promoting to {to}")
    if whose:
        return _say(f"Version {version} passes its gate; its promotion {whose}.", project, "model_version_promote")
    return _act(factory, project, persona, "promote_model_version", {"version": version, "to": to,
                                                                     "reason": _reason(q)},
                f"Promote version {version} to {to}", f"Version {version} passes its eval gate ({_metric(v)}).",
                "model_version_promote")


def _rollback(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import model_versions as mv

    now, back = mv.in_production(project), mv.previous_production(project)
    if now is None or back is None:
        return _say("There is nothing to roll back to: " + ("no earlier version ran in production." if now else
                    "no model version runs in production."), project, "model_version_rollback")
    whose = _whose(persona, mv.ROLLERS, "a rollback")
    head = f"Version {now['version']} runs; a rollback puts version {back['version']} back in one step."
    if whose:
        return _say(f"{head} It {whose}.", project, "model_version_rollback")
    return _act(factory, project, persona, "rollback_model_version", {"reason": _reason(q)},
                f"Roll back to version {back['version']}", head, "model_version_rollback")


def _drift(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import model_drift

    got = model_drift.read(factory, project)
    if not got["measured"] or not got["drifting"]:
        return _say(f"{got['why']}.", project, "model_drift_check")
    existing = model_drift.open_proposal(project, got["version"])
    if existing:
        return _say(f"It drifts: {got['why']}. The retrain proposal {existing['id']} waits on a decision in the "
                    "Inbox.", project, "model_drift_check")
    whose = _whose(persona, model_drift.CHECKERS, "a drift check")
    if whose:
        return _say(f"It drifts: {got['why']}. Filing the retrain proposal {whose}.", project, "model_drift_check")
    return _act(factory, project, persona, "check_model_drift", {}, "File the retrain proposal",
                f"It drifts: {got['why']}. A retrain proposal names the new data and the version it would "
                "replace; a person decides it, nothing retrains on its own.", "model_drift_check")


def _register(factory: Any, project: Any, persona: str, raw: str | None) -> dict[str, Any]:
    import json

    from kernel import model_versions as mv

    whose = _whose(persona, mv.REGISTRARS, "registering a version")
    if whose:
        return _say(f"It {whose}.", project, "model_version_register")
    try:
        record = json.loads(raw or "")
        mv.checked(record)
    except (ValueError, TypeError) as exc:
        said = str(exc) if raw else "paste the run record after it (the JSON app/run_record.py wrote)"
        return _say(f"Not registered: {said}. Or open Register a version, which takes the file.", project,
                    "model_version_register")
    return _act(factory, project, persona, "register_model_version", {"record": record}, "Register it as a candidate",
                "The run record holds its weights digest, datasets with their cards, run and evaluation.",
                "model_version_register")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = str(question or "")
    found = [p for p in (REGISTER, PROMOTE, ROLLBACK, MEASURE, DRIFT, WHICH) if p.search(q)]
    if not found:
        return None
    if project is None or project.pid.startswith("_"):
        return out("Model versions are a project's: open the project, then ask again.", "#/projects", None)
    m = REGISTER.search(q)
    if m:
        return _register(factory, project, persona, m.group("json"))
    m = PROMOTE.search(q)
    if m:
        to = TO.get(m.group("to").lower(), m.group("to").lower())
        return _promote(factory, project, persona, int(m.group("v")), to, q)
    if ROLLBACK.search(q):
        return _rollback(factory, project, persona, q)
    m = MEASURE.search(q)
    if m:
        from kernel import model_versions as mv

        whose = _whose(persona, mv.MEASURERS, "recording an evaluation")
        if whose:
            return _say(f"It {whose}.", project, "model_version_measure")
        return _act(factory, project, persona, "measure_model_version",
                    {"version": int(m.group("v")), "value": float(m.group("value")), "source": "said in Ask Rihma"},
                    f"Record {m.group('value')} for version {m.group('v')}", "Recorded as a re-measurement on its "
                    "evaluation set; a drift check reads it.", "model_version_measure")
    if DRIFT.search(q):
        return _drift(factory, project, persona)
    return _which(factory, project, persona)
