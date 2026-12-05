"""The signal record, version 2 (FR-SIG1-AC-10): a signal carries its project, its kind and its voice from the start.

A signal held on the Square (kernel/signals.py ``receive``) used to be ``{id, text, channel, source, person, persona,
ref, state, at, routed_to}`` with no project until someone marked one. Callers that know the project (a doorbell bound
to it, a website chat made for it, a check failing on it, an automation firing on it) now say so, and a held signal
with a project counts on that project's Square like what its connected sources collect:

- ``KINDS``: what the signal is (feedback, bug, need, question, praise, incident, error, anomaly, review);
- ``VOICES``: who said it (a person, a tester, a customer, the business, or a machine);
- ``CHANNEL_FAMILY``: the Square's family each channel belongs to (kernel/signal_detect.py ``FAMILIES``);
- ``MASKED_CHANNELS``: where end users type freely; their text is masked when it arrives (e-mail addresses, phone
  numbers and secrets), and the signal says ``masked``;
- ``shape``: an old record read with the new fields' defaults, so a ``signals.json`` written before reads the same;
- ``held_records``: a project's held signals as Square records (``held:S-001``), each with its status from its state
  and the change it became.

Pure: reading only, except ``check`` which reads the project it validates.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

KINDS = ("feedback", "bug", "need", "question", "praise", "incident", "error", "anomaly", "review")
VOICES = ("person", "tester", "customer", "business", "machine")
CHANNEL_FAMILY = {"embed": "people", "form": "people", "email": "people", "chat": "people", "manual": "people",
                  "meeting": "people", "telegram": "chat", "github": "issues", "webhook": "issues", "feed": "issues",
                  "monitoring": "errors", "crash": "errors", "playtest": "testers"}
MASKED_CHANNELS = frozenset({"embed", "form", "email", "telegram", "webhook", "chat"})
EXT_KEYS = ("system", "url", "ref", "path", "line")
MAX_EXT = 300
LABEL = "needs logged on the Square or sent to Rihmasto"
_EMAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(\.[\w-]{1,63})+")
_PHONE = re.compile(r"(?<![\w/.:-])\+?\(?\d[\d ()-]{6,18}\d(?![\w/.:-])")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MACHINE_CHANNELS = ("monitoring", "crash", "feed")
_VOICE_OF = {"business_owner": "business", "product_owner": "business", "end_user": "customer",
             "stakeholder": "business"}


def mask_personal(text: str, limit: int = 8000) -> str:
    """End-user text as it is kept: e-mail addresses and phone numbers taken out, then every secret masked."""
    from kernel.incidents import mask_text

    said = _PHONE.sub(_phone, _EMAIL.sub("<email>", str(text or "")))
    return mask_text(said, limit)


def _phone(m: re.Match[str]) -> str:
    """A phone number: 8 digits or more that is not a date."""
    found = m.group(0)
    return found if sum(c.isdigit() for c in found) < 8 or _DATE.search(found) else "<phone>"


def default_voice(channel: str, persona: str | None) -> str:
    """Who said it when the caller does not say: the persona's voice, else a machine for a feed or an alert, else a
    person."""
    if persona in _VOICE_OF:
        return _VOICE_OF[persona]
    return "machine" if channel in _MACHINE_CHANNELS else "person"


def clean_ext(ext: Any) -> dict[str, Any]:
    """Where the signal is in its own system, capped: system, url, ref, path and line only."""
    if not isinstance(ext, dict):
        return {}
    out: dict[str, Any] = {}
    for k in EXT_KEYS:
        v = ext.get(k)
        if k == "line" and isinstance(v, int) and v >= 0:
            out[k] = v
        elif isinstance(v, (str, int)) and str(v).strip() and k != "line":
            out[k] = str(v).strip()[:MAX_EXT]
    return out


def check(factory: Any, project: str | None, kind: str | None, voice: str | None) -> str | None:
    """The project's id when it is one the signal may be about; ValueError with why for an unknown kind or voice, a
    project that is not here, or one archived (it is read-only)."""
    if kind is not None and kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    if voice is not None and voice not in VOICES:
        raise ValueError(f"voice must be one of {', '.join(VOICES)}")
    if not project:
        return None
    try:
        p = factory.project(str(project))
        archived = bool(p.meta.get("archived"))
    except KeyError:
        raise ValueError(f"there is no project {project!r}: name one of the projects, or none") from None
    if archived or p.pid.startswith("_"):
        raise ValueError(f"{p.pid} is archived: it is read-only, so no signal is filed on it (restore it first, "
                         "or file the signal on no project)")
    return p.pid


def shape(s: dict[str, Any]) -> dict[str, Any]:
    """An old or new record in the v2 shape: project None, kind ``need``, voice from its persona or channel, no ext,
    not masked."""
    return {"project": None, "kind": "need", "ext": {}, "masked": False, **s,
            "voice": s.get("voice") or default_voice(str(s.get("channel") or ""), s.get("persona"))}


def project_of(s: dict[str, Any]) -> str | None:
    """The project a held signal is about: its own, else the one it was routed to."""
    return s.get("project") or (s.get("routed_to") or {}).get("project")


def counts(items: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Each project's held signals: how many are new, how many in all."""
    about = [(pid, s) for s in items if (pid := project_of(s))]
    total = Counter(pid for pid, _ in about)
    new = Counter(pid for pid, s in about if s.get("state") == "new")
    return {pid: {"new": new.get(pid, 0), "total": n} for pid, n in total.items()}


def _status(factory: Any, s: dict[str, Any]) -> str:
    """A held signal's status by its state, and by the change it became: open until that change is decided."""
    state = s.get("state")
    if state in ("new", "concept"):
        return "open"
    if state in ("rejected", "parked"):
        return "closed"
    if state == "validated":
        return "fixed"
    to = s.get("routed_to") or {}
    if not (to.get("project") and to.get("card")):
        return "open"
    from kernel.canon import Canon

    try:
        card = Canon(factory.project(to["project"])).get_card(to["card"])
    except KeyError:
        return "open"
    return "open" if card.get("state") == "open" else ("fixed" if card.get("state") in ("decided", "done")
                                                       else "closed")


def held_records(factory: Any, project: Any) -> list[dict[str, Any]]:
    """The project's held signals (its own, or routed to it) as the Square's records; one marked noise is left out."""
    from kernel import signals

    out = []
    for s in signals.signals(factory):
        if project_of(s) != project.pid or s.get("noise"):
            continue
        to = s.get("routed_to") or {}
        out.append({"id": s["id"], "ref": f"held:{s['id']}", "source": "held",
                    "family": CHANNEL_FAMILY.get(str(s.get("channel")), "people"), "stopped": False, "label": LABEL,
                    "text": str(s.get("text") or "")[:400], "kind": s.get("kind"), "area": None,
                    "who": s.get("person") or s.get("source"), "voice": "machine" if s.get("voice") == "machine"
                    else "person", "at": s.get("at"), "status": _status(factory, s), "fixed_commit": None,
                    "url": (s.get("ext") or {}).get("url"), "path": "_factory/signals.json", "line": None,
                    "recurs_of": None, "card": to.get("card") if to.get("project") == project.pid else None,
                    "held": {"state": s.get("state"), "channel": s.get("channel"), "masked": bool(s.get("masked"))}})
    return out


__all__ = ["CHANNEL_FAMILY", "KINDS", "LABEL", "MASKED_CHANNELS", "VOICES", "check", "clean_ext", "counts",
           "default_voice", "held_records", "mask_personal", "project_of", "shape"]
