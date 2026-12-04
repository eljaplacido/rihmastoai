"""Ask Rihma about the IDE agents' sessions (FR-OBS1, FR-OBS2), by rule and without a model.

A question that names the agent sessions, the IDE agents, rework hotspots, unrecovered failures or agent
observability is answered from the records and the project's source, with Take me there to the Agent sessions view:

- with the module off for the project: what it would add, and a proposal to turn it on for this project
  (``agentobs_enable``), which the person confirms in the cockpit, signed with their name;
- with no external service set: the figures read from Rihmasto's own intake (attributed by folder, no mapping),
  and for each step section not measured the next step (a relay token and OpenTelemetry, or rihma_dev_report);
- with an external service set and not yet mapped: its project that matches the repository, and a proposal to map
  it (``agentobs_map``); mapped: the figures in one paragraph, each "not measured" when the source has nothing;
- IT asking to set the marker file names, the annotation key or the setup note: a proposal (``agentobs_settings``)
  with the asked values, platform-wide, never applied by the assistant; any other persona is told IT sets them;
- for a persona the view is not for: who it is for.

The assistant itself writes nothing; a proposal runs only when a person confirms it (cockpit/static/agentobs.js).
"""

from __future__ import annotations

import re
from typing import Any

from kernel.agentobs import MAPPERS, SEES, VIEW, module_on
from kernel.agentobs.client import HubError, HubUnreachable, from_settings
from kernel.agentobs.mapping import candidates, current, suggest
from kernel.agentobs.view import build

PHRASES = ("agent session", "ide agent", "coding agent", "agent observability", "agentobs", "rework hotspot",
           "agent failure", "unrecovered agent", "contract read before edit", "claude code session",
           "cursor session", "opencode session", "observability hub", "agent trajector",
           "agenttien istun", "marker file", "annotation key", "observability note")
_WORD = re.compile(r"\s+")
SETTINGS_Q = re.compile(r"marker files?|annotation key|observability (?:note|settings)", re.I)
_FILE = re.compile(r"(?<![\w/.-])((?:\.?[\w-]+/)*\.?[\w-]*\.[A-Za-z0-9][\w.-]*)")
_KEY = re.compile(r"\b([a-z0-9][a-z0-9.-]*\.[a-z]{2,}/[a-z0-9-]+)\b")
_NOTE = re.compile(r"note[^\"']*[\"']([^\"']{1,300})[\"']", re.I)


def asks(question: str) -> bool:
    """Whether the question is about the IDE agents' sessions."""
    low = _WORD.sub(" ", question.lower())
    return any(p in low for p in PHRASES)


def _out(answer: str, route: str | None, *, control: str | None = None, propose: list | None = None) -> dict:
    return {"answer": answer, "navigate": {"route": route, "control": control} if route else None,
            "propose": propose or [], "dropped": [], "sources": [], "by": "map", "matches": [VIEW]}


def _proposal(action: str, project: Any, persona: str, why: str, **args: Any) -> dict[str, Any]:
    return {"action": action, "args": {"project": project.pid, **args}, "why": why, "persona": persona,
            "project": project.pid}


def _off(factory: Any, project: Any, persona: str, question: str) -> dict:
    """Agent observability is off here: the swarm's own reading when it has one, else the module proposed."""
    local = _from_swarm(factory, project, persona, question)
    if local is not None:
        return local
    why = ("it shows what the IDE agents did in this project's repository: sessions by harness, rework hotspots, "
           "failures and whether they were recovered, contract read before edit, and the source's chain check")
    may = persona in ("business_owner", "product_owner", "it", "developer", "compliance")
    return _out(f"Agent sessions is part of Agent observability, which is off for {project.meta.get('title')} "
                f"(it is off until a person turns it on). Turned on, {why}. "
                + ("I can propose turning it on for this project; you confirm it, signed with your name."
                   if may else "A developer or IT turns it on in Settings, Modules."),
                "#/settings", control="modules",
                propose=[_proposal("agentobs_enable", project, persona, why)] if may else [])


def answer(factory: Any, question: str, project: Any, persona: str,
           holding: tuple[str, ...] | None = None) -> dict | None:
    """The answer, or None when the question is not about the IDE agents' sessions. ``holding``: the personas
    of a person viewing "everything" (FR-PPL1); one the view is for answers when the persona named is not."""
    if not asks(question):
        return None
    if persona not in SEES and holding:
        persona = next((p for p in SEES if p in holding), persona)
    if SETTINGS_Q.search(question):
        return settings_answer(factory, question, persona, holding)
    if project is None:
        return _out("Agent sessions is a view of each project, for developers and IT: what the IDE agents (Claude "
                    "Code, Cursor, OpenCode) did in its repository, read from your agent observability hub. Open a "
                    "project to see it, or to turn Agent observability on for it (it is off by default).",
                    "#/projects")
    route = f"#/p/{project.pid}/{VIEW}"
    if not module_on(project):
        return _off(factory, project, persona, question)
    if persona not in SEES:
        return _out("The Agent sessions view is for developers and IT: switch persona in the person menu to see it.",
                    None)
    from kernel.agentobs import settings

    if current(project) or not settings(factory)["url"]:      # the intake needs no mapping (FR-OBS2)
        return _mapped(factory, project, persona, route)
    return _unmapped(factory, project, persona, route)


def _asked_values(question: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    files = [f for f in _FILE.findall(question) if "/" in f or f.startswith(".") or f.count(".") >= 1]
    key = _KEY.search(question) if re.search(r"annotation", question, re.I) else None
    if key:
        files = [f for f in files if f != key.group(1) and not key.group(1).startswith(f)]
        out["annotation"] = key.group(1)
    if re.search(r"marker", question, re.I) and files:
        out["markers"] = files[:20]
    note = _NOTE.search(question)
    if note:
        out["note"] = note.group(1).strip()
    return out


def settings_answer(factory: Any, question: str, persona: str, holding: tuple[str, ...] | None = None) -> dict:
    """IT's platform-wide settings asked about: what they are, and a proposal with the asked values (IT only)."""
    from kernel.agentobs import SETTERS, settings

    s = settings(factory)
    marks = ", ".join(s["markers"]) or "none of IT's own"
    now = (f"Now: marker files {marks}; annotation key {s['annotation']}; "
           f"note {'set' if s['note'] else 'none'} (platform-wide, every project).")
    who = persona if persona in SETTERS else next((p for p in SETTERS if p in (holding or ())), None)
    asked = _asked_values(question)
    if who is None:
        return _out(f"{now} IT sets the marker file names, the annotation key and the setup note in Settings, Agent "
                    "observability; ask IT (Ask Rihma: \"ask IT to set the marker files\").", "#/settings",
                    control="agent_observability_settings")
    if not asked:
        return _out(f"{now} Name the files, the key (domain/name) or the note in quotes, and I propose it; you "
                    "confirm it, signed.", "#/settings", control="agent_observability_settings")
    said = "; ".join(f"{k} {', '.join(v) if isinstance(v, list) else v}" for k, v in asked.items())
    return _out(f"{now} I can propose setting {said}, platform-wide; you confirm it, signed and recorded.",
                "#/settings", control="agent_observability_settings",
                propose=[{"action": "agentobs_settings", "args": asked, "why": "IT's own markers, key and note for "
                          "agent observability", "persona": who, "project": None}])


# A question about the sessions themselves, not what only the hub adds (rework, recovered failures, its chain)
LOCAL = re.compile(r"\b(?:sessions?|doing|working)\b", re.I)
HUB_ONLY = re.compile(r"observability|agentobs|\bhub\b|rework|contract read|unrecovered|failure|trajector", re.I)


def _from_swarm(factory: Any, project: Any, persona: str, question: str) -> dict | None:
    """With the hub off, the sessions this computer sees are still read (kernel/agent_sessions.py): the Swarm
    answers first, the hub is named as an extra (SW-swarm-3). None when the Swarm sees none or the question is the
    hub's own."""
    from kernel import agent_sessions, swarm_chat

    if not LOCAL.search(question) or HUB_ONLY.search(question):
        return None
    if not agent_sessions.project_view(project).get("sessions"):
        return None
    out = swarm_chat.status(factory, project, persona, question)
    return out | {"answer": out["answer"] + "\nRead from this computer's session files. Agent observability (off "
                                            "here) would add the hub's rework and failure figures."}


def _unmapped(factory: Any, project: Any, persona: str, route: str) -> dict:
    hub = from_settings(factory, timeout=2.0)
    if hub is None:
        return _mapped(factory, project, persona, route)
    try:
        found = suggest(candidates(project), hub.projects())
    except (HubUnreachable, HubError) as exc:
        return _out(f"The hub did not answer ({exc}); once it runs, map this project on its Agent sessions view.",
                    route, control="agent_sessions_map")
    if found is None or persona not in MAPPERS:
        return _out("This project is not mapped to a project of the hub yet: choose one on its Agent sessions view.",
                    route, control="agent_sessions_map")
    return _out(f"The hub knows this repository as {found['id']} (by {found['from']}). I can propose mapping the "
                "project to it; you confirm it, signed with your name.", route, control="agent_sessions_map",
                propose=[_proposal("agentobs_map", project, persona, f"matched by {found['from']}",
                                   hub_project=found["id"])])


def _figure(sec: dict[str, Any], text: str) -> str:
    return text if sec.get("measured") else "not measured"


def _step_note(sec: dict[str, Any]) -> str:
    """Missing step sections, or machines whose readings are summaries beside measured step sections."""
    keys = ("failures", "governance", "trajectory")
    missing = [k for k in keys if not (sec.get(k) or {}).get("measured")]
    if missing:
        first = sec.get(missing[0]) or {}
        return f" Not measured: {', '.join(missing)} ({first.get('why')}). Next: {first.get('how')}."
    summary = next(((sec.get(k) or {}).get("summary_not_measured") for k in keys
                    if (sec.get(k) or {}).get("summary_not_measured")), None)
    return f" Step sections: {summary}." if summary else ""


def _mapped(factory: Any, project: Any, persona: str, route: str) -> dict:
    v = build(factory, project, persona=persona)
    sec = v.get("sections") or {}
    ses = sec.get("sessions") or {}
    source = (" Read from Rihmasto's intake, attributed by folder." if v.get("source") == "intake" else "")
    if not ses.get("measured"):
        return _out(f"Agent sessions for {project.meta.get('title')}: not measured: {ses.get('why')}. "
                    f"How: {ses.get('how')}.{source}", route, control="devlive_token_new"
                    if v.get("source") == "intake" else None)
    return _out(f"Agent sessions for {project.meta.get('title')}: " + "; ".join(_parts(sec, ses)) + "."
                + source + _step_note(sec), route)


def _parts(sec: dict[str, Any], ses: dict[str, Any]) -> list[str]:
    """Each measured figure of the view in words; a section not measured says so through _figure."""
    rw, fl, gov, ch = (sec.get(k) or {} for k in ("rework", "failures", "governance", "chain"))
    harnesses = ", ".join(f"{h} {n}" for h, n in sorted((ses.get("totals") or {}).items()))
    top = (rw.get("files") or [{}])[0]
    rate = gov.get("contract_engagement_rate")
    return [f"{ses['count']} sessions ({harnesses})",
             "rework hotspots: " + _figure(rw, f"{rw.get('files_above_threshold')} files at or above "
                                                f"{rw.get('threshold')} edits, the most {top.get('file')} "
                                                f"({top.get('edits')})"),
             "unrecovered failures: " + _figure(fl, f"{len(fl.get('unrecovered_sessions') or [])} sessions"),
             "contract read before edit: " + _figure(gov, f"{round((rate or 0) * 100)}% of the sessions that "
                                                          "touched code"),
             "the chain: " + _figure(ch, ("intact" if ch.get("valid") else "BROKEN")
                                     + f" ({ch.get('attests') or 'what it attests is not said'})")]
