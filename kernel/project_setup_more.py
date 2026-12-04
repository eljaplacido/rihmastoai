"""The full feature set per project, each by one click (FR-SET1-AC-13): seven more items of the Set up checklist.

The owner (2026-11-24): "For all projects I want to see them populated with the entire features of Rihmasto." The
checklist (kernel/project_setup.py) did three items by a click; the other seven only opened their place. Each now has
its builder (its state read from the records: set up, offered or not applicable) and its doer, which writes only
through the feature's own signed path and keeps that path's persona and setter refusals:

- **insights_review**: the module that shows Insights and Review turned on for this project (kernel/modules.py);
- **ai_tools**: Claude Code (or Cursor when Claude Code is not on this machine) connected in the project's folder at
  the live level (kernel/ide_connect.py); a project whose folder is not on this machine is refused with why;
- **posture**: the posture recommended for its kind of work (kernel/posture_change.py change), its preview lines in
  the item's why before the click;
- **outputs**: the outputs proposed for its audiences (kernel/outputs.py choose);
- **destinations**: where it runs read from its files, and the destinations checked as the cockpit's Check does
  (kernel/destinations_feedback.py); set up once its files declare a host or a check is recorded;
- **agent_observability**: the project mapped to the agent hub's id this machine reads from its repository
  (kernel/agentobs/mapping.py); set up once mapped;
- **gnomon_audits**: Gnomon's security audit enabled daily (kernel/checks store.enable, gnomon_security); set up
  once any of Gnomon's checks is enabled or an eval has run.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from kernel.project_setup import (
    OPTIONAL,
    OPTIONAL_SAID,
    OPTIONAL_VIEW,
    Item,
    _do,
    _item,
    _open,
)
from kernel.store import Factory, Project

GNOMON_CHECK = "gnomon_security"
AGENT_KINDS = {"workspace_opened", "workspace_launched", "agent_handoff", "channel_posted", "ide_connected"}


def _insights(project: Project) -> Item:
    from kernel.modules import shown

    on = shown(project, "views", "insights") and shown(project, "views", "review")
    if on:
        return _item("insights_review", "Insights and Review", "set_up",
                     "its activity is counted in Insights and shown in Review since you last looked",
                     _open("Open Review", "review", "review_mark"))
    return _item("insights_review", "Insights and Review", "offered", "the module that shows them is off for this "
                 "project", _do("Turn on Insights and Review for this project"))


def _agents(project: Project, f: dict[str, Any], kinds: set[str]) -> Item:
    from kernel.ide_connect import folder_of

    label = "AI tools, IDE hand-off and the agent channel"
    if not (f["repository"] or f["built"]):
        return _item("ai_tools", label, "not_applicable",
                     "there is no code to work on from an IDE yet: it opens once the first build is in")
    used = kinds & AGENT_KINDS
    if used:
        return _item("ai_tools", label, "set_up", "agents work on it: " + ", ".join(sorted(used)),
                     _open("Open the agent channel", "agents", "channel_post"))
    if folder_of(project) is None:
        return _item("ai_tools", label, "offered", "its folder is not on this machine: connect your IDE where the "
                     "code is, from its own folder", _open("Work on it from your IDE", "overview", "ide_setup"))
    return _item("ai_tools", label, "offered", "work on it from your IDE; the agent's questions come back here",
                 _do(f"Connect {_tool_name()} in its folder"))


def _tool() -> str:
    from kernel.ide_connect import _find

    return "claude" if _find("claude") else "cursor"


def _tool_name() -> str:
    return "Claude Code" if _tool() == "claude" else "Cursor"


def recommended_posture(project: Project) -> str:
    """The posture recommended for its kind of work: the factory preset's, else balanced where its maturity runs at
    it, else the first posture that runs at its maturity."""
    from kernel.modules import suggested_posture
    from kernel.posture import POSTURES

    maturity = project.meta.get("maturity")
    hint = suggested_posture(project.factory)
    if hint in POSTURES and (not maturity or maturity in POSTURES[hint]["maturities"]):
        return str(hint)
    fits = [n for n, p in POSTURES.items() if maturity in p["maturities"]]
    return "balanced" if "balanced" in fits or not fits else fits[0]


def _posture(project: Project) -> Item:
    from kernel import posture_change as pc

    chosen = project.meta.get("posture")
    if chosen:
        return _item("posture", "Posture", "set_up", f"{chosen.get('name') or 'chosen'}: it sets how strict the "
                     "gates and the evidence are", _open("Change the posture", "overview", "posture"))
    name = recommended_posture(project)
    said = pc.what_changes(project, pc.proposed(project, name))
    lines = said["now"] + said["later"]
    return _item("posture", "Posture", "offered", f"no posture chosen; {name} is recommended for its kind of work"
                 + (": " + "; ".join(lines) if lines else ""), _do(f"Apply the {name} posture") | {"posture": name})


def _outputs(project: Project) -> Item:
    from kernel.outputs import chosen, proposed_targets

    picked = chosen(project)
    if picked:
        return _item("outputs", "Outputs", "set_up", "chosen: " + ", ".join(picked[:5]),
                     _open("Open its outputs", "outputs", "build_outputs"))
    proposed = proposed_targets(project)
    if not proposed:
        return _item("outputs", "Outputs", "offered", "choose what each audience receives (a report, a deck, the docs)",
                     _open("Choose the outputs", "outputs", "choose_outputs"))
    return _item("outputs", "Outputs", "offered", "proposed for its audiences: " + ", ".join(proposed),
                 _do("Choose the proposed outputs: " + ", ".join(proposed)))


def _available(iid: str) -> bool:
    from kernel.copilot_catalog import has

    return any(has(m) for m in OPTIONAL[iid])


def _optional(project: Project, iid: str, label: str, kinds: set[str]) -> Item:
    if not _available(iid):
        return _item(iid, label, "not_applicable", "this build does not have it yet")
    used, why, act = USED[iid](project, kinds)
    if used:
        return _item(iid, label, "set_up", why, _open(f"Open {label}", OPTIONAL_VIEW.get(iid, "overview"), None))
    return _item(iid, label, "offered", f"{OPTIONAL_SAID[iid]}: {why}" if why else OPTIONAL_SAID[iid],
                 _do(act) | {"view": OPTIONAL_VIEW.get(iid)} if act
                 else _open(f"Open {label}", OPTIONAL_VIEW.get(iid, "overview"), None))


def _destinations_used(project: Project, kinds: set[str]) -> tuple[bool, str, str | None]:
    from kernel.destinations import declared

    found = declared(project)
    if found:
        return True, "its files say where it runs: " + ", ".join(d["label"] for d in found[:3]), None
    if "destinations_checked" in kinds:
        return True, "its destinations were checked; none is declared in its files yet", None
    return False, "", "Read where it runs and check its destinations"


def _agentobs_used(project: Project, kinds: set[str]) -> tuple[bool, str, str | None]:
    from kernel.agentobs.mapping import candidates, current

    mapped = current(project)
    if mapped:
        return True, f"mapped to the agent hub's project {mapped['hub_project']}", None
    found = candidates(project)
    if not found:
        return False, "its folder is not on this machine, so the hub's id for it cannot be read here", None
    return False, f"the hub knows its sessions as {found[0]['id']} ({found[0]['from']})", f"Map it as {found[0]['id']}"


def _gnomon_used(project: Project, kinds: set[str]) -> tuple[bool, str, str | None]:
    from kernel.checks import store as cstore

    on = sorted(k for k in cstore.enabled(project) if k.startswith("gnomon_"))
    if on or "eval_ran" in kinds:
        return True, ("enabled: " + ", ".join(on[:4])) if on else "an eval has run on it", None
    return False, "", "Run Gnomon's security audit daily"


USED: dict[str, Callable[[Project, set[str]], tuple[bool, str, str | None]]] = {
    "destinations": _destinations_used, "agent_observability": _agentobs_used, "gnomon_audits": _gnomon_used}


def items(factory: Factory, project: Project, f: dict[str, Any], kinds: set[str]) -> list[Item]:
    """The seven items, in the checklist's order."""
    return [_insights(project), _agents(project, f, kinds), _posture(project), _outputs(project),
            _optional(project, "destinations", "Destinations", kinds),
            _optional(project, "agent_observability", "Agent observability", kinds),
            _optional(project, "gnomon_audits", "Gnomon audits", kinds)]


# -- who may click it: the feature's own setters (FR-ASK1: never offered to a persona its path refuses) ------------

def setters(project: Project, item: str) -> tuple[str, ...] | None:
    """The personas an item's one click is for, from its feature's own rule; None when its own path alone decides."""
    from kernel import modules, outputs
    from kernel.agentobs import MAPPERS
    from kernel.checks import ENABLERS

    if item == "posture":
        from kernel import posture_change as pc
        from kernel.posture import LOOSENERS, SETTERS

        loosens = pc.what_changes(project, pc.proposed(project, recommended_posture(project)))["loosens"]
        return tuple(LOOSENERS if loosens else SETTERS)
    rules = {"insights_review": modules.SETTERS, "outputs": outputs.CHOOSERS, "agent_observability": MAPPERS,
             "gnomon_audits": ENABLERS}
    return tuple(rules[item]) if item in rules else None


def refused(factory: Factory, pid: str | None, item: str, persona: str | None) -> str | None:
    """Why ``persona`` may not do the item's one click, naming whose it is; None when it may (or the path decides)."""
    if not pid or not persona or item not in DOERS:
        return None
    try:
        project = factory.project(pid)
    except KeyError:
        return None
    who = setters(project, item)
    if who is None or persona in who:
        return None
    names = " or ".join(w.replace("_", " ") for w in who)
    return (f"setting up {item.replace('_', ' ')} is for the {names} persona, not {persona.replace('_', ' ')}: "
            "switch persona in the person chip, or ask one of them")


# -- one click, each through the feature's own signed path ----------------------------------------------------

def _do_insights(factory: Factory, project: Project, person: str, persona: str, _s: str | None = None) -> dict:
    from kernel import modules

    owners = sorted({m for m in (modules.owner("views", "insights"), modules.owner("views", "review")) if m})
    return modules.set_modules(project, person=person, persona=persona, enable=owners,
                               reason="set up: Insights and Review for this project")


def _do_ai_tools(factory: Factory, project: Project, person: str, persona: str, _s: str | None = None) -> dict:
    from kernel import ide_connect

    if ide_connect.folder_of(project) is None:
        raise ValueError("its folder is not on this machine: connect your IDE from the folder where the code is "
                         "(rihmasto ide connect <pid> --folder <path>), or from that machine's cockpit")
    return ide_connect.connect(project, tool=_tool(), person=person, persona=persona, level="live")


def _do_posture(factory: Factory, project: Project, person: str, persona: str, _s: str | None = None) -> dict:
    from kernel.posture_change import change

    name = recommended_posture(project)
    kind = project.meta.get("profile") or "its kind of work"
    return change(project, name, person=person, persona=persona, reason=f"set up: recommended for {kind}")


def _do_outputs(factory: Factory, project: Project, person: str, persona: str, _s: str | None = None) -> dict:
    from kernel import outputs

    proposed = outputs.proposed_targets(project)
    if not proposed:
        raise ValueError("no output is proposed for its audiences: choose them on its Outputs view")
    return outputs.choose(project, proposed, person=person, persona=persona, reason="set up: proposed for its audience"
                                                                                    "s")


def _do_destinations(factory: Factory, project: Project, person: str, persona: str, _s: str | None = None) -> dict:
    from kernel import destinations_feedback
    from kernel.people import is_person

    if not is_person(person):
        raise ValueError(f"{person!r} is not a person")
    out = destinations_feedback.check(project, person=person, persona=persona, via="setup")
    return {k: out.get(k) for k in ("at", "summary", "said")}


def _do_agentobs(factory: Factory, project: Project, person: str, persona: str, _s: str | None = None) -> dict:
    from kernel.agentobs.mapping import candidates, map_project

    found = candidates(project)
    if not found:
        raise ValueError("its folder is not on this machine, so the hub's id for it cannot be read here: map it on "
                         "its Agent sessions view")
    return map_project(project, found[0]["id"], person=person, persona=persona, how="suggested",
                       reason=f"set up: {found[0]['from']}") or {}


def _do_gnomon(factory: Factory, project: Project, person: str, persona: str, _s: str | None = None) -> dict:
    from kernel.checks import store as cstore

    return {"enabled": cstore.enable(project, GNOMON_CHECK, person=person, persona=persona, every="1d")}


DOERS: dict[str, Callable[[Factory, Project, str, str, str | None], dict[str, Any]]] = {
    "insights_review": _do_insights, "ai_tools": _do_ai_tools, "posture": _do_posture, "outputs": _do_outputs,
    "destinations": _do_destinations, "agent_observability": _do_agentobs, "gnomon_audits": _do_gnomon}
# kernel/project_setup.py's checklist does these too, whichever of the two was imported first.
__import__("kernel.project_setup", fromlist=["DOERS"]).DOERS.update(DOERS)
