"""Ask Rihma about folders no project claims, by rule (FR-PRT1-AC-5).

"Which folders belong to no project?", "unclaimed folders", "what am I working on outside projects?" list the folders
where work happened lately that no project has as its folder or a part (kernel/unclaimed_folders.py), each with the
project it most likely belongs to and why. "Which project does C:\\dev\\tools belong to?" says the project that claims
it, or the guess. Each guess is proposed as the signed ``add_part`` of that project; a folder with no guess, or one
the person says is not a project, is proposed as ``dismiss_folder``. Folders are one list for the whole platform.
Nothing here writes: a proposal runs only when the person confirms it.
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "dismiss_folder": ("Not a project: stop asking about a folder", "POST", "/api/folders/unclaimed/dismiss",
                       ("path",), ("path", "reason"), "unclaimed_dismiss"),
}
ASK = re.compile(r"\bunclaimed\s+folders?\b|\bfolders?\b[^?.!]{0,40}\b(?:belong\w*\s+to\s+no|no\s+project|not\s+in\s+"
                 r"(?:a|any)\s+project|outside\s+(?:of\s+)?(?:any|my|the|our)?\s*projects?)|\bworking\s+on\s+outside\b|"
                 r"\boutside\s+(?:of\s+)?(?:my\s+|any\s+|the\s+)?projects?\b[^?.!]{0,20}\b(?:work|folder)|"
                 r"\bwhich\s+project\s+(?:does|is)\b[^?]{0,240}\bbelong", re.I)
_PATH = re.compile(r"([A-Za-z]:[\\/][^\s\"'?]+|~?/[^\s\"'?]+)")
NOT_A_PROJECT = re.compile(r"\bnot\s+a\s+project\b|\bdismiss\b|\bignore\b", re.I)
ROUTE = {"route": "#/projects", "control": "unclaimed_folder"}
SHOWN = 5


def asks(question: str) -> bool:
    return bool(ASK.search(str(question or "")))


def _prop(factory: Any, op: str, args: dict[str, Any], persona: str, summary: str, why: str) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    p = assistant_ops.proposal(factory, op, args, persona=persona, summary=summary)
    return [p | {"why": why}] if p else []


def _for(factory: Any, row: dict[str, Any], persona: str) -> list[dict[str, Any]]:
    g = row.get("guess")
    if g:
        return _prop(factory, "add_part", {"project": g["project"], "path": row["path"]}, persona,
                     f"Add {row['path']} as a part of {g['title']}", f"My guess: {g['basis']}")
    return _prop(factory, "dismiss_folder", {"path": row["path"], "reason": "not a project"}, persona,
                 f"{row['path']} is not a project", "No project points to it; stop asking about it")


def _line(row: dict[str, Any]) -> str:
    g = row.get("guess")
    guess = f"probably {g['title']} ({g['basis']})" if g else "no project points to it"
    return f"{row['path']} (last work {row['last_at']}): {guess}"


def _named(factory: Any, path: str, persona: str, question: str) -> dict[str, Any]:
    from kernel import project_origin
    from kernel import unclaimed_folders as uf
    from kernel.local_agents import _norm

    norm = _norm(path)
    owner = project_origin.project_of(factory, norm, index=project_origin.folder_index(factory, fresh=True))
    if owner is not None:
        title = factory.project(owner["pid"]).meta.get("title") or owner["pid"]
        how = "is its folder" if owner["match"] == "same" else f"is inside its {owner['label']} folder"
        return _out(f"{path} belongs to {title}: it {how}. Nothing to add.", [])
    index = project_origin.folder_index(factory)
    g = uf.guess(factory, norm, index, uf._origins(index))
    props = _for(factory, {"path": norm, "guess": g}, persona) if g and not NOT_A_PROJECT.search(question) else []
    props += _prop(factory, "dismiss_folder", {"path": norm, "reason": "not a project"}, persona,
                   f"{norm} is not a project", "Stop asking about it")
    said = (f"No project claims {path}. My guess: {g['title']}, because {g['basis']}." if g else
            f"No project claims {path}, and nothing points to one.")
    return _out(said + " Add it as a part of a project, adopt it as a new project (Projects › New project › An "
                "existing project), or say it is not a project. This list is one for the whole platform.", props)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The folders no project claims, or the project one belongs to; None when the words ask something else."""
    if not asks(question):
        return None
    named = _PATH.search(question)
    if named:
        return _named(factory, named.group(1).rstrip(".,;)"), persona, question)
    from kernel import unclaimed_folders as uf

    got = uf.candidates(factory)
    rows = got["folders"]
    if not rows:
        return _out(f"{got['said']} {got['how']}", [])
    props = [p for row in rows[:3] for p in _for(factory, row, persona)]
    more = f" And {len(rows) - SHOWN} more on Projects › Folders no project claims." if len(rows) > SHOWN else ""
    return _out(got["said"] + " " + "; ".join(_line(r) for r in rows[:SHOWN]) + "." + more +
                " Confirm a proposal below, signed, or open the card on Projects (Take me there) to choose another "
                "project, adopt one as a new project, or say it is not a project. This list is one for the whole "
                "platform.", props)


def _out(text: str, props: list[dict[str, Any]]) -> dict[str, Any]:
    return {"answer": text, "navigate": ROUTE, "propose": props, "dropped": [], "sources": [], "by": "rule",
            "matches": ["unclaimed_folder"], "scope": "platform"}


__all__ = ["OPS", "answer", "asks"]
