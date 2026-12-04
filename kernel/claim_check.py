"""The claim check (FR-G9, FR-CAU1): agent-written prose keeps to what was measured.

Release notes, a postmortem, an agent's summary or an answer that cites numbers is checked before it is published:

- **numbers**: every number in the text must be one the records hold: a value in the project's ledger, its
  releases, its production probes, its model versions, or the factory's own ledger (a fraction and its percentage
  are the same number: 0.87 is 87 %). Ids (R-1, AC-3, I-0003), dates and times are not claims and are skipped;
- **causal wording**: "caused", "improved", "because of", "led to", "reduced", and in Finnish "aiheutti", "paransi",
  "johtui", "takia", "vuoksi", "ansiosta" and their kin. A sentence that says a cause passes only when it cites a
  measured paired effect: its interval, with numbers the records hold (Ask Rihma "did this change help" gives one,
  kernel/causal_effects.py). Otherwise it fails, with the fix: say what happened after, not why, or cite the effect.

``check`` returns passed or failed with each finding; it reads only and records nothing (a check before publishing,
not a gate on its own).
"""

from __future__ import annotations

import re
from typing import Any

from kernel.store import Factory, Project

_DATES = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?Z?)?\b|\b\d{1,2}:\d{2}(?::\d{2})?\b")
_NUMBER = re.compile(r"(?<![\w./-])[-+]?\d+(?:[.,]\d+)?(?:\s?%)?(?![\w/-])")
CAUSAL = re.compile(
    r"\b(?:caus(?:ed|es|ing)|because\s+of|due\s+to|led\s+to|leads\s+to|resulted\s+in|results\s+in|thanks\s+to|"
    r"improv(?:ed|es)|reduc(?:ed|es)|increas(?:ed|es)|decreas(?:ed|es)|fixed\s+by|made\s+(?:it|things)\s+"
    r"(?:better|worse)|aiheutt\w*|johtu\w*|takia|vuoksi|ansiosta|paran\w*|vähens\w*|lisäs\w*)\b", re.I)
CITES_EFFECT = re.compile(r"\b(?:paired\s+effect|interval|confidence|luottamusväli\w*)\b", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
MAX_TEXT = 20000


def _norm(x: float) -> str:
    return f"{round(x, 4):g}"


def _numbers_in(value: Any, out: set[str]) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        out.add(_norm(float(value)))
        if 0 < abs(value) <= 1:
            out.add(_norm(float(value) * 100))
        return
    if isinstance(value, dict):
        for v in value.values():
            _numbers_in(v, out)
    elif isinstance(value, list):
        for v in value[:500]:
            _numbers_in(v, out)
    elif isinstance(value, str) and len(value) < 40:
        for m in _NUMBER.finditer(_DATES.sub(" ", value)):
            out.add(_norm(_as_float(m.group(0))))


def _as_float(token: str) -> float:
    return float(token.replace("%", "").replace(",", ".").replace(" ", ""))


def known(factory: Factory, project: Project | None) -> set[str]:
    """Every number the records hold for the project (and the factory's own ledger)."""
    from kernel.learn import factory_project

    out: set[str] = set()
    holders = [p for p in (project, factory_project(factory, create=False)) if p is not None]
    for p in holders:
        for rec in p.ledger().records():
            _numbers_in((rec.get("event") or {}).get("payload"), out)
    if project is not None:
        from kernel.causal_effects import release_effect
        from kernel.deliver import releases
        from kernel.maintain_stage import canary_records, probes

        _numbers_in(releases(project), out)
        _numbers_in(probes(project)[-200:], out)
        _numbers_in(canary_records(project), out)
        _numbers_in(project.read("model_versions.json", {}), out)
        got = release_effect(project)
        eff = got.get("effect") or {}
        if eff.get("measured"):
            _numbers_in(got, out)
            out.add("95")
            for x in (eff.get("effect"), *(eff.get("interval") or ())):
                if isinstance(x, (int, float)):
                    _numbers_in(float(f"{x:.4g}"), out)
    return out


def _numbers(sentence: str) -> list[str]:
    return [m.group(0).strip() for m in _NUMBER.finditer(_DATES.sub(" ", sentence))]


UNCITED = ("a cause is claimed with no measured paired effect: say what happened after, not why, or cite the "
           "effect's interval (Ask Rihma: did this change help)")


def _causal(sentence: str, found: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A sentence's causal wording, backed when it cites an effect whose every number the records hold."""
    said = CAUSAL.search(sentence)
    if not said:
        return None
    cites = bool(CITES_EFFECT.search(sentence)) and bool(found) and all(n["backed"] for n in found)
    return {"sentence": sentence[:300], "word": said.group(0), "backed": cites,
            "why": "it cites a measured paired effect" if cites else UNCITED}


def check(factory: Factory, project: Project | None, text: str) -> dict[str, Any]:
    """The text's numbers and causal wording against the records: passed, or failed with each finding."""
    body = str(text or "")[:MAX_TEXT]
    held = known(factory, project)
    numbers: list[dict[str, Any]] = []
    causal: list[dict[str, Any]] = []
    for sentence in (s.strip() for s in _SENTENCE.split(body) if s.strip()):
        found = [{"text": n, "backed": _norm(_as_float(n)) in held} for n in _numbers(sentence)]
        numbers += found
        claim = _causal(sentence, found)
        causal += [claim] if claim else []
    problems = [f"the number {n['text']} is not in the records" for n in numbers if not n["backed"]]
    problems += [f"\"{c['word']}\" in \"{c['sentence'][:80]}\": {c['why']}" for c in causal if not c["backed"]]
    return {"project": project.pid if project is not None else None, "passed": not problems,
            "verdict": "passed" if not problems else "failed", "numbers": numbers, "causal": causal,
            "problems": problems, "checked": len(body), "records_numbers": len(held)}
