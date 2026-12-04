"""Ask Rihma's causal answers (FR-CAU1, FR-CAU2, FR-G9), by rule from the records; nothing is written here.

- "did this change help", "did release 3 help", "auttoiko muutos": the paired effect of the release on the production
  probe's failure rates against the release before (kernel/causal_effects.py), the decision ladder's rung (act, act
  with approval, experiment with a sized trial, refuse, or measure first) and the next step by rule: more production
  probe rounds are proposed (``accept_suggestion`` of "Probe production every 5 minutes") when the effect is not
  measured or the interval holds zero and that automation is not set up;
- "check this claim: ...", "check these release notes: ...", "tarkista väite: ...": kernel/claim_check.py on the text:
  every number against the records, every causal word against a measured effect;
- "the cause of I-0003 is ...", "I-0003 was caused by ...": ``state_incident_cause``, recorded only as a hypothesis
  (kernel/incidents.py ``state_cause``): one incident proves no cause.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.ask_do import offer, op, out

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "state_incident_cause": ("State a cause of an incident (a hypothesis)", "POST", "/api/incidents/{incident}/cause",
                             ("incident", "cause"), ("cause",), "incident_cause_hypothesis"),
}
HELPED = re.compile(r"\bdid\s+(?:this|that|the|my|our|the\s+last)?\s*(?:release\s+(?P<rel>\d+)|change|fix|release|"
                    r"deploy\w*)\s+(?:help|work|make\s+(?:it|things)\s+better)\b|\bauttoiko\s+(?:tämä\s+|se\s+)?"
                    r"(?:muutos|julkaisu|korjaus)", re.I)
CLAIM = re.compile(r"^\W*(?:please\s+)?(?:check|verify|tarkista)\s+(?:this|these|the|tämä|nämä)?\s*(?:claims?|text|"
                   r"(?:release\s+)?notes|postmortem|summary|väite\w*|teksti\w*)\s*[:\-]\s*(?P<text>.{3,})$",
                   re.I | re.S)
CAUSE = re.compile(r"\b(?:the\s+cause\s+of\s+(?P<a>I-\d{4,9})\s+(?:is|was)|(?P<b>I-\d{4,9})\s+was\s+caused\s+by|"
                   r"(?P<c>I-\d{4,9}):?n?\s+syy\s+(?:on|oli))\s+(?P<cause>.{3,300})$", re.I)


def _route(project: Any, view: str = "releases") -> str:
    return f"#/p/{project.pid}/{view}" if project is not None else "#/health"


def _probe_offered(factory: Any, project: Any, persona: str) -> bool:
    """Whether ``probe_production`` is currently offered on ``project`` and ``persona`` may accept it."""
    from kernel import automation_suggest, automations

    try:
        found = automation_suggest.scan(factory, project.pid)["suggestions"]
    except (OSError, ValueError, KeyError):
        return False
    row = next((s for s in found if s["id"] == "probe_production" and s.get("state") == "offered"), None)
    if row is None:
        return False
    kind = ((row.get("draft") or {}).get("action") or {}).get("kind", "")
    return persona in (automations.ACTIONS.get(kind) or {}).get("personas", ())


def helped(factory: Any, project: Any, persona: str, release: int | None) -> dict[str, Any]:
    from kernel.causal_effects import release_effect

    got = release_effect(project, release)
    effect, rung = got["effect"], got["ladder"]
    rel = f"release {got['release']}" if got["release"] is not None else "the newest release"
    head = (f"{rel} against release {got['before']}: {effect['why']}." if effect["measured"] else
            f"Whether {rel} helped is {effect['why']}.")
    text = f"{head} Ladder: {rung['rung']}, {rung['why']}."
    made = []
    if rung["rung"] in ("experiment", "measure first"):
        if _probe_offered(factory, project, persona):
            made = [op(factory, "accept_suggestion", {"suggestion": "probe_production"}, persona, project,
                       "Probe production every 5 minutes, for more paired rounds")]
            made = [m for m in made if m[0]]
        text += " More production probe rounds under each release measure it."
    answer = offer(text, made, _route(project), "maintain_effect") if made else out(text, _route(project, "maintain"),
                                                                                  "maintain_effect")
    answer["effect"] = got
    return answer


def claim(factory: Any, project: Any, text: str) -> dict[str, Any]:
    from kernel import claim_check

    got = claim_check.check(factory, project, text)
    if got["passed"]:
        said = (f"It keeps to the records: {len(got['numbers'])} number(s), each in the records, and no cause "
                "claimed without a measured effect.")
    else:
        said = f"It does not keep to the records: {'; '.join(got['problems'][:6])}."
    answer = out(said, _route(project, "maintain"), "claim_check")
    answer["claim_check"] = got
    return answer


def cause(factory: Any, project: Any, persona: str, iid: str, words: str) -> dict[str, Any]:
    from kernel import incidents

    try:
        doc = incidents.get(factory, iid)
    except KeyError:
        return out(f"There is no incident {iid}.", "#/health", None)
    text = words.strip().rstrip(".")
    return offer(f"{iid} ({doc.get('summary', '')[:80]}): recorded as a hypothesis, never as its cause: one incident "
                 "proves none. A cause is established by a measured effect across many (Ask: did this change help).",
                 [op(factory, "state_incident_cause", {"incident": iid, "cause": text}, persona, project,
                     f"State the hypothesis for {iid}: {text[:60]}")],
                 _route(project, "maintain"), "incident_cause_hypothesis")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = str(question or "").strip()
    m = CLAIM.search(q)
    if m:
        return claim(factory, project if project is not None and not project.pid.startswith("_") else None,
                     m.group("text"))
    m = CAUSE.search(q)
    if m:
        iid = (m.group("a") or m.group("b") or m.group("c")).upper()
        return cause(factory, project, persona, iid, m.group("cause"))
    m = HELPED.search(q)
    if m:
        if project is None or project.pid.startswith("_"):
            return out("Whether a change helped is read per project: open it, then ask again.", "#/projects", None)
        rel = m.group("rel")
        return helped(factory, project, persona, int(rel) if rel else None)
    return None
