"""Board variants (FR-STA2-AC-1): the Board as one project-wide flow (``standard``) or as one board per discipline
(``disciplines``), with presets of disciplines and each project's own mapping.

A game studio works in disciplines (art, animation, audio, design, engineering, narrative, UI/UX, QA, production)
that hand work to each other; a product team in design, frontend, backend, data, QA and ops. A variant is chosen
**platform-wide** (the default for every project, kept in Rihmasto's own project) or **for one project** (its own
``board_variant.json``), and ``get`` always says which applies (``scope``: platform or project).

Each discipline of a preset has the folder patterns its work lives in (``Art/``, ``Assets/Art``, ``Audio/``,
``Docs/GDD``, ``Scripts/``, ``src/``, ``QA/``...), the words an item's own field uses for it (discipline, team,
department, role, label, area) and the team words of a CODEOWNERS line. A project adds or renames disciplines and their
folders (``custom``): one with a preset's id changes it, a new id is added.

``set_variant`` is signed by a person as a product owner, developer or IT and recorded as ``board_variant_set`` on the
project (or on Rihmasto's own record, platform-wide). Reading writes nothing.
"""

from __future__ import annotations

import re
from typing import Any

FILE = "board_variant.json"
VARIANTS = {"standard": "one Board for the whole project", "disciplines": "one board per discipline"}
SETTERS = ("product_owner", "developer", "it")
SCOPES = ("project", "platform")
ID = re.compile(r"[a-z][a-z0-9_]{0,30}\Z")
FOLDER = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_ ./*-]{0,80}\Z")
MAX_CUSTOM = 30


def _d(did: str, label: str, folders: list[str], words: list[str], teams: list[str] | None = None) -> dict[str, Any]:
    return {"id": did, "label": label, "folders": folders, "words": words, "teams": teams or [did]}


PRESETS: dict[str, dict[str, Any]] = {
    "game_studio": {"label": "Game studio", "disciplines": [
        _d("art", "Art", ["Art", "Assets/Art", "Assets/Textures", "Assets/Models", "Content/Art", "Sprites"],
           ["art", "artist", "concept", "texture", "model", "2d", "3d", "vfx"], ["art", "artists"]),
        _d("animation", "Animation", ["Animation", "Animations", "Assets/Animation", "Assets/Animations"],
           ["animation", "animator", "rig", "rigging", "mocap"], ["animation", "animators"]),
        _d("audio", "Audio", ["Audio", "Sound", "Sounds", "Music", "Assets/Audio", "Content/Audio"],
           ["audio", "sound", "sfx", "music", "composer", "voice"], ["audio", "sound"]),
        _d("design", "Design", ["Design", "Docs/GDD", "GDD", "Docs/Design", "Levels", "Design/Levels"],
           ["design", "designer", "game design", "level design", "gdd", "balance", "level"], ["design"]),
        _d("engineering", "Engineering", ["Scripts", "Source", "src", "Code", "Engine", "Assets/Scripts"],
           ["engineering", "engineer", "programming", "programmer", "code", "tech", "gameplay"],
           ["engineering", "eng", "dev", "programmers"]),
        _d("narrative", "Narrative", ["Narrative", "Story", "Dialogue", "Writing", "Docs/Story"],
           ["narrative", "writer", "writing", "story", "dialogue", "lore"], ["narrative", "writers"]),
        _d("ui_ux", "UI/UX", ["UI", "UX", "Assets/UI", "Content/UI"], ["ui", "ux", "ui/ux", "hud", "menu", "interface"],
           ["ui", "ux"]),
        _d("qa", "QA", ["QA", "Tests", "Test", "tests"], ["qa", "test", "testing", "tester", "bug"], ["qa"]),
        _d("production", "Production", ["Production", "Docs/Production", "Planning"],
           ["production", "producer", "schedule", "milestone", "planning"], ["production", "producers"]),
    ]},
    "product_team": {"label": "Product team", "disciplines": [
        _d("design", "Design", ["design", "Design", "docs/design"], ["design", "designer", "ux", "ui"], ["design"]),
        _d("frontend", "Frontend", ["frontend", "web", "app", "client", "src/ui"], ["frontend", "front-end", "web",
                                                                                     "client"], ["frontend", "web"]),
        _d("backend", "Backend", ["backend", "server", "api", "services", "src/api"], ["backend", "back-end", "api",
                                                                                     "server"], ["backend", "api"]),
        _d("data", "Data", ["data", "analytics", "etl", "notebooks"], ["data", "analytics", "etl", "ml"], ["data"]),
        _d("qa", "QA", ["qa", "tests", "e2e"], ["qa", "test", "testing", "bug"], ["qa"]),
        _d("ops", "Ops", ["ops", "infra", "deploy", ".github/workflows"], ["ops", "infra", "devops", "deploy", "sre"],
           ["ops", "infra", "sre"]),
    ]},
}


def _signed(person: str, persona: str) -> str:
    from kernel.canon import DecisionRefused
    from kernel.people import is_person

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a board variant is chosen by a named person")
    if persona not in SETTERS:
        raise DecisionRefused(f"a product owner, developer or IT chooses the board variant, not a "
                              f"{persona.replace('_', ' ')}")
    return person.strip()


def _kept(holder: Any) -> dict[str, Any]:
    got = holder.read(FILE, {}) if holder is not None else {}
    return got if isinstance(got, dict) and got.get("variant") in VARIANTS else {}


def _platform_holder(factory: Any, create: bool = False) -> Any:
    from kernel.learn import factory_project

    return factory_project(factory, create=create)


def _plain(folder: str) -> bool:
    """A folder pattern inside the project: plain characters, never a step up."""
    return bool(FOLDER.match(folder)) and ".." not in folder


def _one(d: Any) -> dict[str, Any]:
    """One discipline of a project's own: a plain id, a label and plain folder patterns; else refused."""
    if not isinstance(d, dict):
        raise ValueError("each discipline is {id, label, folders}")
    label = " ".join(str(d.get("label") or d.get("id") or "").split())[:40]
    did = str(d.get("id") or re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_"))[:31]
    folders = [str(f).strip().strip("/") for f in d.get("folders") or []][:20]
    if not ID.match(did) or not label or not all(_plain(f) for f in folders):
        raise ValueError(f"a discipline needs a plain id, a label and plain folder patterns: {d!r}")
    words = [str(w).lower()[:30] for w in d.get("words") or [] if str(w).strip()][:20]
    return {"id": did, "label": label, "folders": folders, "words": words or [did, label.lower()], "teams": [did]}


def _custom(raw: Any) -> list[dict[str, Any]]:
    """A project's own disciplines: id, label and folder patterns (each plain); anything else is refused."""
    if raw in (None, ""):
        return []
    if not isinstance(raw, list) or len(raw) > MAX_CUSTOM:
        raise ValueError(f"disciplines is a list of at most {MAX_CUSTOM} {{id, label, folders}}")
    return [_one(d) for d in raw]


def disciplines(preset: str | None, custom: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The preset's disciplines with the project's own added or changed (same id: changed; a new id: added)."""
    base = [dict(d) for d in (PRESETS.get(preset or "", {}).get("disciplines") or [])]
    by_id = {d["id"]: d for d in base}
    for c in custom or []:
        if c["id"] in by_id:
            by_id[c["id"]].update({k: v for k, v in c.items() if v})
        else:
            base.append(c)
            by_id[c["id"]] = c
    return base


def _resolved(rec: dict[str, Any]) -> dict[str, Any]:
    variant = rec.get("variant") or "standard"
    preset = rec.get("preset") if rec.get("preset") in PRESETS else ("game_studio" if variant == "disciplines"
                                                                       and not rec.get("custom") else None)
    return {"variant": variant, "preset": preset, "custom": rec.get("custom") or [],
            "disciplines": disciplines(preset, rec.get("custom")) if variant == "disciplines" else []}


def get(factory: Any, project: Any = None) -> dict[str, Any]:
    """The variant that applies (the project's own, else the platform default), saying which."""
    plat = _kept(_platform_holder(factory))
    own = _kept(project) if project is not None and not str(project.pid).startswith("_") else {}
    used, scope = (own, "project") if own else (plat, "platform")
    out = _resolved(used) | {
        "scope": scope, "scope_said": "This project only" if scope == "project" else
        "Every project (platform default)", "platform": _resolved(plat) | {"by": plat.get("by")},
        "own": (_resolved(own) | {"by": own.get("by")}) if own else None,
        "variants": VARIANTS, "presets": {k: v["label"] for k, v in PRESETS.items()}, "setters": list(SETTERS)}
    if project is not None:
        out["project"] = project.pid
    return out


def _holder(factory: Any, project: Any, scope: str) -> Any:
    """Where the choice is kept: the project's own records, or Rihmasto's own for every project."""
    if scope not in SCOPES:
        raise ValueError("scope is project (this project only) or platform (every project)")
    holder = _platform_holder(factory, create=True) if scope == "platform" else project
    if holder is None or (scope == "project" and str(project.pid).startswith("_")):
        raise ValueError("open a project to choose its own board variant, or choose it for every project")
    return holder


def _record(fields: dict[str, Any]) -> dict[str, Any]:
    """The variant, its preset and the project's own disciplines, checked."""
    variant = str(fields.get("variant") or "").strip()
    if variant not in VARIANTS:
        raise ValueError(f"variant is one of {', '.join(VARIANTS)}")
    preset = str(fields.get("preset") or "").strip() or None
    if preset is not None and preset not in PRESETS and preset != "custom":
        raise ValueError(f"preset is one of {', '.join(PRESETS)} or custom")
    custom = _custom(fields.get("disciplines"))
    if preset == "custom" and not custom:
        raise ValueError("a custom variant names its disciplines: [{id, label, folders}]")
    return {"variant": variant, "preset": None if preset == "custom" else preset, "custom": custom}


def set_variant(factory: Any, project: Any, fields: dict[str, Any], *, person: str, persona: str,
                scope: str = "project") -> dict[str, Any]:
    """Choose the variant for this project (``scope`` project) or every project (``platform``); signed, recorded.
    ``inherit`` on a project removes its own choice, so the platform default applies again."""
    who = _signed(person, persona)
    holder = _holder(factory, project, scope)
    if fields.get("inherit") and scope == "project":
        holder.path(FILE).unlink(missing_ok=True)
        holder.log("board_variant_set", {"scope": scope, "inherit": True, "person": who, "persona": persona})
        return get(factory, project)
    rec = _record(fields) | {"by": {"person": who, "persona": persona, "at": factory.clock.stamp()}}
    holder.write(FILE, rec)
    holder.log("board_variant_set", {"scope": scope, "variant": rec["variant"], "preset": rec["preset"],
                                     "custom": [c["id"] for c in rec["custom"]], "person": who, "persona": persona})
    return get(factory, project)


__all__ = ["PRESETS", "SCOPES", "SETTERS", "VARIANTS", "disciplines", "get", "set_variant"]
