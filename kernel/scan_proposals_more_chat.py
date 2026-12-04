"""Ask Rihma for the rest of the scan's proposals sheet (FR-OBD1-AC-3): "bring back the dismissed cards", "not this
source: TASKS.md", "show only accepted cards".

Each rule reads the sheet's state (kernel/scan_proposals.py) and proposes what the sheet's own control does:

- **Restore**: lists what was dismissed (cards by their titles in the latest scan, sources by their file or session)
  and proposes ``restore_scan_proposal`` for all of them, or for the one named ("restore dismissed card: <title>",
  "bring back <exact title>");
- **Not this source**: finds the source among those the sheet proposes and proposes ``dismiss_scan_source``;
  an unknown one lists the sources it can dismiss;
- **the project's own records**: says whether they show without accepting and whose setting says so (the platform
  default or this project's own), and proposes ``set_scan_auto_own`` for the change asked, or the other way round
  when only asked. Already so, nothing is proposed.

Nothing is written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "dismiss_scan_source": ("Dismiss every card of a source the scan read", "POST",
                            "/api/projects/{pid}/scan/proposals", ("dismiss_source",), ("dismiss_source", "reason"),
                            "scan_proposals_source"),
    "set_scan_auto_own": ("Show the project's own records without accepting, or only accepted cards", "POST",
                          "/api/projects/{pid}/scan/proposals", (), ("auto_own",), "scan_proposals_auto"),
}
_VERB = r"(?:bring back|restore|un-?dismiss|undo (?:the )?not this)"
# The dismissed cards or sources of the scan, never another area's dismissed things (an automation's suggestion).
RESTORE = re.compile(rf"\b{_VERB}\b.{{0,40}}\b(?:dismissed (?:scan )?(?:cards?|sources?|proposals?)|not this|"
                     r"scan(?:'s)? proposals?|proposed cards?)\b"
                     r"[^:]*(?::\s*(?P<what>.+?))?\s*[.!?]?\s*$", re.I)
RESTORE_NAMED = re.compile(rf"^\s*{_VERB}\s*[:\-]?\s*(?P<what>.+?)\s*[.!?]?\s*$", re.I)
NOT_SOURCE = re.compile(r"^\s*not this source\s*[:\-]\s*(?P<what>.+?)\s*[.!?]?\s*$", re.I)
AUTO_OFF = re.compile(r"\bshow only (?:the )?accepted cards\b|\bonly accepted cards (?:show|on the board)\b", re.I)
AUTO_ON = re.compile(r"\bshow (?:its|the project'?s|the projects|my|our) own (?:records|cards|work)\b.{0,20}"
                     r"\bwithout accept\w*\b", re.I)
AUTO_ASK = re.compile(r"\bown (?:records|cards)\b.{0,30}\bwithout accept\w*\b|\bauto[_ -]own\b", re.I)


def _out(text: str, pid: str, propose: list[Any], control: str) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": f"#/p/{pid}/board", "control": control},
            "propose": [p for p in propose if p], "dropped": [], "sources": [], "by": "rule", "matches": [control]}


def _dismissed(project: Any, sheet: dict[str, Any]) -> list[dict[str, Any]]:
    """The cards dismissed one by one, with their titles in the latest scan (an id the scan no longer holds too)."""
    from kernel import project_scan

    by_id = {c.get("id"): c for c in (project_scan.latest(project) or {}).get("cards") or []}
    return [{"id": i, "code": (by_id.get(i) or {}).get("code"), "title": (by_id.get(i) or {}).get("title") or i}
            for i in sheet["dismissed_ids"]]


def _named(cards: list[dict[str, Any]], sources: list[str], what: str, loose: bool) -> dict[str, list[str]]:
    """The dismissed cards and sources the words name: by code or exact title (or, asked about the dismissed ones,
    the words of a title), and a source by its whole key."""
    from kernel.board_move_chat import candidates

    said = what.strip().strip("\"'“”").lower()
    if loose:
        found = candidates(cards, what)
    else:
        found = [c for c in cards if said in (str(c.get("title") or "").lower(), str(c.get("code") or "").lower())]
    out = {"ids": [c["id"] for c in found], "sources": [s for s in sources if s.lower() == said]}
    return {k: v for k, v in out.items() if v}


def _restore(factory: Any, project: Any, persona: str, sheet: dict[str, Any], what: str | None,
             loose: bool) -> dict[str, Any] | None:
    from kernel import assistant_ops

    cards, sources = _dismissed(project, sheet), sheet["dismissed_sources"]
    if what:
        body = _named(cards, sources, what, loose)
        if not body and not loose:
            return None                                   # "restore the project": not a dismissed card's name
    else:
        body = {k: v for k, v in (("ids", [c["id"] for c in cards]), ("sources", list(sources))) if v}
    if not (cards or sources):
        return _out("Nothing is dismissed: every card the scan read is on the Board or proposed.", project.pid, [],
                    "scan_proposals_restore")
    rows = ["- " + " ".join(x for x in (c.get("code"), c["title"]) if x) for c in cards[:8]]
    rows += [f"- every card from {s}" for s in sources[:8]]
    if not body:
        return _out(f"No dismissed card or source fits \"{what}\". Dismissed:\n" + "\n".join(rows)
                    + "\nSay \"restore dismissed card: <title>\", or \"bring back the dismissed cards\" for all.",
                    project.pid, [], "scan_proposals_restore")
    n = len(body.get("ids", [])) + len(body.get("sources", []))
    p = assistant_ops.proposal(factory, "restore_scan_proposal", body, persona=persona, project=project,
                               summary=f"Bring back {n} dismissed card(s) or source(s)")
    return _out("Dismissed:\n" + "\n".join(rows) + f"\nRestore brings {'these' if not what else 'it'} back as "
                "proposals (with the project's own records shown, on the Board again). Confirm below.",
                project.pid, [p], "scan_proposals_restore")


def _not_source(factory: Any, project: Any, persona: str, sheet: dict[str, Any], what: str) -> dict[str, Any]:
    from kernel import assistant_ops

    said = what.strip().strip("\"'“”`").lower()
    groups = sheet["groups"]
    found = [g for g in groups if g["source"].lower() == said] or \
            [g for g in groups if g["source"].lower().endswith(said) or said in str(g.get("said") or "").lower()]
    if len(found) != 1:
        rows = "\n".join(f"- {g['source']}: {g['count']} card(s)" for g in (found or groups)[:8])
        return _out(f"{len(found)} of the sources the scan proposes fit \"{what}\"; say which by its file or "
                    f"session:\n{rows}", project.pid, [], "scan_proposals_source")
    g = found[0]
    p = assistant_ops.proposal(factory, "dismiss_scan_source", {"dismiss_source": [g["source"]],
                                                                "reason": "not this source"},
                               persona=persona, project=project, summary=f"Not this source: {g['source']}")
    return _out(f"Every card from {g['source']} ({g['count']} now) leaves the Board and stays off it on later scans; "
                "Restore brings the source back. Confirm below.", project.pid, [p], "scan_proposals_source")


def _auto(factory: Any, project: Any, persona: str, sheet: dict[str, Any], want: bool | None) -> dict[str, Any]:
    from kernel import assistant_ops

    now, whose = sheet["auto_own"], sheet["auto_own_from"]
    default = "show without accepting" if sheet["auto_own_default"] else "show only when accepted"
    said = (f"The project's own records (its work lists and sources, its agents' to-dos and notes) "
            f"{'show on the Board without accepting' if now else 'show only when accepted'} ({whose}; the platform "
            f"default for every project: they {default}).")
    if want is not None and want == now:
        return _out(f"{said} That is already so: nothing to change.", project.pid, [], "scan_proposals_auto")
    to = (not now) if want is None else want
    p = assistant_ops.proposal(factory, "set_scan_auto_own", {"auto_own": to}, persona=persona, project=project,
                               summary="Show the project's own records without accepting" if to else
                               "Show only accepted cards")
    change = ("show them without accepting" if to else "show only accepted cards") + " for this project only"
    return _out(f"{said} Next: {change} (the other projects keep theirs). Confirm below.", project.pid, [p],
                "scan_proposals_auto")


def _which(q: str) -> tuple[str, Any] | None:
    """The rule the words ask for, with what it needs; None when none."""
    if m := NOT_SOURCE.match(q):
        return "source", m.group("what")
    if m := RESTORE.search(q):
        return "restore", (m.group("what"), True)
    if m := RESTORE_NAMED.match(q):
        return "restore", (m.group("what"), False)
    if AUTO_OFF.search(q):
        return "auto", False
    if AUTO_ON.search(q):
        return "auto", True
    return ("auto", None) if AUTO_ASK.search(q) else None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Restore, Not this source or the project's own records' setting, by rule from the sheet; None when not asked."""
    q = str(question or "")
    rule = _which(q) if project is not None else None
    if rule is None:
        return None
    from kernel import scan_proposals

    sheet = scan_proposals.sheet(project)
    kind, arg = rule
    if kind == "auto":
        return _auto(factory, project, persona, sheet, arg)
    if kind == "restore":
        return _restore(factory, project, persona, sheet, arg[0], arg[1])
    if not sheet["scanned"]:
        return None
    return _not_source(factory, project, persona, sheet, arg)


__all__ = ["OPS", "answer"]
