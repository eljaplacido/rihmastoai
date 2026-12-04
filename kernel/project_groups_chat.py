"""Ask Rihma about related projects (FR-AUM1, kernel/project_groups.py): "which projects are related?", "which belong
together?", "keep the suite parts in sync", "group related projects".

By rule, from the records: each group Rihma finds (one GitHub repository, one parent folder, one shared tag), with
its basis and its members, and for a group not set up yet the next step: one nightly watch for its parts, proposed
as ``apply_fixes`` for its fix (signed once, every member tagged, one automation scoped to the tag). A group set up
says which automation watches it; with none found it says how a group is found and how to make one (tag two
projects alike). Nothing is written until a person confirms.

``OPS`` adds the two operations a group's fix runs on each project: joining it, and dismissing it there.
"""

from __future__ import annotations

import re
from typing import Any

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "join_project_group": ("Join the related projects' shared watch", "POST", "/api/projects/{pid}/groups/join",
                           ("group",), ("group",), "project_group_join"),
    "dismiss_project_group": ("Do not suggest this group of related projects here", "POST",
                              "/api/projects/{pid}/groups/dismiss", ("group",), ("group",), "project_group_dismiss"),
}
ASKS = re.compile(r"\b(which|what) projects? (are|is|belong) (related|together|alike|connected)|related projects?|"
                  r"belong together|keep (the )?.{0,40}parts? (in sync|together)|group (the |my )?(related )?projects|"
                  r"projects? (that|which) (belong|go) together|parts of one (repository|repo|project)|"
                  r"mitkä projektit kuuluvat yhteen", re.I)


def _names(factory: Any, pids: list[str]) -> str:
    out = []
    for pid in pids[:6]:
        try:
            out.append(str(factory.project(pid).meta.get("title") or pid))
        except KeyError:
            out.append(pid)
    return ", ".join(out) + (f" and {len(pids) - 6} more" if len(pids) > 6 else "")


def _named(groups: list[dict[str, Any]], question: str) -> list[dict[str, Any]]:
    """The groups the question names by their label, else every group."""
    low = question.lower()
    hit = [g for g in groups if g["label"].lower() in low or g["key"] in low]
    return hit or groups


def _line(factory: Any, g: dict[str, Any]) -> str:
    from kernel import project_groups as pg

    a = pg.automation_of(factory, g)
    st = pg.state(factory, g)
    now = (f"set up: {a['id']} watches every project tagged {g['tag']}" if st == "set_up" and a else
           "dismissed on every part" if st == "dismissed" else "not watched together yet")
    where = g["label"] if g["basis"] == "folder" else g["value"]      # a folder by its name, never its whole path
    return f"The {g['label']} parts ({pg.BASIS[g['basis']]}, {where}): {_names(factory, g['projects'])}; {now}."


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The related projects and the next step for them; None when the question is not this rule's."""
    q = str(question or "")
    if not ASKS.search(q):
        return None
    from kernel import assistant_ops
    from kernel import project_groups as pg

    groups = _named(pg.related(factory), q)
    if not groups:
        return _out("Rihma finds no related projects by rule: none share a GitHub repository, none sit under one "
                    "parent folder of their own, and no tag is shared by two of them. To keep projects together, "
                    "tag them alike (Automations, a project's tags): then Rihma suggests one watch for them.", [])
    offered = {f.id: f for f in pg.fixes(factory)}
    propose = []
    for g in groups[:3]:
        fix = offered.get(f"automations.group.{g['key']}")
        if fix is None:
            continue
        n = len(fix.projects)
        p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [fix.id], "projects": fix.projects,
                                                            "background": True}, persona=persona,
                                   summary=f"One nightly watch for the {n} {g['label']} parts, signed once")
        if p:
            propose.append(p)
    text = " ".join(_line(factory, g) for g in groups[:5])
    text += (" Confirm below: one nightly watch of new commits for the parts, scoped to their tag, signed once; each "
             "part is tagged and recorded." if propose else " Nothing more to set up for them.")
    return _out(text, propose)


def _out(text: str, propose: list[Any]) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": "#/automations", "control": "project_groups"}, "propose": propose,
            "dropped": [], "sources": [], "by": "rule", "matches": ["project_groups"]}


__all__ = ["ASKS", "OPS", "answer"]
