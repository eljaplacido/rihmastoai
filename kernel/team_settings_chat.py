"""Ask Rihma about a team's own settings (kernel/team_settings.py, D-0029, FR-TM8), by rule and from the records.

- "set team Platform to enforce in prod", "make the Ops team require review for security in testing", "use the strict
  preset for team Platform": the preview's lines and a proposal (``team_settings_set``) the person confirms, signed;
- "use glm-5.3 for the builder in team Platform", "team Platform's verifier back to the machine's": the same for a
  model per role, chosen among the models this machine's routing knows;
- "set team Platform's road for production to cloud-run": the same for a default road;
- "which model does team Platform use?", "what does team Platform set?", "where is enforcement set for my team?": each
  value with where it comes from (the team, all teams, the shipped default) and the team's projects that override it,
  with the next step;
- "undo the last team settings change": a proposal (``team_settings_undo``).

"Where is the vocabulary set for my team?" or "which settings are per team?" names none of a team's own parts: the scope
table answers it (kernel/teams_chat.py). A change "for all teams", "every team" or "platform-wide" is the home's, not
one team's: the enforcement levels and Models setup answer it.

A home of one person with one team has no team settings (FR-TM7): the answer says its settings are set for all its
projects and opens them. Who may change them is IT in a team, the person working alone at once; the assistant writes
nothing itself.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import team_settings as ts
from kernel import team_settings_view as view
from kernel import teams
from kernel.enforcement_chat import REASON, reason_of
from kernel.teams_chat import WHERE_Q, _step

TEAM = re.compile(r"\bteams?\b")
SETTING = re.compile(r"\b(?:enforce\w*|require\s+review|reviewed|advise|strict|split|preset|levels?|models?|builder|"
                     r"verifier|assistant|roads?|settings?)\b|\b(?:does|where)\b.*\bset\b")
CHANGE = re.compile(r"^\s*(?:please\s+)?(?:set|make|turn|use|put|switch|change|give)\b|\bshould\s+(?:use|enforce)\b")
UNDO = re.compile(r"\bundo\b.*\bteam\b.*\bsettings?\b|\bundo\b.*\bteam settings\b")
ASK = re.compile(r"\b(?:which|what|where|show|list|how)\b")
LEVEL_WORDS = (("require review", "require_review"), ("require_review", "require_review"),
               ("reviewed", "require_review"), ("review", "require_review"), ("enforced?", "enforce"),
               ("advised?", "advise"), ("off", "off"))
ENV_WORDS = {"prod": "prod", "production": "prod", "test": "test", "testing": "test", "staging": "test",
             "dev": "dev", "development": "dev"}
ROAD_ENV_WORDS = {"preview": "preview", "demo": "demo", "staging": "staging", "test": "staging", "testing": "staging",
                  "production": "production", "prod": "production"}
FAMILIES = ("quality", "security", "legal", "governance")
NAV = {"route": "#/settings", "control": "team_settings"}
OWN = ("my team", "our team", "this team", "the team")
# A team's own parts (team_settings.PARTS): a "where is it set" question that names none of them is the scope table's.
PART = re.compile(r"\b(?:enforce\w*|require\s+review|reviewed|advise|strict|split|preset|levels?|models?|builder|"
                  r"verifier|assistant|roads?)\b")
EVERY = re.compile(r"\b(?:all|every|each)\s+(?:the\s+)?(?:teams?|projects?)\b|\bplatform[-\s]wide\b|"
                   r"\b(?:home|machine)[-\s]wide\b")


def _low(question: str) -> str:
    return " ".join(str(question or "").lower().split())


def _words(low: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_.@-]+", low))


def _out(answer: str, steps: list[dict[str, Any]], nav: dict[str, Any] | None,
         propose: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"answer": answer, "steps": steps, "navigate": nav, "propose": propose or [], "dropped": [],
            "sources": [], "by": "rule", "matches": ["team_settings"]}


def asks(question: str) -> str | None:
    """``set``, ``undo``, ``show`` or None: only a question that names a team and one of its settings. Only the
    person's own last words are read: earlier turns quoted above them ("assistant: ...") never make a match."""
    last = str(question or "").strip().rsplit("\n", 1)[-1]
    low = REASON.sub("", _low(last)).strip()
    if not TEAM.search(low) or "team mode" in low or not SETTING.search(low) or EVERY.search(low):
        return None
    if not PART.search(low) and WHERE_Q.search(low):        # "where is the vocabulary set for my team?"
        return None
    if UNDO.search(low):
        return "undo"
    if CHANGE.search(low):
        return "set"
    return "show" if ASK.search(low) else None


def _team(factory: Any, project: Any, low: str) -> dict[str, Any] | None:
    """The team the words name (the longest name or id found in them), else the project's for "my team" or none."""
    own = project is not None and any(w in low for w in OWN)        # "our team" is the project's, not "Our team"
    found = sorted((t for t in teams.all_teams(factory)
                    if not (own and str(t["name"]).lower() in OWN)
                    and (re.search(rf"(?<![\w-]){re.escape(str(t['name']).lower())}(?![\w-])", low)
                         or re.search(rf"(?<![\w-]){re.escape(str(t['id']))}(?![\w-])", low))),
                   key=lambda t: -len(str(t["name"])))
    if found:
        return found[0]
    return teams.read(factory, teams.team_of(factory, project)) if project is not None else None


def _may(factory: Any, persona: str, holding: tuple[str, ...] | None) -> bool:
    allowed = ts.setters(factory)
    return persona in allowed or any(p in allowed for p in holding or ())


def _levels(low: str) -> dict[str, Any] | None:
    words = _words(low)
    preset = next((p for p in ("strict", "split") if p in words), None)
    if preset:
        return {"preset": preset}
    level = next((lv for w, lv in LEVEL_WORDS if re.search(rf"\b{w}\b", low)), None)
    if level is None:
        return None
    envs = sorted({e for w, e in ENV_WORDS.items() if w in words}) or ["dev", "test", "prod"]
    fams = [f for f in FAMILIES if f in words] or list(FAMILIES)
    return {"levels": {e: {f: level for f in fams} for e in envs}}


def _models(low: str) -> dict[str, Any] | None:
    from kernel import lanes

    role = next((r for r in ts.TEAM_ROLES if r in _words(low)), None)
    if role is None:
        return None
    if re.search(r"\b(?:back|inherit|machine'?s|all teams)\b", low):
        return {role: ts.INHERIT}
    choices = ts.model_choices(lanes.load_routing())
    hit = sorted((c for c in choices if c["model"].lower() in low), key=lambda c: -len(c["model"]))
    exact = next((c for c in hit if c["id"].lower() in low), hit[0] if hit else None)
    return {role: exact["id"]} if exact else {role: "?"}


def _roads(factory: Any, low: str) -> dict[str, Any] | None:
    if not re.search(r"\broads?\b", low):
        return None
    env = next((e for w, e in ROAD_ENV_WORDS.items() if w in _words(low)), None)
    names = sorted((r["id"] for r in view.road_choices(factory) if r["id"].lower() in low), key=len, reverse=True)
    if env is None:
        return {"?": "say the environment: preview, demo, staging or production"}
    if re.search(r"\b(?:back|inherit|none)\b", low):
        return {env: ts.INHERIT}
    return {env: names[0]} if names else {env: "?"}


def _solo(factory: Any) -> dict[str, Any]:
    steps = [_step("Open the enforcement levels for all your projects (Take me there opens them).", "#/settings",
                   "enforcement_platform"),
             _step("Models for every role are in Models setup.", "#/settings", "models_open"),
             _step("Paved roads are in Settings > Paved roads.", "#/settings", "paved_roads")]
    return _out(ts.SOLO_SAYS[0].upper() + ts.SOLO_SAYS[1:] + ".", steps,
                {"route": "#/settings", "control": "enforcement_platform"})


def _missing(factory: Any, team: dict[str, Any], models: Any, roads: Any) -> str | None:
    """What the words leave out of a model or a road change, said with the choices, else None."""
    if models and "?" in models.values():
        known = ", ".join(c["id"] for c in view.describe(factory, team["id"])["model_choices"]) or "none yet"
        return f"Name a model this machine knows: {known}. A new one is added in Models setup first."
    if roads and ("?" in roads or "?" in roads.values()):
        known = ", ".join(r["id"] for r in view.road_choices(factory)) or "none configured yet"
        return f"Say the environment (preview, demo, staging or production) and a configured road: {known}."
    return None


def _change(factory: Any, team: dict[str, Any], low: str) -> dict[str, Any] | str:
    """The change the words ask for, or what is missing, in words."""
    enf = _levels(low)
    models = None if enf else _models(low)
    roads = None if enf or models else _roads(factory, low)
    missing = _missing(factory, team, models, roads)
    if missing:
        return missing
    found = next(((k, v) for k, v in (("enforcement", enf), ("models", models), ("roads", roads)) if v), None)
    if found:
        return {found[0]: found[1]}
    return ("Say what to set: a level (\"set team Platform to enforce in prod\"), a model (\"use glm-5.3 for the "
            "builder in team Platform\") or a road (\"set team Platform's road for production to cloud-run\").")


def set_answer(factory: Any, team: dict[str, Any], question: str, persona: str, may: bool) -> dict[str, Any]:
    low = REASON.sub("", _low(question)).strip()
    change = _change(factory, team, low)
    if isinstance(change, str):
        return _out(change, [_step("Open Settings > Teams to choose it there.", NAV["route"], NAV["control"])], NAV)
    try:
        seen = ts.preview(factory, team["id"], persona=ts.setters(factory)[0], **change)
    except ValueError as exc:
        return _out(f"That cannot be set for {team['name']}: {exc}.", [], NAV)
    lines = " ".join(seen["lines"])
    if not seen["changes"]:
        return _out(f"{team['name']} already has that: nothing changes.", [], NAV)
    reach = f" It reaches {len(seen['projects'])} project(s) of the team that do not set it themselves."
    if not may:
        return _out(f"{lines}{reach} IT changes a team's settings, on the Teams page I open.",
                    [_step("Ask IT, or switch persona if you hold it.")], NAV)
    reason = reason_of(question) or f"asked in Ask Rihma: {' '.join(question.split())[:240]}"
    prop = {"action": "team_settings_set", "why": lines, "persona": persona, "project": None,
            "args": {"team": team["id"], "team_name": team["name"], **change, "reason": reason}}
    return _out(f"{lines}{reach} You confirm it, signed with your name; Undo puts it back.",
                [_step("Confirm the proposal below, or open Settings > Teams to change it there first.")], NAV, [prop])


def _source_lines(d: dict[str, Any]) -> list[str]:
    strict: dict[str, list[str]] = {}
    for c in d["cells"]:
        strict.setdefault(c["env"], []).append(f"{c['family']} {c['level'].replace('_', ' ')} ({c['from']})")
    out = [f"In {env}: " + ", ".join(rows) for env, rows in strict.items() if any("from the team" in r for r in rows)]
    out += [f"The {m['role']} uses {m['model']} at {m['endpoint']} ({m['from']})" for m in d["models"]]
    out += [f"The default road in {r['env']} is {r['road']} (from the team)" for r in d["roads"] if r["road"]]
    return out


def show_answer(factory: Any, team: dict[str, Any], question: str) -> dict[str, Any]:
    d = view.describe(factory, team["id"])
    low = _low(question)
    rows = _source_lines(d)
    if re.search(r"\bmodels?\b", low):
        rows = [r for r in rows if r.startswith("The ") and " uses " in r]
    said = "; ".join(rows) if rows else "nothing of its own"
    others = "; ".join(f"{o['title']} sets {', '.join(o['cells']) or 'its own road'} itself"
                       for o in d["overriding"])
    nothing = not (ts.is_set(ts.read(factory, team["id"])))
    nxt = ("Nothing is set by the team: every value is the one all teams share or the shipped default. To set one, ask "
           f"\"set team {team['name']} to enforce in prod\"." if nothing else
           "To change one, ask in words (\"use the strict preset for the team\") or open Settings > Teams.")
    text = f"{team['name']}: {said}." + (f" Overridden by its own projects: {others}." if others else "") + " " + nxt
    return _out(text, [_step("Open the team's settings (Take me there opens them).", NAV["route"], NAV["control"])],
                NAV)


def undo_answer(factory: Any, team: dict[str, Any], persona: str, may: bool) -> dict[str, Any]:
    stack = ts._stack(factory, team["id"])
    if not stack:
        return _out(f"There is no change of {team['name']}'s settings to undo.", [], NAV)
    by = stack[-1].get("by") or "a person"
    if not may:
        return _out(f"The last change of {team['name']}'s settings was by {by}; IT undoes it, on the Teams page.", [],
                    NAV)
    prop = {"action": "team_settings_undo", "why": f"{team['name']}'s settings read as before the last change.",
            "persona": persona, "project": None, "args": {"team": team["id"], "team_name": team["name"]}}
    return _out(f"The last change of {team['name']}'s settings was by {by}. I can undo it; you confirm it, signed. It "
                "stays in the record.", [], NAV, [prop])


def answer(factory: Any, question: str, project: Any, persona: str,
           holding: tuple[str, ...] | None = None) -> dict[str, Any] | None:
    """The answer, or None when the question is not about a team's own settings."""
    from kernel.structure_chat import _project

    kind = asks(question)
    if kind is None:
        return None
    if teams.is_solo(factory):
        return _solo(factory)
    project = _project(project)
    team = _team(factory, project, _low(question))
    if team is None:
        names = ", ".join(t["name"] for t in teams.all_teams(factory))
        return _out(f"Which team? The teams are {names}: say \"team <name>\", or open one of its projects.", [], NAV)
    may = _may(factory, persona, holding)
    if kind == "set":
        return set_answer(factory, team, question, persona, may)
    if kind == "undo":
        return undo_answer(factory, team, persona, may)
    return show_answer(factory, team, question)
