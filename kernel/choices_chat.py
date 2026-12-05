"""Initial choices stay changeable in Ask Rihma (FR-CHG1-AC-14, FR-POS6-AC-4): posture, weights, maturity and mode.

The owner (2026-11-25): "the choices made when a project starts must stay changeable." The cockpit changes them in
the Posture dialog and Project settings; this answerer reads the same changes from plain words, by rule, with no
model:

- "use the regulated posture", "switch to the production posture";
- "weight security 3", "raise cost", "lower speed";
- "require accessibility", "drop data protection" (a non-functional topic of kernel/posture.py ``TOPICS`` is required
  while its weight is 2 or more: requiring one raises its weight to 2, dropping one lowers it to 1);
- "set maturity to production", "switch the mode to socratic".

"because ..." gives the reason. It reads the project's posture and settings now (posture.of, the project's meta),
builds the state after the change (weights merged over the posture's) and answers with what the change does now and
later (kernel/posture_change.py what_changes, kernel/project_settings.py preview). A change that loosens says so and
needs a reason; a persona the route refuses is told who may. Nothing is written here: the proposal is a signed
operation the person confirms (PUT /posture, or PUT /settings). A question that names Gnomon is Gnomon's posture
(kernel/gnomon_posture/ask.py), never this one.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.ask_do import offer, op, out
from kernel.ask_records import _title  # a project's name as people say it

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "set_posture": ("Change the project's posture", "PUT", "/api/projects/{pid}/posture", ("posture", "reason"),
                    ("posture", "weights", "maturity", "mode", "reason"), "posture"),
}
_LEAD = r"^\W*(?:please\s+|rihma,?\s+|can you\s+|could you\s+)?"
GNOMON = re.compile(r"\bgnomon\b", re.I)
# "posture" is always said: "go to production" is a delivery, "the production posture" a posture (FR-POS6-AC-4)
_NAMES = r"(?:prototype|balanced|production|regulated)"
POSTURE = re.compile(_LEAD + r"(?:use|switch(?:\s+to)?|change(?:\s+to)?|move(?:\s+to)?|go\s+to|set|make\s+it|choose)"
                     r"\s+(?:the\s+|a\s+)?(?:posture\s+(?:to\s+)?(?P<name>" + _NAMES + r")\b|(?P<name2>" + _NAMES
                     + r")\s+posture\b)", re.I)
WEIGHT = re.compile(r"\b(?:weight|set)\s+(?:the\s+)?(?P<w>ux|security|compliance|speed|cost)(?:\s+weight)?\s+(?:to\s+|"
                    r"at\s+)?"
                    r"(?P<n>[0-3])\b|\bweight\s+(?:of\s+)?(?P<w2>ux|security|compliance|speed|cost)\s+(?:to\s+)?(?P<n2"
                    r">[0-3])\b",
                    re.I)
NUDGE = re.compile(_LEAD + r"(?P<how>raise|lower|increase|decrease|reduce)\s+(?:the\s+)?(?P<w>ux|security|compliance|"
                   r"speed|cost)(?:\s+weight)?\b", re.I)
TOPIC = re.compile(_LEAD + r"(?P<how>require|need|add|drop|remove|stop\s+requiring|no\s+longer\s+require)\s+(?:the\s+)?"
                   r"(?P<t>accessibility|security|threat model|record[- ]keeping|data protection)\b"
                   r"(?!\s+(?:checks?|scans?|reviews?|approvals?)\b)", re.I)   # a level of checks is the loop's (HITL2)
MATURITY = re.compile(r"\b(?:set|change|switch|move|raise|lower)\s+(?:the\s+)?maturity\s+(?:to\s+)?"
                      r"(?P<m>explore|demo|pilot|production)\b", re.I)
MODE = re.compile(r"\b(?:set|change|switch)\s+(?:the\s+)?mode\s+(?:to\s+)?(?P<m>socratic|mixed|assume)\b", re.I)
BECAUSE = re.compile(r"\b(?:because|since|reason:?)\s+(?P<r>.{3,300})$", re.I)   # never "as": "as a test" is no reason
TOPIC_NAMES = {"accessibility": "accessibility", "security": "security", "threat model": "security",
               "record keeping": "record_keeping", "data protection": "data_protection"}


def _reason(question: str) -> str:
    m = BECAUSE.search(question)
    return m.group("r").strip().rstrip(".") if m else ""


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/overview"


def _weights(question: str, current: dict[str, int]) -> tuple[dict[str, int], list[str]]:
    """The weights the words change, over the current ones, and what each change says."""
    from kernel.posture import TOPICS

    w, said = dict(current), []
    for m in WEIGHT.finditer(question):
        name, n = (m.group("w") or m.group("w2")).lower(), int(m.group("n") or m.group("n2"))
        w[name] = n
        said.append(f"{name} weight {current.get(name, 0)} to {n}")
    nudge = NUDGE.search(question)
    if nudge:
        name, up = nudge.group("w").lower(), nudge.group("how").lower() in ("raise", "increase")
        n = max(0, min(3, current.get(name, 0) + (1 if up else -1)))
        w[name] = n
        said.append(f"{name} weight {current.get(name, 0)} to {n}")
    asked = TOPIC.search(question)
    if asked:
        topic = TOPIC_NAMES[asked.group("t").lower().replace("-", " ")]
        name = TOPICS[topic][0]
        drop = asked.group("how").lower().split()[0] in ("drop", "remove", "stop", "no")
        n = min(current.get(name, 0), 1) if drop else max(current.get(name, 0), 2)
        w[name] = n
        said.append(f"{TOPICS[topic][1]} {'no longer ' if drop else ''}required ({name} weight "
                    f"{current.get(name, 0)} to {n})")
    return w, said


def _asks(question: str) -> bool:
    return bool(POSTURE.search(question) or WEIGHT.search(question) or NUDGE.search(question)
                or TOPIC.search(question) or MATURITY.search(question) or MODE.search(question))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A change of posture, weights, maturity or mode, proposed with what it does; None when not asked."""
    q = str(question or "")
    if GNOMON.search(q) or not _asks(q) or q.rstrip().endswith("?"):
        return None
    if project is None or project.pid.startswith("_"):
        return out("A posture, its weights, the maturity and the mode are a project's: open the project first, or "
                   "name it. Rihmasto itself takes none.", "#/projects", None, matches=["posture"])
    if MATURITY.search(q) or MODE.search(q):
        return _settings(factory, q, project, persona)
    return _posture(factory, q, project, persona)


def _who_may(persona: str, setters: tuple[str, ...], what: str) -> str | None:
    if persona in setters:
        return None
    names = ", ".join(s.replace("_", " ") for s in setters)
    said = "IT" if persona == "it" else persona.replace("_", " ")
    article = "An" if said[0].lower() in "aeiou" or said == "IT" else "A"
    return (f"{article} {said} may not {what}; {names} may. Switch persona in the person chip, or ask "
            "one of them.")


def _say(text: str, project: Any, place: str = "posture") -> dict[str, Any]:
    return out(text, _route(project), place, matches=[place])


def _posture(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any]:
    from kernel import posture as kposture
    from kernel import posture_change as pc

    rec = kposture.record_of(project) or {}
    named = POSTURE.search(q)
    name = (named.group("name") or named.group("name2")).lower() if named else rec.get("name") or "balanced"
    weights, said = _weights(q, dict(rec.get("weights") or kposture.posture(name)["weights"]))
    refused = _who_may(persona, tuple(kposture.SETTERS), "choose a posture")
    if refused:
        return _say(refused, project)
    try:
        after = pc.proposed(project, name, weights)
    except ValueError as exc:
        return _say(f"I cannot propose that posture: {exc}.", project)
    if rec.get("name") == name and dict(rec.get("weights") or {}) == dict(after["weights"]):
        return _say(f"{_title(project)} already runs at the {name} posture with those weights: nothing to change.",
                    project)
    return _posture_offer(factory, q, project, persona, (rec.get("name"), name, said), after)


def _posture_head(project: Any, before: str | None, name: str, said: list[str], after: dict[str, Any],
                  changes: dict[str, Any]) -> str:
    lines = changes["now"] + changes["later"]
    head = f"{_title(project)}: {before or 'no posture'} to {name}" + (f" ({'; '.join(said)})" if said else "")
    head += "." + (" " + " ".join(after["raised"]) + "." if after["raised"] else "")
    head += (" What it does: " + "; ".join(lines) + ".") if lines else " It changes nothing already done."
    return head + (f" It loosens: {'; '.join(changes['loosens'])}." if changes["loosens"] else "")


def _posture_offer(factory: Any, q: str, project: Any, persona: str, names: tuple[str | None, str, list[str]],
                   after: dict[str, Any]) -> dict[str, Any]:
    from kernel import posture as kposture
    from kernel import posture_change as pc

    before, name, said = names
    changes = pc.what_changes(project, after)
    head = _posture_head(project, before, name, said, after, changes)
    reason = _reason(q)
    if changes["loosens"]:
        why = (_who_may(persona, tuple(kposture.LOOSENERS), "loosen a posture")
               or (None if reason else 'A change that loosens needs your reason: say it again with "because ...".'))
        if why:
            return _say(f"{head} {why}", project)
    args = {"posture": name, "weights": after["weights"], "reason": reason or f"asked Rihma: {q.strip()[:200]}"}
    made = [op(factory, "set_posture", args, persona, project, f"Set the posture to {name}"
               + (f" ({'; '.join(said)})" if said else ""))]
    answer = offer(head, made, _route(project), "posture")
    answer["preview"] = {"loosens": changes["loosens"], "now": changes["now"], "later": changes["later"],
                         "weights": after["weights"]}
    return answer


def _given(q: str) -> dict[str, str]:
    """The maturity and the mode the words name."""
    out_: dict[str, str] = {}
    for key, pattern in (("maturity", MATURITY), ("mode", MODE)):
        found = pattern.search(q)
        if found:
            out_[key] = found.group("m").lower()
    return out_


def _settings(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any]:
    from kernel.project_settings import preview
    from kernel.rewind import CHANGERS

    given = _given(q)
    refused = _who_may(persona, tuple(CHANGERS), "change what was set when the project was made")
    if refused:
        return _say(refused, project, "project_settings")
    seen = preview(project, **given)
    if not seen["changes"]:
        return _say(f"{_title(project)} already runs at " + ", ".join(f"{k} {v}" for k, v in given.items())
                    + ": nothing to change.", project, "project_settings")
    said = "; ".join(f"{f} {c['from']} to {c['to']}" for f, c in seen["changes"].items())
    rows = [r["says"] for r in seen["impact"]]
    head = f"{_title(project)}: {said}." + (" " + " ".join(rows) if rows else "")
    effect = seen.get("posture") or {}
    reason = _reason(q)
    if effect.get("refused"):
        return _say(f"{head} I cannot propose it: {effect['refused']}.", project, "project_settings")
    if effect.get("loosens") and not reason:
        return _say(f'{head} It loosens the posture: say it again with "because ...", your reason is recorded.',
                    project, "project_settings")
    args = {**given, "reason": reason or f"asked Rihma: {q.strip()[:200]}"}
    answer = offer(head, [op(factory, "change_settings", args, persona, project, "Set " + said)], _route(project),
                   "project_settings")
    answer["preview"] = {"changes": seen["changes"], "impact": rows}
    return answer
