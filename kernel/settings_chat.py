"""A project's maturity, mode and title from Ask Rihma in a person's own words, English or Finnish (FR-SCH1).

kernel/choices_chat.py already takes "set maturity to production" and "switch the mode to socratic". This takes the
other ways people say it, and the title:

- "make loans production maturity", "make it pilot maturity" (a project named by its title or id, else the open one);
- "aseta kypsyydeksi tuotanto", "vaihda kypsyystaso pilotiksi", "vaihda tila sokraattiseksi";
- "rename the project to Equipment loans", "call this project Equipment loans", "nimeä projekti uudelleen X".

Before anything is offered the answer reads the settings preview (kernel/project_settings.py ``preview``, the same as
the Project settings dialog and ``POST /settings/preview``) and says the impact: a maturity that goes back to the spec
says so, a posture that refuses it says why, and a change that loosens asks for the person's reason. The proposal is
the signed ``change_settings`` operation (maturity, mode or title), PUT ``/settings`` with a
reason; a persona that may not change what was set when the project was made is told who may. Nothing is written here.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.ask_do import offer, op, out
from kernel.ask_records import _title
from kernel.choices_chat import _route  # the project's overview, where its settings are

SENT = ("title",)   # change_settings also sends a title (kernel/assistant_ops.py, the smc block)
MATURITY_FI = {"tutkimu": "explore", "kokeilu": "explore", "demo": "demo", "pilot": "pilot", "tuotanto": "production",
               "tuotanno": "production"}   # word stems: pilotiksi, tuotannoksi, tutkimukseksi
MODE_FI = {"sokraattinen": "socratic", "sokraattise": "socratic", "oletus": "assume", "olettava": "assume",
           "sekoitettu": "mixed", "sekalainen": "mixed"}
MAKE = re.compile(r"^\W*(?:please\s+)?make\s+(?P<who>.{1,80}?)\s+(?:an?\s+)?(?P<m>explore|demo|pilot|production)"
                  r"(?:\s+maturity|\s+level)\b", re.I)
MATURITY_FIN = re.compile(r"\b(?:aseta|vaihda|muuta|nosta|laske)\s+(?:projektin\s+)?kypsyy(?:s|stas[oa]|deksi)\s*"
                          r"(?:arvoon\s+|tasolle\s+|on\s+)?(?P<m>tutkimu|kokeilu|demo|pilot|tuotanto|tuotanno)\w*",
                          re.I)
MODE_FIN = re.compile(r"\b(?:aseta|vaihda|muuta)\s+(?:projektin\s+)?(?:tila|toimintatapa)\w*\s+(?P<m>sokraattise|"
                      r"sokraattinen|oletus|olettava|sekoitettu|sekalainen)\w*", re.I)
RENAME = re.compile(r"^\W*(?:please\s+)?(?:rename\s+(?:the\s+|this\s+)?project\s+(?:to\s+|as\s+)?|"
                    r"call\s+(?:the|this)\s+"
                    r"project\s+|nimeä\s+(?:tämä\s+)?projekti\s+(?:uudelleen\s+)?)[\"'“]?(?P<t>[^\"'”?]{2,80}?)[\"'”]?"
                    r"\s*[.!]?\s*$", re.I)
BECAUSE = re.compile(r"\s+(?:because|since|koska)\s+(?P<r>.{3,300})$", re.I)
GENERIC = ("it", "this", "this project", "the project", "se", "tämä")


def _named(factory: Any, who: str, project: Any) -> Any:
    """The project the words name: the open one for "it", else by id or title."""
    w = who.strip().lower()
    if w in GENERIC:
        return project
    for p in factory.projects():
        if not p.pid.startswith("_") and (p.pid == w or str(p.meta.get("title") or "").lower() == w):
            return p
    return None


def asked(question: str) -> tuple[dict[str, str], str] | None:
    """The settings the words name ({field: value}) and the words before "because"; None when not asked."""
    q, reason = str(question or "").strip(), ""
    cut = BECAUSE.search(q)
    if cut:
        q, reason = q[:cut.start()], cut.group("r").strip().rstrip(".")
    for pattern, field, table in ((MATURITY_FIN, "maturity", MATURITY_FI), (MODE_FIN, "mode", MODE_FI)):
        m = pattern.search(q)
        if m:
            return {field: table[m.group("m").lower()]}, reason
    m = RENAME.search(q)
    if m:
        return {"title": m.group("t").strip()}, reason
    m = MAKE.search(q)
    if m:
        return {"maturity": m.group("m").lower(), "who": m.group("who")}, reason
    return None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The change proposed with what it does now and later; None when the words ask for none."""
    got = asked(question)
    if got is None:
        return None
    given, reason = got
    who = given.pop("who", None)
    target = _named(factory, who, project) if who else project
    if target is None or target.pid.startswith("_"):
        named = f" {who!r}" if who else ""
        return out(f"I do not know which project{named} you mean: open it, or name it by its title.", "#/projects",
                   "project_settings")
    return _propose(factory, question, target, persona, given, reason)


def _posture_block(head: str, effect: dict[str, Any], persona: str, reason: str,
                   project: Any) -> dict[str, Any] | None:
    if effect.get("refused"):
        return out(f"{head} I cannot propose it: {effect['refused']}.", _route(project), "project_settings")
    if not effect.get("loosens"):
        return None
    looseners = effect.get("looseners") or ()
    if persona not in looseners:
        may = ", ".join(p.replace("_", " ") for p in looseners)
        return out(f"{head} A {persona.replace('_', ' ')} may not loosen the posture; {may} may. "
                   "Switch persona in the person chip, or ask one of them.", _route(project), "project_settings")
    if not reason:
        return out(f'{head} It loosens the posture: say it again with "because ...", your reason is recorded.',
                   _route(project), "project_settings")
    return None


def _propose(factory: Any, question: str, project: Any, persona: str, given: dict[str, str],
             reason: str) -> dict[str, Any]:
    from kernel.project_settings import preview
    from kernel.rewind import CHANGERS

    if persona not in CHANGERS:
        names = ", ".join(c.replace("_", " ") for c in CHANGERS)
        return out(f"A {persona.replace('_', ' ')} may not change what was set when {_title(project)} was made; "
                   f"{names} may. Switch persona in the person chip, or ask one of them.", _route(project),
                   "project_settings")
    try:
        seen = preview(project, **given)
    except ValueError as exc:
        return out(f"{_title(project)}: {exc}.", _route(project), "project_settings")
    if not seen["changes"]:
        said = ", ".join(f"{k} {v}" for k, v in given.items())
        return out(f"{_title(project)} already has {said}: nothing to change.", _route(project), "project_settings")
    said = "; ".join(f"{f} {c['from']} to {c['to']}" for f, c in seen["changes"].items())
    rows = [r["says"] for r in seen["impact"]]
    head = f"{_title(project)}: {said}." + (" " + " ".join(rows) if rows else " Nothing done so far changes.")
    blocked = _posture_block(head, seen.get("posture") or {}, persona, reason, project)
    if blocked is not None:
        return blocked
    why = reason or f"asked Rihma: {question.strip()[:200]}"
    answer = offer(head, [op(factory, "change_settings", {**given, "reason": why}, persona, project, "Set " + said)],
                   _route(project), "project_settings")
    answer["preview"] = {"changes": seen["changes"], "impact": rows, "rewind": seen.get("rewind")}
    return answer
