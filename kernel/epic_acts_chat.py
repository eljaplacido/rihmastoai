"""Ask Rihma's acts on epics beyond create and link (FR-S2-AC-4..6), by rule, read from the records.

kernel/epic_chat.py asks these first:

- "accept E-2" ("accept E-2 with gaps because ..."): the epic's criteria counted (verified, claimed, failing, not
  measured); a proposal (``act`` accept_epic) the person confirms, signed, when it may be accepted; with a gap and
  no reason, what is missing and how to accept it anyway; only to a product owner or business owner;
- "reopen E-2": a proposal (``act`` reopen_epic);
- "link the own epic CHECKOUT to E-1", "bring in the own epic CHECKOUT": a proposal (``act`` link_own_epic), with
  the own epic's file and line;
- "is work under epics enforced?", "enforce epic links", "set epic links to advise because ...": the epic_links
  convention's level, where it comes from and what it finds; a change is the same signed ``structure_set`` the
  Alignment's Rihmasto's structure makes, previewed first.

An E-number that is not one of the project's epics, or a question that names an Inbox card (C-0002) or an embed
(embed requests are E-001 too), is left to the answerers that decide cards; "suggest epic links" is the suggested
links' (kernel/roles_chat.py). It writes nothing; the route behind each proposal checks everything again.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import epics as kepics
from kernel import epics_accept, epics_own

ACCEPT = re.compile(r"\b(?:accept|sign off(?: on)?)\b.{0,40}?\b(E-\d{1,6})\b", re.I)
REOPEN = re.compile(r"\breopen\b.{0,40}?\b(E-\d{1,6})\b", re.I)
OWN_LINK = re.compile(r"\bown epic\s+[\"'“]?([A-Za-z0-9][\w:.-]{0,80})[\"'”]?(?:.*?\b(?:to|under|into|with)\b\s*"
                      r"(E-\d{1,6})\b)?", re.I)
OWN_ACT = re.compile(r"\b(?:link|put|attach|connect|bring|import|adopt)\b", re.I)
LINKS = re.compile(r"\bepic[ _-]links?\b|\bwork (?:belongs|sits) (?:to|under) an? epic\b|\bwork under epics\b", re.I)
NOT_EPIC = re.compile(r"\bC-\d{1,6}\b|\bembed", re.I)   # an Inbox card or an embed request (E-001) named


def _out(text: str, pid: str, *, propose: list[dict[str, Any]] | None = None, control: str = "epics",
         steps: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": f"#/p/{pid}/board", "control": control}, "steps": steps or [],
            "propose": propose or [], "dropped": [], "sources": [], "by": "map", "matches": ["epics"]}


def _reason(question: str) -> str:
    from kernel.enforcement_chat import reason_of

    return reason_of(question)


def _counted(c: dict[str, Any]) -> str:
    parts = [f"{c['counts'][s]} {s.replace('_', ' ')}" for s in epics_accept.STATES if c["counts"][s]]
    return ", ".join(parts) or "no criterion yet"


def _epic(project: Any, eid: str) -> dict[str, Any] | None:
    return next((e for e in kepics.epics(project) if e["id"] == eid.upper()), None)


def accept(factory: Any, project: Any, question: str, persona: str, eid: str) -> dict[str, Any]:
    from kernel.assistant_ops import proposal

    e = _epic(project, eid)
    if e is None:
        return _out(f"There is no epic {eid.upper()} in this project.", project.pid)
    if persona not in epics_accept.ACCEPTERS:
        return _out(f"A product owner or business owner accepts {e['id']}, not a {persona.replace('_', ' ')}: switch "
                    "persona in the person chip if you hold one, or ask them.", project.pid, control="epic_accept")
    if e.get("state") == "accepted":
        return _out(f"{e['id']} is already accepted. Say \"reopen {e['id']}\" to take it back.", project.pid)
    c = epics_accept.criteria(project, e)
    why = _reason(question)
    gaps = bool(c["gaps"]) or not c["measured"]
    if gaps and not why:
        return _out(f"{e['id']} {e['title']} has {_counted(c)}: " + (f"{', '.join(c['gaps'][:6])} failing or not "
                    "measured" if c["gaps"] else "nothing measured yet") + ". It can be accepted with gaps when you "
                    f"say why, for example: accept {e['id']} with gaps because the warehouse signed it off.",
                    project.pid, control="epic_accept",
                    steps=[{"text": "Open the Board's Epics to see each criterion's state (Take me there opens it).",
                            "action": "navigate"}])
    made = proposal(factory, "accept_epic", {"epic": e["id"], **({"reason": why} if why else {})}, persona=persona,
                    project=project, summary=f"Accept {e['id']}" + (" with gaps" if gaps else ""))
    return _out(f"Confirm to accept {e['id']} {e['title']} ({_counted(c)})" + (f", with gaps: {why}" if gaps else "")
                + ": signed with your name and recorded.", project.pid, propose=[made] if made else [],
                control="epic_accept")


def reopen(factory: Any, project: Any, question: str, persona: str, eid: str) -> dict[str, Any]:
    from kernel.assistant_ops import proposal

    e = _epic(project, eid)
    if e is None or e.get("state") != "accepted":
        return _out(f"{eid.upper()} is not an accepted epic of this project, so there is nothing to reopen.",
                    project.pid)
    if persona not in epics_accept.ACCEPTERS:
        return _out("A product owner or business owner reopens an epic.", project.pid, control="epic_accept")
    why = _reason(question)
    made = proposal(factory, "reopen_epic", {"epic": e["id"], **({"reason": why} if why else {})}, persona=persona,
                    project=project, summary=f"Reopen {e['id']}")
    return _out(f"Confirm to reopen {e['id']}: its acceptance stays in its history.", project.pid,
                propose=[made] if made else [], control="epic_accept")


def own_link(factory: Any, project: Any, persona: str, code: str, eid: str | None) -> dict[str, Any]:
    from kernel.assistant_ops import proposal

    found = epics_own.own(project)
    e = next((x for x in found["epics"] if x["code"].lower() == code.lower()), None)
    if e is None:
        names = ", ".join(x["code"] for x in found["epics"][:8]) or "none"
        return _out(f"This project's own files have no epic {code} (its own epics: {names})." + (
            "" if found["scanned"] else " It was never scanned: Scan this project reads them."), project.pid,
            control="epic_own_link")
    if persona not in kepics.DECIDERS:
        return _out("A business owner or product owner links a project's own epic.", project.pid,
                    control="epic_own_link")
    where = f"{e['path']}:{e['line']}" if e.get("path") and e.get("line") else str(e.get("path") or "its items")
    args = {"code": e["code"], **({"epic": eid.upper()} if eid else {})}
    made = proposal(factory, "link_own_epic", args, persona=persona, project=project,
                    summary=(f"Link the own epic {e['code']} to {eid.upper()}" if eid
                             else f"Bring in the own epic {e['code']}"))
    said = (f"link the own epic {e['code']} ({where}) to {eid.upper()}" if eid else
            f"bring in the own epic {e['code']} ({where}) as an epic of the canon, carrying its source")
    return _out(f"Confirm to {said}: signed with your name, recorded as epic_linked.", project.pid,
                propose=[made] if made else [], control="epic_own_link")


def links_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    """The epic_links convention: its level and what it finds; a level said is proposed, previewed first."""
    from kernel import structure_chat as sc
    from kernel import structure_policy as sp

    low = " ".join(question.lower().split())
    row = sp.row(factory, project, "epic_links")
    found = epics_own.findings(project)
    where = {"project": "this project's own", "platform": "all projects'", "default": "Rihmasto's default"}
    text = (f"Work belongs to an epic is {sp.LEVEL_WORD[row['level']]} here ({where[row['scope']]}): "
            f"{len(found)} open" + (": " + "; ".join(f["title"] for f in found[:4]) if found else "") + ".")
    level = sc._level(sc.REASON.sub("", low))
    if level is None or low.startswith(sc.ASKING):
        return _out(text + " Say \"enforce epic links\" or \"set epic links to advise because ...\" to change it.",
                    project.pid, steps=[{"text": "Put the work under epics on the Board's Epics, or link the "
                                                 "project's own epics (Take me there opens it).",
                                         "action": "navigate"}])
    platform = any(w in low for w in sc.PLATFORM)
    scope = None if platform else project
    seen = sp.preview(factory, scope, {"epic_links": level}, kind=sp.kind_of(project))
    if persona not in sp.SETTERS:
        return _out(" ".join(seen["lines"]) + " A business owner, product owner, developer or IT sets it.", project.pid)
    reason = _reason(question) or f"asked in Ask Rihma: {question.strip()[:240]}"
    pid = None if platform else project.pid
    prop = {"action": "structure_set", "why": " ".join(seen["lines"]), "persona": persona, "project": pid,
            "args": {"project": pid, "levels": {"epic_links": level}, "reason": reason,
                     **({"kind": sp.kind_of(project)} if platform else {})}}
    return _out(" ".join(seen["lines"]) + f" Confirm it, signed with your name; the reason recorded: {reason}.",
                project.pid, propose=[prop])


def _named(project: Any, question: str, rule: re.Pattern[str]) -> str | None:
    """The epic the question names, when it is one of this project's: an embed request (E-001) or an Inbox card
    named with one ("accept C-0002 [embed E-001] ...") is left to the answerers that decide cards."""
    m = rule.search(question)
    if m is None or NOT_EPIC.search(question) or _epic(project, m.group(1)) is None:
        return None
    return m.group(1)


def answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    """An act on an epic the question asks for, or None."""
    from kernel.roles_chat import LINKS as SUGGEST  # "suggest epic links" is the suggestions' (FR-ROL1)

    eid = _named(project, question, REOPEN)
    if eid:
        return reopen(factory, project, question, persona, eid)
    eid = _named(project, question, ACCEPT)
    if eid:
        return accept(factory, project, question, persona, eid)
    m = OWN_LINK.search(question)
    if m and OWN_ACT.search(question):
        return own_link(factory, project, persona, m.group(1), m.group(2))
    if LINKS.search(question) and not SUGGEST.search(question):
        return links_answer(factory, project, question, persona)
    return None


def first(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Before the answerers that decide cards by their words ("accept ..."): an act on an epic named E-n, or on the
    project's own epic, on an open project."""
    if project is None or project.pid.startswith("_"):
        return None
    return answer(factory, project, question, persona)


__all__ = ["answer", "first"]
