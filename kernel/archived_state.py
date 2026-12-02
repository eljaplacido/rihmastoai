"""An archived project says so first, everywhere it is read (FR-SWO1).

A sweep of a real home opened an archived project as live: the header said Ready with Advance and Pause, Start here
asked to assess it and said its health checks ran on their schedule (they do not: the scheduler goes through the
listed projects, kernel/store.py ``projects``, which leaves an archived one out), Scan answered 403, and Ask Rihma
answered "what should I do next here?" with steps it would refuse. Only a card far down the page said "Archived".

By rule, from the project's own ``archived`` record (kernel/project_archive.py):

- ``state``: who archived it, when, why, and the projects the reason names that now hold its work (a listed project
  whose title the reason says, longest first), with the one thing a person can do: restore it;
- ``answer``: Ask Rihma on an archived project, asked how it stands, what to do next, or whether and why it is
  archived, says that first, with Take me there to Projects, Archived (Restore), or to the project that holds it.

Reading only.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.text_clean import clean

# How it stands, what to do next, or a write it would refuse. A reading question ("where is its spec?", "why does
# it fail?") is answered as on any project: reading an archived project is allowed.
ASKS = re.compile(r"(?i)\b(archiv\w*|arkist\w*|status|state|tilanne|next|now|what (should|do|can) i|scan|run|advance|"
                  r"start|seuraava|healthy|incidents?|how is it going|at risk|terve|kunnossa)\b")   # SW-health-2


def holders(project: Any, reason: str) -> list[dict[str, Any]]:
    """The listed projects the reason names by title (whole words), longest title first."""
    said = " " + " ".join(re.findall(r"[\w-]+", reason.lower())) + " "
    out = []
    for p in project.factory.projects():
        title = str(p.meta.get("title") or "").strip()
        words = " ".join(re.findall(r"[\w-]+", title.lower()))
        if p.pid != project.pid and len(words) > 2 and f" {words} " in said:
            out.append({"id": p.pid, "title": title, "route": f"#/p/{p.pid}/overview"})
    return sorted(out, key=lambda r: -len(r["title"]))[:3]


def state(project: Any) -> dict[str, Any] | None:
    """Who archived the project, when and why, where its work is now, and its line; None when it is not archived."""
    got = project.meta.get("archived")
    if not isinstance(got, dict):
        return None
    reason = clean(str(got.get("reason") or "")).strip()   # SW-projects-1: "\v" said, never a vertical tab
    held = holders(project, reason) if reason else []
    title = project.meta.get("title") or project.pid
    line = (f"{title} is archived: {got.get('by') or 'a person'} archived it on {str(got.get('at') or '')[:10]}"
            + (f" ({reason.rstrip('.')})" if reason else "") + ". It is read-only: nothing runs on it, its checks do "
            "not run and no change is taken until a person restores it (Projects, Archived, Restore)."
            + (" Its work is now in " + " and ".join(h["title"] for h in held) + "." if held else ""))
    return {"by": got.get("by"), "persona": got.get("persona"), "at": got.get("at"), "reason": reason,
            "holders": held, "line": line, "restore": {"route": "#/projects", "control": "restore_project"}}


def step(project: Any) -> dict[str, Any] | None:
    """The Board briefing's next step on an archived project: restoring it, never a task it would refuse."""
    st = state(project)
    if st is None:
        return None
    return {"title": "Restore it (Projects, Archived)", "why": st["line"], "task": None,
            "action": {"label": "Open Projects, Archived", **st["restore"]}, "from": "archived"}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Asked about an archived project's state or next step: that it is archived, first; else None."""
    if project is None or not ASKS.search(question or ""):
        return None
    st = state(project)
    if st is None:
        return None
    go = st["holders"][0] if st["holders"] and not re.search(r"(?i)\b(restore|unarchive|palauta)\b", question) \
        else None
    nav = {"route": go["route"], "control": None} if go else st["restore"]
    return {"answer": st["line"] + (f" Take me there opens {go['title']}." if go else " Take me there opens Projects, "
                                    "Archived, where Restore brings it back."),
            "navigate": nav, "propose": [], "dropped": [], "sources": [project.pid], "by": "rule",
            "matches": ["restore_project"]}


__all__ = ["answer", "holders", "state", "step"]
