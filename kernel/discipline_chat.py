"""Ask Rihma about board variants and the discipline board (FR-STA2-AC-6), by rule from the records.

- "switch this project to the game studio board", "use discipline boards for every project", "go back to the
  standard board", "use the platform default board here" propose ``set_board_variant`` (signed, the same PUT as the
  Board variant control), saying whether it is this project only or every project;
- "what does art need from engineering?", "which needs are late?", "which discipline has gone quiet?", "where is the
  audio handbook?", "show the discipline board" are answered from kernel/discipline_board.py with Take me there and the
  next steps by rule: nudge the discipline that is waited on, add a missing handbook, Scan again when the board is
  stale, switch the variant when the project's Board is the standard one.
Nothing is written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "set_board_variant": ("Set the board variant", "PUT", "/api/projects/{pid}/board/variant", ("variant",),
                          ("variant", "preset", "scope", "disciplines", "inherit"), "board_variant"),
    # every project's default, asked with no project open (the body may name none: platform-wide, FR-AOP3)
    "set_board_variant_platform": ("Set every project's board variant", "PUT", "/api/board/variant", ("variant",),
                                   ("variant", "preset", "disciplines", "project"), "board_variant_platform"),
}
BOARDISH = r"(?:board|boards|kanban|lanes?)"
SWITCH = re.compile(r"\b(?:switch|use|turn on|change|set|make|move|go back|back to|reset)\b", re.I)
VARIANT = re.compile(rf"\b(?:game[- ]?studio|disciplines?|discipline[- ]?board|product[- ]?team|standard|"
                     rf"platform default|default)\b.{{0,30}}\b{BOARDISH}\b|\bboard variant\b|"
                     rf"\b{BOARDISH}\b.{{0,30}}\b(?:by discipline|per discipline|disciplines)\b", re.I)
EVERY = re.compile(r"\b(?:every|all|each) (?:project|projects)\b|\bplatform[- ]wide\b|\bfor everyone\b|"
                   r"\beverywhere\b", re.I)
INHERIT = re.compile(r"\b(?:platform default|the default)\b.{0,30}\b(?:here|this project|for it)\b|"
                     r"\b(?:here|this project)\b.{0,30}\b(?:platform default)\b", re.I)
NEEDS_EXPLICIT = re.compile(r"\b(?:late|open|waiting) needs?\b|\bneeds?\b.{0,20}\blate\b|\bneeds between\b", re.I)
NEEDS_BROAD = re.compile(r"\bneeds?\b.{0,40}\bfrom\b|\bwaiting on\b|\bwhat does \w[\w/ ]{0,20} need\b|"
                         r"\bwho (?:is )?waits? on\b", re.I)
QUIET = re.compile(r"\b(?:gone quiet|quiet|silent|stale|heartbeats?|no activity|inactive|stalled)\b", re.I)
BOOK_WORD = re.compile(r"\b(?:handbooks?|playbooks?)\b", re.I)
HOW_WORK = re.compile(r"\bhow does\s+(?:the\s+)?[\w/ -]{1,30}\s+work\b", re.I)
NOT_OURS = re.compile(r"\bwaiting on me\b|\bapprovals?\b|\brihmasto\b", re.I)
DISC = re.compile(r"\bdisciplines?\b", re.I)
SHOW = re.compile(r"\bdiscipline(?:s|'s)? boards?\b|\bboards? (?:by|per) discipline\b|\bdisciplines\b", re.I)


def _wants_switch(q: str) -> dict[str, Any] | None:
    if not (SWITCH.search(q) and VARIANT.search(q)):
        return None
    low = q.lower()
    if INHERIT.search(q):
        return {"inherit": True, "variant": "standard", "scope": "project"}
    scope = "platform" if EVERY.search(q) else "project"
    if "standard" in low:
        return {"variant": "standard", "scope": scope}
    preset = "product_team" if re.search(r"product[- ]?team", low) else "game_studio"
    return {"variant": "disciplines", "preset": preset, "scope": scope}


def _nav(project: Any, control: str) -> dict[str, Any]:
    return {"route": f"#/p/{project.pid}/board", "control": control}


def _base(project: Any, control: str) -> dict[str, Any]:
    return {"navigate": _nav(project, control), "dropped": [], "sources": [], "by": "rule", "matches": [control]}


def _named(q: str, disc: list[dict[str, Any]]) -> list[str]:
    """The disciplines a question names, in the order it names them."""
    low = q.lower()
    hits = []
    for d in disc:
        names = {d["id"].replace("_", " "), d["label"].lower(), *[w for w in d.get("words", []) if len(w) > 2]}
        at = min((m.start() for n in names for m in re.finditer(rf"\b{re.escape(n)}\b", low)), default=None)
        if at is not None:
            hits.append((at, d["id"]))
    return [d for _, d in sorted(hits)]


def _switch(factory: Any, project: Any, persona: str, want: dict[str, Any]) -> dict[str, Any]:
    from kernel import assistant_ops, board_variants

    now = board_variants.get(factory, project)
    where = "every project (the platform default)" if want["scope"] == "platform" else "this project only"
    what = ("the platform default" if want.get("inherit") else
            "the standard Board" if want["variant"] == "standard" else
            f"discipline boards ({board_variants.PRESETS[want['preset']]['label']})")
    if persona not in board_variants.SETTERS:
        return _base(project, "board_variant") | {"propose": [], "answer": (
            f"Switching to {what} is a product owner's, developer's or IT's choice, not a "
            f"{persona.replace('_', ' ')}'s: switch persona in the person chip, or ask one of them.")}
    p = assistant_ops.proposal(factory, "set_board_variant", {"project": project.pid, **want}, persona=persona,
                               project=project, summary=f"Use {what} for {where}")
    said = f"Now: {now['variant']} ({now['scope_said']}). This sets {what} for {where}; it is signed and recorded."
    return _base(project, "board_variant") | {"answer": said + " Confirm below.", "propose": [x for x in [p] if x]}


def _platform(factory: Any, persona: str, want: dict[str, Any]) -> dict[str, Any]:
    """Every project's default, asked with no project open: the same signed PUT as the control's platform choice."""
    from kernel import assistant_ops, board_variants

    now = board_variants.get(factory)
    what = "the standard Board" if want["variant"] == "standard" else \
        f"discipline boards ({board_variants.PRESETS[want['preset']]['label']})"
    base = {"navigate": {"route": "#/projects", "control": "board_variant"}, "dropped": [], "sources": [],
            "by": "rule", "matches": ["board_variant"]}
    if persona not in board_variants.SETTERS:
        return base | {"propose": [], "answer": f"Every project's board variant is a product owner's, developer's or "
                                                f"IT's choice, not a {persona.replace('_', ' ')}'s."}
    body = {k: v for k, v in want.items() if k in ("variant", "preset")}
    p = assistant_ops.proposal(factory, "set_board_variant_platform", body, persona=persona,
                               summary=f"Use {what} for every project (the platform default)")
    return base | {"propose": [x for x in [p] if x], "answer": (
        f"Every project's default now: {now['platform']['variant']}. This sets {what} as the default for every "
        "project; a project with its own choice keeps it (each Board says which applies). Confirm below.")}


def _not_disciplines(factory: Any, project: Any, persona: str, view: dict[str, Any]) -> dict[str, Any]:
    from kernel import assistant_ops

    p = assistant_ops.proposal(factory, "set_board_variant", {"project": project.pid, "variant": "disciplines",
                                                              "preset": "game_studio", "scope": "project"},
                               persona=persona, project=project, summary="Use discipline boards for this project")
    return _base(project, "board_variant") | {"propose": [x for x in [p] if x], "answer": (
        f"{project.meta.get('title') or project.pid}'s Board is the standard one ({view['variant']['scope_said']}), "
        "so needs between disciplines, heartbeats and handbooks are not read. Next: switch it to discipline boards "
        "(game studio or product team preset, or your own disciplines) below.")}


def _needs_of(rows: list[dict[str, Any]], names: list[str], persona: str) -> list[dict[str, Any]]:
    """The needs a question names (from one discipline to another, or on one), developer's discipline or late first."""
    if len(names) >= 2:
        rows = [n for n in rows if n["from"] == names[0] and n["to"] == names[1]]
    elif names:
        rows = [n for n in rows if names[0] in (n["from"], n["to"])]
    elif persona == "developer":
        rows = sorted(rows, key=lambda n: (not n.get("on_mine"), n["state"] != "late"))
    if persona in ("product_owner", "business_owner"):
        rows = sorted(rows, key=lambda n: n["state"] != "late")      # production sees late needs first
    return rows


def _need_line(n: dict[str, Any], label: dict[str, str]) -> str:
    due = f" (due {n['due']})" if n.get("due") else ""
    return (f"{label.get(n['from'], n['from'])} needs {n['what']} from {label.get(n['to'], n['to'])}: {n['state']}"
            f"{due}, {n['open_said']}, in {n['source']}")


def _needs(view: dict[str, Any], names: list[str], persona: str) -> tuple[str, str]:
    rows = _needs_of(view.get("needs") or [], names, persona)
    label = {d["id"]: d["label"] for d in view["variant"]["disciplines"]}
    if not rows:
        who = " from ".join(label.get(n, n) for n in names[:2]) if names else "between disciplines"
        return f"No need {who} is written down (items' needs fields, NEEDS.md, questions in UPDATES.md).", \
            "Write it in NEEDS.md as 'Art needs rig v2 from Engineering by 2026-12-10', then Scan again."
    late = [n for n in rows if n["state"] == "late"]
    nxt = (f"Next: nudge {label.get(late[0]['to'], late[0]['to'])} about the late one, or move its date in "
           f"{late[0]['source']}." if late else "Next: the open ones are on the Board's Needs list; nudge the "
                                                "discipline waited on when one stalls.")
    return "; ".join(_need_line(n, label) for n in rows[:6]) + ".", nxt


def _quiet(view: dict[str, Any]) -> tuple[str, str]:
    beats = view.get("heartbeats") or []
    stale = [b for b in beats if b["state"] == "stale"]
    unread = [b for b in beats if b["state"] == "not_measured"]
    said = []
    if stale:
        said.append("Gone quiet: " + "; ".join(f"{b['label']} ({b['said']})" for b in stale[:6]) + ".")
    if unread:
        said.append("No heartbeat read (not measured, not quiet): " + ", ".join(b["label"] for b in unread[:9]) + ".")
    if not said:
        said.append("Every discipline shows life this week: " + "; ".join(f"{b['label']} {b['state']}"
                                                                          for b in beats[:9]) + ".")
    nxt = ("Next: ask the quiet discipline's owner what blocks it, and Scan again so the Board reads the newest work."
           if stale else "Next: a discipline with no heartbeat has no folder, card or update line yet: map its "
                         "folders in the Board variant, or write a line in UPDATES.md.")
    return " ".join(said), nxt


def _handbooks(view: dict[str, Any], names: list[str]) -> tuple[str, str]:
    rows = [h for h in view.get("handbooks") or [] if not names or h["id"] in names]
    found = [f"{h['label']}: {h['path']}{':' + str(h['line']) if h.get('line') else ''}" for h in rows if h["found"]]
    gaps = [h for h in rows if not h["found"]]
    said = ("Handbooks: " + "; ".join(found) + "." if found else "") + (
        f" No handbook for {', '.join(h['label'] for h in gaps[:9])}." if gaps else "")
    return said.strip() or "No discipline to read a handbook for.", (gaps[0]["how"] if gaps else
                                                                     "Next: open one from the Board's Handbooks list.")


def _lanes(view: dict[str, Any]) -> tuple[str, str]:
    lanes = [f"{d['label']} {d['total']} ({d['counts']['in_progress']} in progress)" for d in view["disciplines"]
             if d["total"]]
    said = "Discipline boards: " + "; ".join(lanes) + "." if lanes else "No card is on a discipline yet."
    said += f" {view.get('late', 0)} late need(s)."
    return said, "Next: open a discipline's lane, or ask what one needs from another."


def _read(view: dict[str, Any], q: str, persona: str) -> tuple[str, str, str] | None:
    """The answer, the next step and the control, by what the question asks, or None when not ours."""
    names = _named(q, view["variant"]["disciplines"])
    scoped = bool(names or DISC.search(q))
    if NEEDS_EXPLICIT.search(q) or (NEEDS_BROAD.search(q) and scoped):
        return *_needs(view, names, persona), "board_needs"
    if BOOK_WORD.search(q) or (HOW_WORK.search(q) and scoped):
        return *_handbooks(view, names), "board_handbooks"
    if QUIET.search(q) and scoped:
        return *_quiet(view), "board_heartbeats"
    if SHOW.search(q):
        return *_lanes(view), "board_disciplines"
    return None


def _asks(q: str) -> bool:
    if NOT_OURS.search(q):
        return False
    return bool(NEEDS_EXPLICIT.search(q) or NEEDS_BROAD.search(q) or BOOK_WORD.search(q) or HOW_WORK.search(q)
                or (QUIET.search(q) and DISC.search(q)) or SHOW.search(q))


def _answered(factory: Any, p: Any, persona: str, q: str) -> dict[str, Any] | None:
    from kernel import discipline_board
    from kernel.status_chat import scan_proposal

    view = discipline_board.view(p, persona=persona)
    if not view["applies"]:
        return _not_disciplines(factory, p, persona, view) if SHOW.search(q) or DISC.search(q) else None
    got = _read(view, q, persona)
    if got is None:
        return None
    said, nxt, control = got
    propose = []
    if not view.get("scanned") or any(b["state"] == "stale" for b in view.get("heartbeats") or []):
        propose = [x for x in [scan_proposal(factory, p, persona)] if x]
        nxt += " Scan again below so it reads the newest work." if view.get("scanned") else " Scan it first below."
    return _base(p, control) | {"answer": f"{said} {nxt}", "propose": propose}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The discipline board's answer, or a variant switch proposed; None when the question is not its own."""
    from kernel.status_chat import _project

    q = str(question or "")
    p = _project(factory, project, q)
    want = _wants_switch(q)
    if want and (p is not None or want["scope"] == "platform"):
        return _switch(factory, p, persona, want) if p is not None else _platform(factory, persona, want)
    if p is None or not _asks(q):
        return None
    return _answered(factory, p, persona, q)


__all__ = ["OPS", "answer"]
