"""Ask Rihma's "help" and "what should I do next?" on a project, for the persona asking (FR-JRN1, FR-DEV1).

The owner: Ask Rihma hand-holds with next steps from the real state, never describes the assistant to the person
already in it. Once a project's first journey is through, the answer is the persona's own, by rule:

- **what you can do now**, in the one order (kernel/next_order.py, FR-NXT1): the real failures and incidents this
  persona acts on, what blocks work, Health's setup fix, then for a developer (or a person viewing everything) the
  development board's next step (kernel/devbrief.py), then the open cards this persona may decide; each card once;
- **who else must act**: the open cards only another persona decides, grouped by who decides them, once each;
- **Take me there**: the place for the first thing the person can do (the board, or the card in their Inbox).

One list of open cards gives every count, so the answer never says two different numbers. It writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel.canon import Canon, deciders_of
from kernel.devbrief import may_decide, who_said

SHOWN = 4
BUILDERS = ("developer", "*")       # the personas whose next step is the development board's


def _label(persona: str | None) -> str:
    from kernel.assistant_rules import PERSONA_LABEL

    return "everything you hold" if persona in (None, "*") else PERSONA_LABEL.get(persona, persona)


def _card_said(c: dict[str, Any]) -> str:
    from kernel.card_words import plain

    try:
        said = plain(c)
    except (KeyError, TypeError, ValueError):
        said = str(c.get("title") or c["kind"])
    from kernel.start_here import SOURCE_TAG

    said = SOURCE_TAG.sub("", said)         # where it came from ("[embed E-001]") is the page's to say, not the line's
    said = said if len(said) <= 90 else said[:90].rsplit(" ", 1)[0].rstrip(" ,;:.") + "..."
    return f"{c['id']} ({said})"


def _others(cards: list[dict[str, Any]]) -> list[str]:
    """``C-0002 and C-0003 wait on the Business owner or Product owner``, one line per group of deciders."""
    groups: dict[tuple[str, ...], list[str]] = {}
    for c in cards:
        groups.setdefault(tuple(deciders_of(c)), []).append(c["id"])
    out = []
    for who, ids in groups.items():
        named = ", ".join(ids[:-1]) + " and " + ids[-1] if len(ids) > 1 else ids[0]
        out.append(f"{named} {'wait' if len(ids) > 1 else 'waits'} on {who_said(list(who))}")
    return out


def _dev_step(project: Any, persona: str | None) -> dict[str, Any] | None:
    if persona not in BUILDERS:
        return None
    from kernel.devboard import board
    from kernel.devbrief import next_step

    return next_step(board(project), persona)


def _health_lead(project: Any, persona: str | None) -> dict[str, Any] | None:
    """A fix Health has ready that keeps the project's checks from measuring it comes first (FR-SWO1): a task whose
    criteria the tests check cannot be judged before its tests run."""
    if persona not in (*BUILDERS, "it"):
        return None
    from kernel.start_here_facts import health_step, leads

    got = health_step(project, lambda sid, label, why, route, control, **more: {
        "title": label, "why": why, "action": {"route": route, "control": control}, "fix": more.get("fix")})
    # another area's P2 waits in Start here and Rihma suggests: never before the persona's own step
    return got if got is not None and leads(got) else None


def _board(step: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The board's step as a row of the list, unless it waits on someone else (then it is theirs, said below)."""
    if step is None or step.get("waits_for"):
        return []
    return [{"id": "board", "label": step["title"], "why": step["why"], "route": step["action"]["route"],
             "control": step["action"].get("control"), **({"card": step["card"]} if step.get("card") else {})}]


def _rows(project: Any, persona: str | None, step: dict[str, Any] | None,
          lead: dict[str, Any] | None) -> list[dict[str, Any]]:
    """What the person can do now, in the one order (kernel/next_order.py): failures and incidents they act on, what
    blocks work (the board's own words for a card it names), Health's setup fix, the board's step; each card once."""
    from kernel.next_order import merged
    from kernel.next_order import mine as urgent

    board, first = _board(step), urgent(project, persona)
    named = {b.get("card") for b in board} - {None}
    blocking = [board[0] if s.get("card") in named else s for s in first if s["rank"] == "blocking"]
    setup = [{"id": "health_fix", "label": lead["title"], "why": lead["why"], "route": lead["action"]["route"],
              "control": lead["action"].get("control")}] if lead else []
    return merged([s for s in first if s["rank"] != "blocking"], blocking, setup, board)


def _verb(row: dict[str, Any]) -> str:
    """A failing check or an incident is named, not done: "you can look into CI/CD status: ...". A step has a verb."""
    return "look into " if row.get("rank") in ("failure", "incident") and not row.get("refused") else ""


def _now(rows: list[dict[str, Any]], rest: list[dict[str, Any]]) -> list[str]:
    """The rows in words, then the person's other decisions."""
    now = [f"{_verb(r)}{r['label']}{', first' if i == 0 and r['id'] == 'health_fix' else ''} "
           f"({str(r['why']).rstrip('.')})" for i, r in enumerate(rows)]
    if rest:
        more = f" and {len(rest) - SHOWN} more in your Inbox" if len(rest) > SHOWN else ""
        now.append("decide " + "; ".join(_card_said(c) for c in rest[:SHOWN]) + more)
    return now


def _route(pid: str, rows: list[dict[str, Any]], mine: list[dict[str, Any]], step: dict[str, Any] | None) -> str:
    if rows:
        return str(rows[0]["route"])
    if mine:
        return f"#/p/{pid}/inbox/{mine[0]['id']}"
    return f"#/p/{pid}/board" if step is not None else f"#/p/{pid}/inbox"


def guide(project: Any, persona: str | None) -> dict[str, Any]:
    """The answer: what ``persona`` can do now on ``project`` and who else must act, with Take me there."""
    cards = Canon(project).cards(state="open")
    mine = [c for c in cards if may_decide(persona, list(deciders_of(c)))]
    others = [c for c in cards if c not in mine]
    step = _dev_step(project, persona)
    rows = _rows(project, persona, step, _health_lead(project, persona))
    said = {r.get("card") for r in rows} - {None}
    rest = [c for c in mine if c["id"] not in said]        # each card said once (SW-next-step-6)
    now = _now(rows, rest)
    title = project.meta.get("title") or project.pid
    text = f"As {_label(persona)} on {title}: " + (
        "you can " + "; then ".join(now) + "." if now else "nothing waits on you right now.")
    if others:
        text += (" Who else must act: " + "; ".join(_others(others)) + ". Nudge them, or switch persona in the "
                 "person menu if you work alone.")
    return {"answer": text, "navigate": {"route": _route(project.pid, rows, rest, step),
                                         "control": rows[0].get("control") if rows else None}, "propose": [],
            "dropped": [], "sources": [], "by": "map", "matches": ["next", "guide"],
            "guide": {"mine": [c["id"] for c in mine], "others": [c["id"] for c in others],
                      "step": rows[0]["label"] if rows else None}}


__all__ = ["guide"]
