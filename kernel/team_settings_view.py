"""A team's settings as the Teams page and Ask Rihma read them (kernel/team_settings.py, D-0029, FR-TM8): each value
with where it comes from (the team, all teams, or the shipped default), the choices a person may pick, and the projects
of the team that override it. Nothing here writes.
"""

from __future__ import annotations

from typing import Any

from kernel import enforcement as ke
from kernel import team_settings as ts
from kernel import teams
from kernel.store import Factory

FROM_WORD = {"team": "from the team", "platform": "all teams", "home": "all teams", "default": "shipped default",
             "project": "overrides the team"}
Doc = dict[str, Any]


def _routing() -> Doc | None:
    from kernel import lanes

    try:
        return lanes.load_routing()
    except (OSError, ValueError):
        return None


def models_rows(team_models: Doc, routing: Doc | None) -> list[Doc]:
    from kernel.models_setup import ROLE_PURPOSE

    roles = (routing or {}).get("roles") or {}
    out = []
    for role in ts.TEAM_ROLES:
        mine = team_models.get(role)
        spec = mine or roles.get(role) or {}
        out.append({"role": role, "purpose": ROLE_PURPOSE.get(role, ""), "model": spec.get("model"),
                    "endpoint": spec.get("endpoint"), "source": "team" if mine else "home",
                    "from": FROM_WORD["team" if mine else "home"]})
    return out


def roads_rows(factory: Factory, team_roads: Doc) -> list[Doc]:
    from kernel.roads import ENVIRONMENTS

    return [{"env": env, "road": team_roads.get(env), "source": "team" if team_roads.get(env) else "default",
             "from": FROM_WORD["team"] if team_roads.get(env) else "the project's own, else its maturity's road"}
            for env in ENVIRONMENTS]


def road_choices(factory: Factory) -> list[Doc]:
    from kernel.roads import PavedRoads

    paved = PavedRoads.load(factory)
    return [{"id": name, "kind": cfg.get("kind"), "environments": cfg.get("environments"),
             "configured": cfg.get("configured") is True} for name, cfg in sorted(paved.roads.items())]


def overriding(factory: Factory, tid: str) -> list[Doc]:
    """The team's projects that set some of the same things themselves: the team's value does not reach those."""
    out = []
    for p in teams.projects_of(factory, tid):
        own = ke.project_settings(p)
        cells = [f"{e}/{f}" for e, row in (own.get("levels") or {}).items() for f in row]
        road = p.meta.get("paved_road")
        if cells or own.get("reviewers") or road:
            out.append({"project": p.pid, "title": p.meta.get("title") or p.pid, "cells": cells,
                        "reviewers": sorted(own.get("reviewers") or {}), "road": road if isinstance(road, str) else
                        ("own per environment" if road else None), "from": FROM_WORD["project"]})
    return out


def describe(factory: Factory, tid: str) -> Doc:
    """Everything the team's settings card shows: the values in force for the team's projects and their sources."""
    team = teams.read(factory, tid)
    solo = teams.is_solo(factory)
    doc = ts.read(factory, tid)
    routing = _routing()
    cells = [c | {"from": FROM_WORD[c["scope"]], "reviewer_from": FROM_WORD[c["reviewer_scope"]]}
             for c in ke.grid(factory, None, team=None if solo else tid)]
    return {"team": {"id": team["id"], "name": team["name"], "auto": bool(team.get("auto"))}, "solo": solo,
            "solo_says": ts.SOLO_SAYS if solo else None, "setters": list(ts.setters(factory)),
            "settings": ts.public(doc), "cells": cells, "levels": ke.levels_of(cells),
            "models": models_rows({} if solo else doc["models"], routing),
            "model_choices": ts.model_choices(routing) if routing else [],
            "roads": roads_rows(factory, {} if solo else doc["roads"]), "road_choices": road_choices(factory),
            "overriding": overriding(factory, tid),
            "projects": [{"id": p.pid, "title": p.meta.get("title") or p.pid} for p in teams.projects_of(factory, tid)],
            "meta": {"levels": list(ke.LEVELS), "environments": list(ke.ENVIRONMENTS), "families": list(ke.FAMILIES),
                     "reviewers": list(ke.REVIEWERS), "presets": [{"id": k, "label": v["label"]}
                                                                  for k, v in ke.PRESETS.items()],
                     "roles": list(ts.TEAM_ROLES), "inherit": ts.INHERIT},
            "history": ts.history(factory, tid)}
