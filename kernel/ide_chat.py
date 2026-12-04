"""Ask Rihma to connect a coding agent to Rihmasto, and it is done for you on your confirmation (FR-IDE2); and the
repositories and folders a project is made of (FR-PRT1).

"connect Claude Code here", "set up the MCP for Cursor", "my Claude session doesn't see Rihmasto": the answer says
what will be done in which folder and proposes it; the person confirms, signed, and the cockpit's route runs
kernel/ide_connect.py. A question about how it works without asking for it ("what is MCP?") is not this one.
"add C:\\dev\\vault-mcp as a part of this project" proposes a part (kernel/project_parts.py); "where did work happen
this week?" answers part by part.
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "ide_connect": ("Connect your coding agent to Rihmasto", "POST", "/api/projects/{pid}/ide/connect", ("tool",),
                    ("tool", "folder"), "ide_connect"),
    "add_part": ("Add a folder as a part of this project", "POST", "/api/projects/{pid}/parts", ("path",),
                 ("path", "label"), "parts"),     # the repositories and folders a project is made of (FR-PRT1)
}
_PATH = re.compile(r"([A-Za-z]:[\\/][^\s\"']+|~?/[^\s\"']+)")
_PART = re.compile(r"\bparts?\b.{0,30}\b(of|in|to)\b.{0,20}\b(this |the )?(project|product)\b|\bbelongs? to "
                   r"(this|the) (project|product)\b|\bpart of (this|the) (project|product)\b", re.I)
_WHERE = re.compile(r"\b(where|which (repo|repository|folder|part)s?)\b.{0,40}\b(work|changed|commits?|"
                    r"happen\w*|active)\b|\bwhat changed across\b|\b(list|show)\b.{0,15}\bparts\b", re.I)
_DO = re.compile(r"\b(connect|hook ?up|set ?up|setup|install|configure|add|wire|link|enable|kytke|asenna|yhdistä|"
                 r"liitä)\b", re.I)
_MCP = re.compile(r"\bmcp\b|\bsession[- ]start hook\b|\bdoesn'?t see rihma|\bnot (see|reach)\w* rihma|"
                  r"\b(claude|cursor)\b.{0,40}\b(rihma\w*|channel)\b|\brihma\w*\b.{0,40}\b(claude|cursor)\b", re.I)
_TOOL = (("cursor", re.compile(r"\bcursor\b", re.I)), ("claude", re.compile(r"\bclaude\b", re.I)))
_ASKING_WHAT = re.compile(r"^\W*(what|why) (is|are|does)\b", re.I)
# A coding agent named with a verb of connecting ("connect Claude Code to this project", "kytke Claude Code"), or a
# complaint that it does not see Rihmasto, is a request too; asking it something, handing work off to it or using it
# as the model is another area's.
_CONNECT = re.compile(
    r"\b(connect|hook ?up|set ?up|setup|configure|wire( up)?|link|kytke|yhdistä|liitä)\w*\s+(up\s+)?"
    r"((my|the|our|your|this)\s+)?(claude( code)?|cursor)\b(\s+(ide|editor|agent|app))?"
    r"(?=\s*$|\s*[,.!?:;]|\s+(and|to|for|with|in|into|here|on|this|now|please|so|tähän|tänne|projekti\w*|hooks?|"
    r"mcp|connection|integration)\b)", re.I)   # the agent is what is connected, not "set up a Claude review"
_COMPLAINT = re.compile(r"\b(does ?n[o']?t|do not|don'?t|can ?not|can'?t|never)\s+(see|reach|find|know)\w*\b.{0,20}"
                        r"\brihma", re.I)
# Only a coding agent in the IDE is connected here: a deployed, cloud or chat agent that cannot reach Rihmasto is the
# connections' and the asks' (FR-XAG1), never a Claude Code connection.
_WHO_COMPLAINS = re.compile(r"\b(claude|cursor|ide|mcp|coding agents?)\b", re.I)
_NOT_THE_IDE = re.compile(r"\b(deployed|cloud|remote|telegram|teams|slack|production|hosted|server)\b(\s+\w+)?"
                          r"\s+(agents?|bots?|sessions?|assistants?)\b", re.I)
_OTHER_AREA = re.compile(r"\b(hand ?off|handoff|delegate|consult|model|ask (claude|cursor)|opus|sonnet|haiku|"
                         r"review\w*|automat\w*|nightly|schedul\w*|every (day|night|week|hour))\b", re.I)


def asks(question: str) -> bool:
    """Whether the words ask for a coding agent to be connected to Rihmasto (a question about what MCP is is not)."""
    q = str(question or "")
    if _ASKING_WHAT.search(q) or _NOT_THE_IDE.search(q):
        return False
    if _MCP.search(q) and _DO.search(q):
        return True
    if _COMPLAINT.search(q) and _WHO_COMPLAINS.search(q):
        return True
    return bool(_CONNECT.search(q) and not _OTHER_AREA.search(q))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict | None:
    if project is not None and (_PART.search(question) or _WHERE.search(question)):
        return _parts(factory, question, project, persona)
    if not asks(question):
        return None
    project = _named(factory, question) or project
    if project is None:
        return _which(factory, question)
    from kernel import assistant_ops
    from kernel.ide_connect import folder_of

    tool = next((name for name, rx in _TOOL if rx.search(question)), "claude")
    folder = folder_of(project)
    words = {"claude": "Claude Code", "cursor": "Cursor"}[tool]
    if folder is None:
        return _out(f"{project.meta.get('title') or project.pid} has no folder on this machine that I can connect "
                    f"{words} in. Name it in Work on it from your IDE, or run `rihmasto ide {project.pid} --connect "
                    f"{tool} --folder <your folder>`.", project)
    does = (f"In {folder} I will add Rihmasto's MCP server to Claude Code at its local scope (your own settings, not "
            "the repository's .mcp.json) and a session-start hook in .claude/settings.local.json, which git ignores. "
            "Every new Claude Code session there then starts knowing the contract, what waits on a decision and the "
            "questions asked of it, and can answer in the agent channel. Your other hooks and settings stay."
            if tool == "claude" else
            "I will add Rihmasto's MCP server to your own Cursor settings (~/.cursor/mcp.json); restart Cursor after.")
    p = assistant_ops.proposal(factory, "ide_connect", {"project": project.pid, "tool": tool}, persona=persona,
                               project=project)
    return _out(does + " Confirm below and it is done in your name.", project, propose=[p] if p else [])


def _named(factory: Any, question: str) -> Any:
    """The one project the words name by its title, else None."""
    from kernel.graph_assist import projects_in

    named = projects_in(factory, re.sub(r"\brihma\w*", " ", question, flags=re.I))   # Rihmasto is the other end
    return named[0] if len(named) == 1 else None


def _which(factory: Any, question: str) -> dict:
    """No project open and none named: which project's folder, each one a click away."""
    tool = next((name for name, rx in _TOOL if rx.search(question)), "claude")
    words = {"claude": "Claude Code", "cursor": "Cursor"}[tool]
    rows = [p for p in factory.projects() if not p.pid.startswith("_") and p.meta.get("title")][:6]
    said = (f"{words} connects in one project's folder at a time. Which one? Say \"connect {words} to <project>\" "
            "or open it and ask again: " + ", ".join(str(p.meta["title"]) for p in rows) + "." if rows else
            f"{words} connects in a project's folder: add or adopt the project first, then say \"connect {words} "
            "to <project>\".")
    return {"answer": said, "navigate": {"route": "#/projects", "control": "ide_connect"},
            "propose": [{"action": "open", "args": {"route": f"#/p/{p.pid}/overview"}, "why": f"Open {p.meta['title']}",
                         "project": p.pid} for p in rows[:4]],
            "dropped": [], "sources": [], "by": "map", "matches": ["ide_connect"]}


def _parts(factory: Any, question: str, project: Any, persona: str) -> dict:
    """A folder added as a part of the project on confirmation, or where work happened across its parts (FR-PRT1)."""
    from kernel import assistant_ops, project_parts

    named = _PATH.search(question)
    if named and _PART.search(question):
        path = named.group(1).rstrip(".,;)")
        p = assistant_ops.proposal(factory, "add_part", {"project": project.pid, "path": path}, persona=persona,
                                   project=project)
        return _out(f"{path} becomes a part of {project.meta.get('title') or project.pid}: Rihmasto reads its commits "
                    "or its newest files where they are, beside the project's main source, and copies nothing. "
                    "Confirm below.", project, propose=[p] if p else [], control="parts")
    said = project_parts.summary(project)
    return _out(("Where work happened in the last week, part by part:\n" + said) if said else
                "This project has only its main source. Add another repository or folder it is made of with "
                "\"add C:\\path\\to\\folder as a part of this project\".", project, control="parts")


def _out(text: str, project: Any, propose: list | None = None, control: str = "ide_connect") -> dict:
    return {"answer": text, "navigate": {"route": f"#/p/{project.pid}/overview", "control": control},
            "propose": propose or [], "dropped": [], "sources": [], "by": "map", "matches": [control]}


__all__ = ["OPS", "answer", "asks"]
