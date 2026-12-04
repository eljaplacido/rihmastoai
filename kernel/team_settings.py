"""A team's own settings (D-0029, FR-TM8): what a team may set for all of its projects, between each project's own
setting and the one every team shares.

The owner (2026-11-27) tied every project to one team (D-0027); D-0028 then kept every setting but the words home-wide.
D-0029 lets a team own three settings, each resolved **project > team > all teams (home) > shipped default**:

- **enforcement**: the level per environment and check family, and who reviews each family (kernel/enforcement.py
  ``cell`` reads the team between the project's own and the home's);
- **models**: the model per role for the roles a project's own work asks (the builder and the verifier of its cells,
  and Ask Rihma's assistant), chosen from the models this machine's routing already knows: never an address or a key
  (``routing_for`` overlays them; kernel/compile.py and kernel/assistant_lane.py use it, every other caller stays
  machine-wide);
- **roads**: the default paved road per environment (kernel/roads.py ``name_for`` uses it when the project names none).

Standing approval rules stay home-wide. The settings are kept in ``home/_teams/<tid>.settings.json``
(``rihmasto.team_settings/1``). In a team only IT changes them; a person working alone in solo mode holds every role,
so the change applies at once, after its preview. A home of one person with one team has no team settings (FR-TM7): its
settings are set for all its projects. Every change is signed, in the factory's ledger with the value before, and undone
exactly; a team re-made with an old id never inherits an old team's settings.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from kernel import team_surface, teams
from kernel.learn import FACTORY_PID, factory_project
from kernel.store import Factory, read_json, write_json

SCHEMA = "rihmasto.team_settings/1"
SET_KIND, UNDONE_KIND = "team_settings_set", "team_settings_undone"
PARTS = ("enforcement", "models", "roads")
TEAM_ROLES = ("builder", "verifier", "assistant")      # the roles a project's own work asks (D-0029 item 2)
TEAM_SETTERS = ("it",)                                  # in a team, IT
SOLO_SETTERS = ("it", "developer", "business_owner")   # working alone the one person holds every role
INHERIT = "inherit"
SOLO_SAYS = ("you work alone with one team, so your settings are set for all your projects (Settings > Enforcement, "
             "Models setup, Paved roads): a team's own settings come with a second team or a second person")
Doc = dict[str, Any]


class NotForSolo(ValueError):
    """A home of one person with one team: there is no team layer to set (FR-TM7)."""


# -- reading -------------------------------------------------------------------------------------------------

def path_of(factory: Factory, tid: str) -> Path:
    return teams._file(factory, tid).with_name(f"{tid}.settings.json")      # the id is checked there


def _blank(tid: str) -> Doc:
    return {"schema": SCHEMA, "team": tid, "enforcement": {"levels": {}, "reviewers": {}}, "models": {}, "roads": {}}


def _team_born(factory: Factory, tid: str) -> Any:
    return teams.read(factory, tid).get("created")


def _stored(factory: Factory, tid: str) -> Doc | None:
    """The stored settings when they are this team's (a team made again with an old id starts without any)."""
    doc = read_json(path_of(factory, tid), None)
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or doc.get("team") != tid:
        return None
    return doc if doc.get("team_created") == _team_born(factory, tid) else None


def read(factory: Factory, tid: str) -> Doc:
    """The team's settings, every part present (an empty part: nothing set by the team)."""
    teams.read(factory, tid)                         # NoSuchTeam for a team nobody made
    doc = _stored(factory, tid) or _blank(tid)
    out = _blank(tid) | {k: v for k, v in doc.items() if k not in PARTS}
    for part in PARTS:
        value = doc.get(part)
        out[part] = copy.deepcopy(value) if isinstance(value, dict) else out[part]
    out["enforcement"].setdefault("levels", {})
    out["enforcement"].setdefault("reviewers", {})
    return out


def is_set(doc: Doc) -> bool:
    enf = doc.get("enforcement") or {}
    return bool(any((enf.get("levels") or {}).values()) or enf.get("reviewers") or doc.get("models")
                or doc.get("roads"))


def _any_stored(factory: Factory) -> bool:
    folder = teams.folder(factory)
    return folder.is_dir() and any(folder.glob("*.settings.json"))


def applies(factory: Factory) -> bool:
    """Whether team settings can be in force: something is stored, and the home is not one person with one team."""
    return _any_stored(factory) and not teams.is_solo(factory)


def for_team(factory: Factory, tid: str | None) -> Doc:
    """The team's settings when they are in force, else {}."""
    if not tid or not applies(factory):
        return {}
    try:
        doc = read(factory, tid)
    except (teams.NoSuchTeam, OSError, ValueError):
        return {}
    return doc if is_set(doc) else {}


def team_id(factory: Factory, project: Any) -> str | None:
    if project is None or getattr(project, "pid", None) in (None, FACTORY_PID):
        return None
    try:
        return teams.team_of(factory, project)
    except (OSError, ValueError):
        return None


def for_project(factory: Factory, project: Any) -> Doc:
    """The settings of the project's team, or {} (no project, Rihmasto's own records, or nothing set)."""
    tid = team_id(factory, project)
    return for_team(factory, tid) if tid else {}


def enforcement_doc(factory: Factory, project: Any = None, team: str | None = None) -> Doc:
    """The team's enforcement, shaped as kernel/enforcement.py's documents ({} when the team set none)."""
    doc = for_team(factory, team) if team else for_project(factory, project)
    return doc.get("enforcement") or {}


def road_for(project: Any, env: str) -> str | None:
    """The default road the project's team names for ``env``, or None."""
    factory = getattr(project, "factory", None)
    if factory is None:
        return None
    road = (for_project(factory, project).get("roads") or {}).get(env)
    return str(road) if road else None


def overlay(routing: Doc, models: Doc) -> Doc:
    """The machine's routing with the team's role choices over it: each role named is replaced whole (as a machine's
    own overlay replaces a role, its fallback included); its model and endpoint come from the routing's own tables."""
    roles = dict(routing.get("roles") or {})
    for role, pick in (models or {}).items():
        if isinstance(pick, dict) and pick.get("model"):
            roles[role] = {"model": str(pick["model"]), "endpoint": str(pick.get("endpoint") or "")}
    return {**routing, "roles": roles}


def routing_for(project: Any, routing: Doc | None = None) -> Doc:
    """The routing a project's own work is compiled from: this machine's, with its team's models over it. A team choice
    the routing's checks refuse now (a model removed since) is left out, so the machine's routing applies."""
    from kernel import lanes

    base = routing if routing is not None else lanes.load_routing()
    factory = getattr(project, "factory", None)
    models = (for_project(factory, project).get("models") or {}) if factory is not None else {}
    if not models:
        return base
    merged = overlay(base, models)
    try:
        check_models(base, models)
        lanes.check_routing(merged)
    except ValueError:
        return base
    return merged


# -- what a change would be ----------------------------------------------------------------------------------

def setters(factory: Factory) -> tuple[str, ...]:
    from kernel import team as kteam

    return TEAM_SETTERS if kteam.mode(factory) == kteam.TEAM else SOLO_SETTERS


def model_choices(routing: Doc) -> list[Doc]:
    """Every model the routing already uses with an endpoint it names: a team picks among these, nothing new."""
    seen: dict[str, Doc] = {}
    for spec in (routing.get("roles") or {}).values():
        for one in (spec, (spec or {}).get("fallback")):
            if not isinstance(one, dict) or not one.get("model"):
                continue
            model, ep = str(one["model"]), str(one.get("endpoint") or "")
            fam = ((routing.get("models") or {}).get(model) or {}).get("family") or model.split("-")[0]
            seen.setdefault(f"{model}@{ep}", {"id": f"{model}@{ep}", "model": model, "endpoint": ep, "family": fam})
    return sorted(seen.values(), key=lambda c: c["id"])


def _pick(value: Any, choices: list[Doc]) -> Doc | None:
    """A role's choice: ``inherit`` / None (back to the machine's), ``model@endpoint``, a model name, or a dict."""
    if value in (None, INHERIT, ""):
        return None
    if isinstance(value, dict):
        value = f"{value.get('model')}@{value.get('endpoint') or ''}" if value.get("endpoint") else value.get("model")
    text = str(value).strip()
    found = [c for c in choices if c["id"] == text] or [c for c in choices if c["model"] == text]
    if not found:
        known = ", ".join(c["id"] for c in choices) or "none"
        raise ValueError(f"{text[:80]!r} is not a model this machine's routing knows (choose one of: {known}); a new "
                         "model is added in Models setup first")
    return {"model": found[0]["model"], "endpoint": found[0]["endpoint"]}


def check_models(routing: Doc, models: Doc) -> None:
    for role in models:
        if role not in TEAM_ROLES:
            raise ValueError(f"a team sets the model of {', '.join(TEAM_ROLES)}; {role!r} stays this machine's")
    from kernel import lanes

    lanes.check_routing(overlay(routing, models))       # the verifier stays another family than the builder (FR-G6)


def _models_after(before: Doc, given: Any) -> Doc:
    from kernel import lanes

    if not isinstance(given, dict):
        raise ValueError("models is an object: {role: model@endpoint or inherit}")
    routing = lanes.load_routing()
    choices = model_choices(routing)
    after = dict(before)
    for role, value in given.items():
        if role not in TEAM_ROLES:
            raise ValueError(f"a team sets the model of {', '.join(TEAM_ROLES)}; {role!r} stays this machine's")
        picked = _pick(value, choices)
        if picked is None:
            after.pop(role, None)
        else:
            after[role] = picked
    check_models(routing, after)
    return after


def _roads_after(factory: Factory, before: Doc, given: Any) -> Doc:
    from kernel.roads import ENVIRONMENTS, PavedRoads

    if not isinstance(given, dict):
        raise ValueError("roads is an object: {environment: road or inherit}")
    known = PavedRoads.load(factory).roads
    after = dict(before)
    for env, road in given.items():
        if env not in ENVIRONMENTS:
            raise ValueError(f"an environment of a road is one of {', '.join(ENVIRONMENTS)}, got {env!r}")
        if road in (None, INHERIT, ""):
            after.pop(env, None)
            continue
        cfg = known.get(str(road))
        if cfg is None:
            raise ValueError(f"road {str(road)[:80]!r} is not a configured paved road (IT configures one in Settings)")
        envs: Any = cfg.get("environments")
        if envs is not None and env not in envs:
            raise ValueError(f"road {road!r} does not serve the {env} environment")
        after[env] = str(road)
    return after


def _enforcement_after(before: Doc, given: Any) -> tuple[Doc, list[Doc]]:
    from kernel import enforcement as ke

    if not isinstance(given, dict):
        raise ValueError("enforcement is an object: {levels, reviewers, preset}")
    wanted = ke.wanted_levels(given.get("levels"), given.get("preset"))
    who = ke._checked_reviewers(given.get("reviewers"))
    after = copy.deepcopy(before)
    changes = ke._apply(after, wanted, who)
    after["levels"] = {e: row for e, row in (after.get("levels") or {}).items() if row}
    return after, changes


def _diff(name: str, before: Doc, after: Doc) -> list[Doc]:
    keys = sorted({*before, *after})
    return [{"part": name, "key": k, "from": before.get(k), "to": after.get(k)} for k in keys
            if before.get(k) != after.get(k)]


def _after(factory: Factory, tid: str, *, enforcement: Any, models: Any, roads: Any) -> tuple[Doc, Doc, list[Doc]]:
    if enforcement is None and models is None and roads is None:
        raise ValueError("say what to change: enforcement, models or roads")
    before = read(factory, tid)
    after = copy.deepcopy(before)
    changes: list[Doc] = []
    if enforcement is not None:
        after["enforcement"], enf = _enforcement_after(before["enforcement"], enforcement)
        changes += [{"part": "enforcement", **c} for c in enf]
    if models is not None:
        after["models"] = _models_after(before["models"], models)
        changes += _diff("models", before["models"], after["models"])
    if roads is not None:
        after["roads"] = _roads_after(factory, before["roads"], roads)
        changes += _diff("roads", before["roads"], after["roads"])
    return before, after, changes


def _say(value: Any) -> str:
    if isinstance(value, dict):
        return f"{value.get('model')} at {value.get('endpoint')}"
    return str(value).replace("_", " ") if value else "what all teams use"


def lines(name: str, changes: list[Doc]) -> list[str]:
    out = []
    for c in changes:
        if c.get("part") == "enforcement" and "env" in c:
            out.append(f"{name}: {c['family']} in {c['env']} becomes {_say(c['to'])} (was {_say(c['from'])}).")
        elif c.get("part") == "enforcement":
            out.append(f"{name}: {c['reviewer']} is reviewed by {_say(c['to'])} (was {_say(c['from'])}).")
        elif c["part"] == "models":
            out.append(f"{name}: the {c['key']} uses {_say(c['to'])} (was {_say(c['from'])}).")
        else:
            out.append(f"{name}: the default road in {c['key']} is {_say(c['to'])} (was {_say(c['from'])}).")
    return out or ["Nothing changes."]


def _loosens(changes: list[Doc]) -> bool:
    from kernel import enforcement as ke

    return ke._loosens([c for c in changes if c.get("part") == "enforcement"])


def _check(factory: Factory, tid: str, person: str, persona: str, what: str) -> Doc:
    teams.check_who(person, persona, setters(factory), what)
    team = teams.read(factory, tid)
    if teams.is_solo(factory):
        raise NotForSolo(SOLO_SAYS)
    return team


def preview(factory: Factory, tid: str, *, enforcement: Any = None, models: Any = None, roads: Any = None,
            persona: str = "") -> Doc:
    """What a change would do, in lines, with the team's projects it reaches. It records nothing."""
    from kernel import teams_guard

    teams_guard.require_persona(persona, setters(factory), "change a team's settings")
    team = teams.read(factory, tid)
    if teams.is_solo(factory):
        raise NotForSolo(SOLO_SAYS)
    _, after, changes = _after(factory, tid, enforcement=enforcement, models=models, roads=roads)
    return {"team": tid, "lines": lines(team["name"], changes), "changes": changes, "settings": public(after),
            "projects": [p.pid for p in teams.projects_of(factory, tid)], "needs_reason": _loosens(changes)}


def set(factory: Factory, tid: str, *, enforcement: Any = None, models: Any = None, roads: Any = None,  # noqa: A001
        person: str, persona: str, reason: str = "") -> Doc:
    """Change the team's settings, signed; in the factory's ledger with the earlier value. Loosening a level needs a
    reason, as everywhere (FR-ENF2)."""
    team = _check(factory, tid, person, persona, "change a team's settings")
    _, after, changes = _after(factory, tid, enforcement=enforcement, models=models, roads=roads)
    said = " ".join(str(reason or "").split())[:300]
    if _loosens(changes) and not said:
        raise ValueError("loosening a level needs a reason: it is recorded with the change")
    if not changes:
        return {"team": tid, "settings": public(after), "lines": ["Nothing changes."], "changes": [], "saved": False,
                "surfaces": []}
    stored = _stored(factory, tid)
    after.update(team_created=team.get("created"), updated=factory.clock.stamp(), set_by=person, persona=persona)
    write_json(path_of(factory, tid), after)
    _journal(factory, SET_KIND, tid, before=stored, after=after, changes=changes, by=person, persona=persona,
             reason=said)
    surfaces = _resurface(factory, team, any(c["part"] == "models" for c in changes))
    said_lines = lines(team["name"], changes) + team_surface.lines(surfaces)
    return {"team": tid, "settings": public(after), "lines": said_lines, "changes": changes, "saved": True,
            "surfaces": surfaces}


def _resurface(factory: Factory, team: Doc, models_changed: bool) -> list[Doc]:
    """The team's projects with a repository compiled again when its models changed (kernel/team_surface.py)."""
    if not models_changed:
        return []
    return team_surface.for_team(factory, team["id"], f"team {team['name']}'s models changed")


def _journal(factory: Factory, kind: str, tid: str, **payload: Any) -> None:
    factory_project(factory).log(kind, {"key": f"team_settings:{tid}", "team": tid, **payload})


def _stack(factory: Factory, tid: str) -> list[Doc]:
    """The changes of the team's settings not yet undone, oldest first."""
    key = f"team_settings:{tid}"
    stack: list[Doc] = []
    for r in factory_project(factory).ledger().of_kind(SET_KIND, UNDONE_KIND):
        e = r["event"]
        p = e.get("payload") or {}
        if p.get("key") != key:
            continue
        if e["kind"] == UNDONE_KIND:
            if stack:
                stack.pop()
        else:
            stack.append({**p, "at": e.get("at")})
    return stack


def undo(factory: Factory, tid: str, *, person: str, persona: str) -> Doc:
    """Put back exactly what the team's last settings change replaced; the change stays in the record."""
    team = _check(factory, tid, person, persona, "undo a team's settings change")
    stack = _stack(factory, tid)
    if not stack:
        raise ValueError("there is nothing to undo here: no change was made, or all of them were undone")
    last = stack[-1]
    models = for_team(factory, tid).get("models") or {}
    if last.get("before") is None:
        path_of(factory, tid).unlink(missing_ok=True)
    else:
        write_json(path_of(factory, tid), last["before"])
    _journal(factory, UNDONE_KIND, tid, by=person, persona=persona, restored=last.get("before"))
    surfaces = _resurface(factory, team, (for_team(factory, tid).get("models") or {}) != models)
    return {"team": tid, "undone": True, "settings": public(read(factory, tid)), "surfaces": surfaces,
            "lines": [f"{team['name']}'s settings read as before the last change; the change stays in the record.",
                      *team_surface.lines(surfaces)]}


def history(factory: Factory, tid: str | None = None, limit: int = 20) -> list[Doc]:
    own = factory_project(factory, create=False)             # a reader never creates the factory's own records
    events = [r["event"] for r in own.ledger().of_kind(SET_KIND, UNDONE_KIND)] if own is not None else []
    rows = [{"at": e.get("at"), "kind": e["kind"], **{k: v for k, v in (e.get("payload") or {}).items()
                                                     if k not in ("before", "after", "restored")}} for e in events]
    rows = [r for r in rows if tid is None or r.get("team") == tid]
    return rows[-limit:][::-1]


def public(doc: Doc) -> Doc:
    return {part: copy.deepcopy(doc.get(part) or {}) for part in PARTS} | {
        k: doc.get(k) for k in ("updated", "set_by", "persona") if doc.get(k)}
