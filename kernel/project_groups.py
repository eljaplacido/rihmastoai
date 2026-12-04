"""Related projects under one automation (FR-AUM1): Rihma finds the projects that belong together, by rule, and
offers one shared automation for them as a fix (Apply to all N, signed once).

``related(factory)`` finds groups of two or more products (not archived, not Rihmasto's own). The bases, in order,
the first that takes a project wins (a project is in at most one group):

1. **one repository**: the same GitHub ``owner/name`` behind them (kernel/project_origin.py ``github_repo``): parts
   of one repository;
2. **one parent folder**: their main source folders sit under one parent folder. A parent that holds anything is
   not a group: a drive root, the home folder, a folder named for where code is kept (``GENERIC``: desktop, dev,
   src, code, repos, projects, git, workspace, documents), or one that holds more than half of all products that
   have a source;
3. **one tag**: a tag two or more of them already share (kernel/automations.py ``set_tags``).

Each group has a key (a slug of what joins them), a label, the tag its automation is scoped to, its projects, its
basis and a sentence. ``fixes`` offers one fix per offered group (``automations.group.<key>``, Rihma suggests,
area automations): ``join_project_group`` on each member, P2 when two or more members had commits in the last 30
days, else P3, and "Dismiss everywhere" through ``dismiss_project_group``.

``join`` (signed) tags the project with the group's tag, keeping its other tags, and sets the shared automation
once (a nightly watch of new commits scoped to the tag, so every member, and every project tagged later, is
watched); a second join sets none. ``dismiss`` (signed) remembers a person's "not here" for that project in
``_factory/project_groups.json``. Reading writes nothing.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from kernel import fixes as kfixes
from kernel.canon import DecisionRefused

AREA = "automations"
FILE = "project_groups.json"
GENERIC = {"desktop", "dev", "src", "code", "repos", "repositories", "projects", "git", "github", "workspace",
           "workspaces", "documents", "source", "sources", "home", "users"}
KEY = re.compile(r"[a-z0-9][a-z0-9-]{0,40}\Z")
BASIS = {"origin": "one GitHub repository", "folder": "one parent folder", "tag": "one tag"}
WATCH = {"trigger": {"kind": "schedule", "daily": "02:00"}, "action": {"kind": "watch", "what": "commits"}}


def _slug(text: str, limit: int = 32) -> str:
    out = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:limit].strip("-")
    return out or "group"


def products(factory: Any) -> list[Any]:
    """The projects a group may hold: not archived, not Rihmasto's own."""
    return [p for p in factory.projects() if not p.pid.startswith("_") and not p.meta.get("archived")]


def _origin(p: Any) -> str | None:
    from kernel import project_origin

    try:
        return project_origin.github_repo(p).get("slug")
    except (OSError, ValueError, KeyError):
        return None


def _main(p: Any) -> Path | None:
    from kernel import project_origin

    try:
        found = next((f for f in project_origin.folders(p) if f["role"] == "main"), None)
    except (OSError, ValueError, KeyError):
        return None
    return Path(found["path"]) if found else None


def _generic(parent: Path, held: int, sources: int) -> bool:
    """A parent folder that holds anything: never a group by itself."""
    try:
        home = Path.home().resolve()
        here = parent.resolve()
    except (OSError, RuntimeError):
        return True
    return (here.parent == here or here == home or here.name.lower() in GENERIC or held * 2 > sources)


def _grouped(rows: dict[str, list[Any]], basis: str, taken: set[str], out: list[dict[str, Any]],
             label_of: Any) -> None:
    """Each value two or more untaken projects share becomes a group, its projects taken."""
    for value, members in sorted(rows.items()):
        free = [p for p in members if p.pid not in taken]
        if len(free) < 2:
            continue
        label = str(label_of(value))
        key = _slug(value if basis != "folder" else label)
        while any(g["key"] == key for g in out):
            key = _slug(key + "-" + basis, 40)
        tag = value if basis == "tag" else _slug(label)
        names = ", ".join(str(p.meta.get("title") or p.pid) for p in free)
        out.append({"key": key, "label": label, "tag": tag, "projects": sorted(p.pid for p in free), "basis": basis,
                    "value": value, "said": f"{BASIS[basis]} ({label if basis == 'folder' else value}): {names}"})
        taken.update(p.pid for p in free)


def related(factory: Any) -> list[dict[str, Any]]:
    """The groups of related products, by rule: one repository, one parent folder, one tag, in that order."""
    ps = products(factory)
    by_origin: dict[str, list[Any]] = {}
    by_parent: dict[str, list[Any]] = {}
    by_tag: dict[str, list[Any]] = {}
    mains: dict[str, Path] = {}
    for p in ps:
        slug = _origin(p)
        if slug:
            by_origin.setdefault(slug.lower(), []).append(p)
        main = _main(p)
        if main is not None:
            mains[p.pid] = main
        for t in p.meta.get("tags") or []:
            by_tag.setdefault(str(t), []).append(p)
    for pid, main in mains.items():
        by_parent.setdefault(str(main.parent), []).append(next(p for p in ps if p.pid == pid))
    by_parent = {k: v for k, v in by_parent.items() if not _generic(Path(k), len(v), len(mains))}
    out: list[dict[str, Any]] = []
    taken: set[str] = set()
    _grouped(by_origin, "origin", taken, out, lambda v: v.split("/", 1)[-1])
    _grouped(by_parent, "folder", taken, out, lambda v: Path(v).name)
    _grouped(by_tag, "tag", taken, out, lambda v: v)
    return out


def public(g: dict[str, Any]) -> dict[str, Any]:
    """A group as any reader sees it: a folder group's value is the folder's name, never its whole path on this
    machine."""
    return g | {"value": g["label"]} if g["basis"] == "folder" else dict(g)


def group(factory: Any, key: str) -> dict[str, Any]:
    """The group with this key now; KeyError when there is none."""
    found = next((g for g in related(factory) if g["key"] == key), None)
    if found is None:
        raise KeyError(f"no group of related projects named {key!r} now (ask again which projects are related)")
    return found


def automation_of(factory: Any, g: dict[str, Any]) -> dict[str, Any] | None:
    """The shared automation set up for the group: a watch scoped to its tag."""
    from kernel import automations as au

    return next((a for a in au.automations(factory) if a["scope"].get("kind") == "tag"
                 and a["scope"].get("tag") == g["tag"] and a["action"]["kind"] == "watch"), None)


def _kept(factory: Any) -> dict[str, Any]:
    from kernel.learn import factory_project

    own = factory_project(factory, create=False)          # reading never creates Rihmasto's own project
    got = own.read(FILE, {}) if own is not None else {}
    return got if isinstance(got, dict) else {}


def dismissed(factory: Any, key: str) -> dict[str, Any]:
    """Who dismissed the group on which project: {pid: {by, persona, at}}."""
    return dict((_kept(factory).get("dismissed") or {}).get(key) or {})


def state(factory: Any, g: dict[str, Any]) -> str:
    """set_up (its automation exists and every member carries its tag), dismissed (on every member), or offered."""
    no = dismissed(factory, g["key"])
    if automation_of(factory, g) is not None and all(g["tag"] in (factory.project(p).meta.get("tags") or [])
                                                     for p in g["projects"]):
        return "set_up"
    return "dismissed" if all(p in no for p in g["projects"]) else "offered"


def _open(factory: Any, g: dict[str, Any]) -> list[str]:
    """The members the group's fix still fits: not dismissed there, and not yet joined."""
    no = dismissed(factory, g["key"])
    set_up = automation_of(factory, g) is not None
    return [p for p in g["projects"] if p not in no
            and not (set_up and g["tag"] in (factory.project(p).meta.get("tags") or []))]


def _priority(factory: Any, pids: list[str]) -> str:
    from kernel.automation_suggest_more import commits_30d

    busy = sum(1 for p in pids if (commits_30d(factory.project(p)) or 0) > 0)
    return "P2" if busy >= 2 else "P3"


def fixes(factory: Any, project: Any = None) -> list[kfixes.Fix]:
    """One fix per offered group (on this project's group only, when given)."""
    out = []
    for g in related(factory):
        if project is not None and project.pid not in g["projects"]:
            continue
        pids = _open(factory, g)
        if not pids:
            continue
        n = len(g["projects"])
        out.append(kfixes.Fix(
            id=f"automations.group.{g['key']}", area=AREA, kind="group_watch",
            title=f"Watch the {g['label']} parts together", op="join_project_group", projects=pids,
            args={p: {"group": g["key"]} for p in pids}, dismiss="dismiss_project_group",
            priority=_priority(factory, g["projects"]), cause=f"automation_gap:group:{g['key']}",
            writes={p: [f"projects/{p}/project.json (tag {g['tag']})", "automations/automations.json (one shared "
                        f"watch for the {n} parts, once)"] for p in pids},
            evidence={"said": g["said"], "count": n, "href": "#/automations"}))
    return out


def join(factory: Any, project: Any, key: str, *, person: str, persona: str) -> dict[str, Any]:
    """Tag the project with its group's tag and set the group's shared watch once; signed and recorded."""
    from kernel import automations as au
    from kernel.access import require
    from kernel.learn import factory_project
    from kernel.store import updating_json

    au.check_persona("watch", person, persona)
    require(project, person, persona)
    g = group(factory, key)
    if project.pid not in g["projects"]:
        raise ValueError(f"{project.pid} is not one of the {g['label']} parts ({', '.join(g['projects'])})")
    tags = [str(t) for t in project.meta.get("tags") or []]
    if g["tag"] not in tags:
        au.set_tags(project, [*tags, g["tag"]], person=person, persona=persona)
    a = automation_of(factory, g)
    made = a is None
    if a is None:
        a = au.add(factory, {"name": f"Watch the {g['label']} parts", **WATCH,
                             "scope": {"kind": "tag", "tag": g["tag"]}}, person=person, persona=persona)
    if project.pid in dismissed(factory, key):        # set up by hand: offered there again from now on
        with updating_json(factory_project(factory).path(FILE), {}) as kept:
            ((kept.get("dismissed") or {}).get(key) or {}).pop(project.pid, None)
    project.log("project_group_joined", {"group": key, "tag": g["tag"], "automation": a["id"], "made": made,
                                         "basis": g["basis"], "person": person, "persona": persona})
    return {"group": key, "tag": g["tag"], "automation": a["id"], "made": made,
            "said": f"{project.meta.get('title') or project.pid} joined the {g['label']} parts: {a['id']} watches "
                    f"every project tagged {g['tag']}"}


def dismiss(factory: Any, project: Any, key: str, *, person: str, persona: str) -> dict[str, Any]:
    """Do not offer this group on this project again; remembered with who and when, and recorded."""
    from kernel.access import require
    from kernel.learn import factory_project
    from kernel.people import PERSONAS, is_person
    from kernel.store import updating_json

    if not is_person(person) or persona not in PERSONAS:
        raise DecisionRefused("a group is dismissed by a named person with a persona")
    if not KEY.match(str(key or "")):
        raise ValueError("a group is named by its key")
    require(project, person, persona)
    with updating_json(factory_project(factory).path(FILE), {}) as kept:
        kept.setdefault("dismissed", {}).setdefault(key, {})[project.pid] = {
            "by": person, "persona": persona, "at": factory.clock.stamp()}
    project.log("project_group_dismissed", {"group": key, "person": person, "persona": persona})
    return {"group": key, "project": project.pid, "state": "dismissed"}


__all__ = ["BASIS", "FILE", "GENERIC", "KEY", "automation_of", "dismiss", "dismissed", "fixes", "group", "join",
           "products", "public", "related", "state"]
