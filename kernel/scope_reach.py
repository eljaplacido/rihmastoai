"""What a change for all projects would reach, and which projects keep their own (FR-TM3-AC-10).

Settings set for the whole home (kernel/scope_table.py ``home`` scope) reach every project that inherits them; a
project with its own setting keeps it. Enforcement and structure have their own previews (kernel/enforcement_preview.py,
structure_policy.preview); this one covers the other home-scoped surfaces:

- ``modules``: a project with its own module set keeps it;
- ``itops``: a project with its own IT checks keeps them;
- ``runners``: a project with its own cell runner for a role keeps it for that role;
- ``roads``: a project on its own paved road keeps it;
- ``automations``: an automation for every project runs on each; a project's own automations stay beside it;
- ``models``: Models setup is one setting for this machine; a confidential project never uses a hosted model, so a
  hosted endpoint does not reach it.

Each project's standing is read from the same store its row in What applies where reads (kernel/scope_sources.py).
Archived projects and Rihmasto's own records are left out. Nothing is written: this is a preview.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

SURFACES = ("modules", "itops", "runners", "roads", "automations", "models")
Own = Callable[[Any, Any], "str | None"]     # why a project keeps its own value, or None when it inherits


def _modules(factory: Any, project: Any) -> str | None:
    from kernel import modules as km

    mine = km.project_set(project)
    return None if mine["inherited"] else f"it has its own module set ({mine['preset']})"


def _itops(factory: Any, project: Any) -> str | None:
    from kernel import itops

    return "it has its own IT checks" if itops.override(project) else None


def _runners(factory: Any, project: Any, items: list[dict[str, Any]] | None = None) -> str | None:
    from kernel.runners import ROLES, choice

    items = choice.choices(factory) if items is None else items
    own = [r for r in ROLES if choice.effective(factory, project.pid, r, items=items)["from"] == "project"]
    return f"it has its own runner for the {' and '.join(own)}" if own else None


def _roads(factory: Any, project: Any) -> str | None:
    road = project.meta.get("paved_road")
    return f"it is on its own paved road ({road})" if road else None


def _automations(factory: Any, project: Any) -> str | None:
    return None        # an automation for every project runs on each; its own stay beside it (said in ``note``)


def _models(factory: Any, project: Any) -> str | None:
    from kernel.confidential import confidential

    return ("it is confidential: only a model on this machine or your network answers for it, so a hosted endpoint "
            "does not reach it") if confidential(project) else None


OWN: dict[str, Own] = {"modules": _modules, "itops": _itops, "runners": _runners, "roads": _roads,
                       "automations": _automations, "models": _models}
LABEL = {"modules": "the modules in use", "itops": "the IT checks", "runners": "the cell runners",
         "roads": "the paved road", "automations": "an automation for every project", "models": "the AI models"}


def _note(factory: Any, project: Any, surface: str) -> str | None:
    if surface != "automations":
        return None
    from kernel import automations as ka

    mine = [a for a in ka.automations(factory) if (a.get("scope") or {}).get("kind") in ("project", "projects")
            and ka.in_scope(project, a.get("scope") or {})]
    return f"its own {len(mine)} automation(s) stay as they are" if mine else None


def _projects(factory: Any) -> list[Any]:
    from kernel.project_archive import is_archived

    out = []
    for p in factory.projects():
        try:
            if not str(p.pid).startswith("_") and not is_archived(p):
                out.append(p)
        except (OSError, ValueError, KeyError):
            continue
    return out


def reach(factory: Any, surface: str, value: Any = None) -> dict[str, Any]:
    """Which projects a change of ``surface`` for all projects would reach, and which keep their own; read only."""
    if surface not in OWN:
        raise ValueError(f"no preview for {surface!r}: one of {', '.join(SURFACES)}")
    reached, kept = [], []
    for p in _projects(factory):
        row = {"project": p.pid, "title": p.meta.get("title") or p.pid}
        try:
            why = OWN[surface](factory, p)
            note = _note(factory, p, surface)
        except (OSError, ValueError, KeyError) as exc:
            why, note = f"its own setting could not be read ({type(exc).__name__}): not measured", None
        if why:
            kept.append(row | {"why": why})
        else:
            reached.append(row | ({"note": note} if note else {}))
    what = f"{LABEL[surface]}" + (f" ({value})" if value not in (None, "") else "")
    said = (f"A change of {what} for all projects reaches {len(reached)} project(s)"
            + (f"; {len(kept)} keep their own: " + "; ".join(f"{k['title']} ({k['why']})" for k in kept)
               if kept else "; no project has its own") + ". Nothing is changed by this preview.")
    return {"surface": surface, "value": value, "scope": "platform", "reached": reached, "kept": kept,
            "said": said, "writes": False}


__all__ = ["SURFACES", "reach"]
