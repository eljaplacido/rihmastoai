"""More of the write sweep's resolvers (tools/write_sweep.py, FR-SWP1): epics accepted and linked, related projects,
a suggestion dismissed everywhere, incidents by cause, detected integrations, a model endpoint and a folder no
project claims. Each reads the record its operation acts on the way its own view or Ask Rihma answer reads it, and
returns the project (None: Rihmasto-wide) and the arguments; with none it raises NotPressed("nothing").
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_args import NotPressed, _inside_copy
from write_sweep_records import _any as _first_found

Found = tuple[Any, dict[str, Any]]
REASON = "the write sweep"


def _any(factory: Any, read: Callable[[Any], dict[str, Any] | None], what: str, *, folder: bool = False) -> Found:
    """The first project whose record ``read`` finds; a project whose folder is outside the copy is not read."""
    if not folder:
        return _first_found(factory, read, what)
    return _first_found(factory, lambda p: read(p) if _inside_copy(p) else None, what)


# -- epics: accepted, reopened, a project's own epic linked (FR-S2-AC-4..6) ---------------------------------

def epic_to_accept(f: Any) -> Found:
    from kernel import epics

    def read(p: Any) -> dict[str, Any] | None:
        rows = [e for e in epics.epics(p) if e.get("state") != "accepted"]
        return {"epic": rows[0]["id"], "reason": REASON} if rows else None
    return _any(f, read, "an epic not yet accepted")


def epic_to_reopen(f: Any) -> Found:
    from kernel import epics

    def read(p: Any) -> dict[str, Any] | None:
        rows = [e for e in epics.epics(p) if e.get("state") == "accepted"]
        return {"epic": rows[0]["id"], "reason": REASON} if rows else None
    return _any(f, read, "an accepted epic")


def own_epic(f: Any) -> Found:
    from kernel import epics_own

    def read(p: Any) -> dict[str, Any] | None:
        linked = epics_own.links(p)
        rows = [e for e in epics_own.own(p).get("epics") or [] if e.get("code") and e["code"] not in linked]
        return {"code": rows[0]["code"]} if rows else None
    return _any(f, read, "a project's own epic from its scan, not yet linked")


# -- related projects, one watch (FR-AUM1) ------------------------------------------------------------------

def _group(f: Any, member: int) -> Found:
    from kernel import project_groups

    for g in project_groups.related(f):
        if project_groups.state(f, g) == "offered" and len(g["projects"]) > member:
            return f.project(g["projects"][member]), {"group": g["key"]}
    raise NotPressed("nothing", "a group of related projects offered")


def group_join(f: Any) -> Found:
    return _group(f, 0)


def group_dismiss(f: Any) -> Found:
    return _group(f, 1)     # another member than the one joined


# -- Rihma's suggestion dismissed everywhere (FR-FIX1) ------------------------------------------------------

def fix_to_dismiss(f: Any) -> Found:
    from kernel import fixes_hub

    rows = [r for r in fixes_hub.suggest(f) if r.get("dismiss") and r.get("projects")]
    if not rows:
        raise NotPressed("nothing", "a suggestion of Rihma's that can be dismissed")
    return None, {"fixes": [rows[0]["id"]], "projects": list(rows[0]["projects"])}


# -- incidents resolved by cause (FR-HEAL1-AC-14) -----------------------------------------------------------

def cause_group(f: Any) -> Found:
    from kernel import incident_causes

    rows = incident_causes.groups(f)
    if not rows:
        raise NotPressed("nothing", "open incidents of one cause")
    return None, {"group": rows[0]["id"], "note": REASON, "anyway": True}


# -- what the code connects to that its plan does not declare (FR-ITD1-AC-9) --------------------------------

def _detected(f: Any, *, declarable: bool) -> Found:
    from kernel import integration_detect

    def read(p: Any) -> dict[str, Any] | None:
        rows = [i for i in integration_detect.compare(p)["detected_not_declared"]
                if i.get("declarable") or not declarable]
        if not rows:
            return None
        return {"item": rows[0]["key"], "reason": REASON}
    return _any(f, read, "an integration the code shows and its plan does not declare", folder=True)


def detected_declare(f: Any) -> Found:
    return _detected(f, declarable=True)


def detected_dismiss(f: Any) -> Found:
    return _detected(f, declarable=False)


# -- Models setup: a role's endpoint written again as it is (FR-MDL1) ---------------------------------------

def model_endpoint(f: Any) -> Found:
    from kernel import lanes
    from kernel.model_diagnose import base_of

    routing = lanes.read_routing() or {}
    for role, spec in sorted((routing.get("roles") or {}).items()):
        ep = (routing.get("endpoints") or {}).get((spec or {}).get("endpoint")) or {}
        base, model = base_of(str(ep.get("url") or "")), (spec or {}).get("model")
        if base and model:
            return None, {"role": role, "base_url": base, "model": model, "private": bool(ep.get("private")),
                          **({"key_env": ep["api_key_env"]} if ep.get("api_key_env") else {})}
    raise NotPressed("nothing", "a model role with its endpoint set")


# -- a folder no project claims (FR-PRT1-AC-4) --------------------------------------------------------------

def unclaimed_folder(f: Any) -> Found:
    """Read with the copy's home as the user's own, so no folder of this machine's user is read."""
    from kernel import unclaimed_folders

    home = Path(f.home)
    rows = unclaimed_folders.candidates(f, home=home, appdata=home).get("folders") or []
    if not rows:
        raise NotPressed("nothing", "a folder where work happened that no project claims")
    return None, {"path": rows[0]["path"], "reason": REASON}


MORE: dict[str, Callable[[Any], Found]] = {
    "accept_epic": epic_to_accept, "reopen_epic": epic_to_reopen, "link_own_epic": own_epic,
    "join_project_group": group_join, "dismiss_project_group": group_dismiss, "dismiss_fixes": fix_to_dismiss,
    "resolve_cause_incidents": cause_group, "declare_detected_integration": detected_declare,
    "dismiss_detected_integration": detected_dismiss, "fix_model_endpoint": model_endpoint,
    "dismiss_folder": unclaimed_folder,
}
