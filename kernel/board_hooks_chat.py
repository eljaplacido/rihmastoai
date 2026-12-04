"""Ask Rihma about the Board in a coding agent's session (FR-OBD1-AC-8): "does the agent see my open tasks when it
starts?", "turn off the rescan at session end".

The answer is read from the project's setting (kernel/board_hooks.py: a project-specific setting whose platform
default is on) and from its connections (the ``ide_connected`` records): are the live hooks installed in a folder, and
who signs the rescan. With no live hooks, Connect is proposed (``ide_connect``, as the Overview's Connect does); a
request to turn the start block or the end rescan on or off proposes ``set_board_hooks``. Nothing is written until a
person confirms. Only an explicit on or off changes the setting ("start" in "session start" is never a verb), and a
request to install, connect or set up a hook stays the IDE connection's (FR-IDE2); Connect names the tool asked about.
"""

from __future__ import annotations

import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "set_board_hooks": ("Set the Board's session hooks", "PUT", "/api/projects/{pid}/board/hooks", (),
                        ("inject_on_start", "rescan_on_end"), "board_hooks_start"),
}
_AGENT = r"(?:the |my |a |our )?(?:coding )?(?:agent|claude(?: code)?|session|codex|cursor)"
# The Board in a session: what an agent reads of the Board (its open cards, the Board itself) or the rescan, never any
# tasks or work ("can the agent read my tasks in Jira?" is another area's).
ASKED = re.compile(rf"\b(?:does|do|will|can)\s+{_AGENT}s?\s+(?:see|know|get|read)\b.{{0,40}}"
                   r"\b(?:open (?:tasks?|cards?)|cards?|board|rescan\w*)\b|\bsession (?:start|end) hooks?\b|"
                   r"\bboard(?:'s)? (?:session )?hooks?\b|"
                   r"\b(?:rescan|re-scan)\w* (?:at|on|when) (?:the )?(?:session|it) ends?\b", re.I)
# Only an explicit on or off: "start" inside "session start" is never a verb here.
TURN = re.compile(r"\bturn (?P<on>on|off)\b|\b(?P<verb>enable|disable)\b|"
                  r"\b(?P<sv>stop|start)\s+(?:the\s+)?(?:rescan\w*|re-scan\w*|inject\w*|reading)\b", re.I)
END = re.compile(r"\b(?:rescan|re-scan|scan)\w*\b.{0,30}\bend\b|\bsession end\b|\bwhen it ends\b|"
                 r"\b(?:stop|start) (?:the )?(?:rescan|re-scan)", re.I)
START = re.compile(r"\b(?:start|starts|starting|open tasks?|open cards?|inject\w*|reading)\b", re.I)
CONTEXT = re.compile(r"\bsessions?\b|\bopen (?:tasks?|cards?)\b|\bboard\b", re.I)
# Installing or connecting a hook is the IDE connection's (FR-IDE2), whatever hook is named.
INSTALL = re.compile(r"\b(?:install\w*|connect\w*|set ?up|setup|configure)\b", re.I)
TOOLS = (("cursor", "Cursor", re.compile(r"\bcursor\b", re.I)),)


def _wants(q: str) -> dict[str, bool] | None:
    m = TURN.search(q)
    if not m:
        return None
    word = (m.group("on") or m.group("verb") or m.group("sv") or "").lower()
    on = word in ("on", "enable", "start")
    if END.search(q):
        return {"rescan_on_end": on}
    return {"inject_on_start": on} if START.search(q) else None


def _tool(q: str) -> tuple[str, str]:
    """The coding agent the question names (Claude Code unless another is named)."""
    return next(((key, name) for key, name, rx in TOOLS if rx.search(q)), ("claude", "Claude Code"))


def _live(project: Any) -> bool:
    from kernel.connect_items import records

    return any((r["event"].get("payload") or {}).get("live") for r in records(project, "ide_connected"))


def _on(v: bool) -> str:
    return "on" if v else "off"


def _state(st: dict[str, Any]) -> list[str]:
    """The two settings, each with whose it is, and the last hook that ran."""
    said = [f"A starting session reads the Board's open cards: {_on(st['inject_on_start'])} "
            f"({st['inject_on_start_from']}).",
            f"A session that ends rescans the project: {_on(st['rescan_on_end'])} ({st['rescan_on_end_from']})."]
    last = st.get("last") or {}
    if last:
        why = f" ({last.get('why')})" if last.get("why") else ""
        said.append(f"Last hook: {last.get('event')} {last.get('did')} {str(last.get('at'))[:16]}{why}.")
    return said


def _next(factory: Any, project: Any, persona: str, q: str) -> tuple[str, list[Any]]:
    """By rule from the connections: connect, connect again with a name, or how to change the setting."""
    from kernel import assistant_ops, board_hooks

    if not _live(project):
        key, name = _tool(q)
        p = assistant_ops.proposal(factory, "ide_connect", {"project": project.pid, "tool": key},
                                   persona=persona, project=project, summary=f"Connect {name}")
        return (f"But no live hooks are installed in its folder yet, so no session gets either: Connect {name} "
                "below (it adds the hooks to the folder's own settings, which git ignores).", [p])
    if board_hooks.signer(project) is None:
        return "No one is named on the connection, so the end rescan is not signed: connect again with your name.", []
    return ("Next: say \"turn off the rescan at session end\" (or on) to change it, or use the Session hooks chip on "
            "the Board.", [])


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The session hooks' state with the next step, or a change of them proposed; None when not asked."""
    q = str(question or "")
    if project is None or INSTALL.search(q) or not (ASKED.search(q) or (_wants(q) and CONTEXT.search(q))):
        return None
    from kernel import assistant_ops, board_hooks, ide_chat

    if ide_chat.asks(q):
        return None
    nav = {"route": f"#/p/{project.pid}/board", "control": "board_hooks_start"}
    base = {"navigate": nav, "dropped": [], "sources": [], "by": "rule", "matches": ["board_hooks_start"]}
    want = _wants(q)
    if want:
        summary = "Session hooks: " + ", ".join(f"{k.replace('_', ' ')} {_on(v)}" for k, v in want.items())
        p = assistant_ops.proposal(factory, "set_board_hooks", want, persona=persona, project=project, summary=summary)
        return base | {"answer": "This changes this project's own setting (the platform default is on). Confirm "
                                 "below.", "propose": [x for x in [p] if x]}
    nxt, propose = _next(factory, project, persona, q)
    said = [*_state(board_hooks.setting(project)), nxt]
    return base | {"answer": " ".join(said), "propose": [x for x in propose if x]}


__all__ = ["OPS", "answer"]
