"""Ask Rihma on where a project lives and which project a folder is (FR-WHR1-AC-7): "which project is
C:/work/orders?", "what project owns /srv/app?", "which machines run its CI?", "where are its folders?",
"show where it lives".

By rule from kernel/where_view.py, the same reader as the "Where it lives" card and the MCP tool
``rihma_which_project``. A folder's project is found through the folder index, the most specific folder first; a
folder no project claims says so with the step (add it as a part, or adopt it). Anything it cannot see is said with
the step that makes it visible. Its narrow words leave "where does it live?" and "where does it deploy?" to their own
answers (kernel/machine_copy_chat.py, kernel/ask_state.py), and "which project does <folder> belong to?" to the
folders no project claims (kernel/unclaimed_chat.py).
"""

from __future__ import annotations

import re
from typing import Any

from kernel import where_view

PATH = r"(?P<path>(?:~[\\/]|/|[A-Za-z]:[\\/])[^\s?\"']*)"
WHICH = re.compile(rf"\b(?:which|what) project (?:is|owns|claims) {PATH}(?![^?]*\bbelong)", re.I)
PANEL = re.compile(r"\b(?:which machines? runs? (?:its|the) ci|where are (?:its|the project's) folders|"
                   r"(?:show|open) where it lives|where it lives panel|what can(?:'t|not) you see of (?:it|this "
                   r"project))\b", re.I)


def asks(question: str) -> bool:
    q = question or ""
    return bool(WHICH.search(q) or PANEL.search(q))


def _which(factory: Any, folder: str, persona: str) -> dict[str, Any]:
    got = where_view.which(factory, folder.rstrip(".,;:"), persona)
    if got.get("pid"):
        how = "is that folder" if got["match"] == "same" else "has that folder inside its folder " + got["matched"]
        return _out(f"{got['folder']} belongs to {got['title']} ({got['pid']}): the project {how} ({got['label']}, "
                    f"{got['role']}).", {"route": got["route"], "control": "where_lives"}, which=got)
    if got.get("refused"):
        return _out(f"I may not read that folder: {got['why']}. Allow its root in Settings first.",
                    {"route": "#/settings", "control": None}, which=got)
    step = got.get("step") or {}
    return _out(f"No project claims {got.get('folder') or folder}. {step.get('label') or 'Adopt it as a project'}.",
                {"route": step.get("route") or "#/projects", "control": step.get("control")}, which=got)


def _runner(r: dict[str, Any]) -> str:
    return "hosted" if r.get("hosted") else (r.get("machine") or "a self-hosted runner not placed")


def _ci_said(rows: list[dict[str, Any]]) -> str:
    """Each CI's runners and where they run, or that none was read."""
    said = [f"{c['label']}: " + (", ".join(_runner(r) for r in c["runners"]) or "no runner named") for c in rows]
    return "; ".join(said) or "no CI workflow read"


def _panel(project: Any) -> dict[str, Any]:
    v = where_view.view(project)
    nav = {"route": f"#/p/{project.pid}/overview", "control": "where_lives"}
    if not v.get("measured"):
        return _out(f"Where it lives could not be read: {v['why']}.", nav, where=v)
    folders = "; ".join(f"{f['label']} at {f['path']} ({f['where']})" for f in v["folders"]) or "no folder recorded"
    deploy = ", ".join(d["label"] or d["file"] or "a target" for d in v["deploy"]) or "no deploy target read"
    cannot = "; ".join(v["cannot_see"]) or "nothing"
    fix = v["fixes"][0] if v["fixes"] else None
    text = (f"{v['said']} Folders: {folders}. CI: {_ci_said(v['ci'])}. Deploy: {deploy}. Cannot see: {cannot}."
            + (f" Next: {fix['label']}." if fix else ""))
    if fix:
        nav = {"route": fix["route"], "control": fix["control"]}
    return _out(text, nav, where=v)


def _out(text: str, nav: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"answer": text, "navigate": nav, "propose": [], "dropped": [], "sources": [], "by": "rule",
            "matches": ["where_lives"], **more}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel.learn import FACTORY_PID

    q = question or ""
    m = WHICH.search(q)
    if m and factory is not None:
        return _which(factory, m.group("path"), persona)
    if PANEL.search(q) and project is not None and project.pid != FACTORY_PID:
        return _panel(project)
    return None
