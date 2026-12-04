"""Development now across every project and machine (FR-DEV3): the top page and Ask Rihma's "who is working on what?".

``across`` groups the sessions of every project (kernel/agent_sessions.py, which holds this computer's and every
other machine's attributed sessions), lists each machine's reading level, and the sessions Rihmasto could not
attribute to a project (Not attributed yet), each with the projects its folder may be. For a developer or IT it also
lists the relay tokens and how the intake is reached (a trusted https front, or this computer only).
"""

from __future__ import annotations

import time
from typing import Any

from kernel import devlive, devlive_view
from kernel import devlive_attr as attr
from kernel import devlive_fold as fold

TECHNICAL = ("developer", "it")


def unattributed(factory: Any, *, now: float | None = None) -> list[dict[str, Any]]:
    """Sessions of any machine's buffer that no rule attributed, grouped by (machine, folder)."""
    from kernel import devlive_store

    ts = time.time() if now is None else now
    here = devlive.this_name(factory)
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for name in devlive_store.machines_with_data(factory):
        got = devlive.folded(factory, name)
        for s in devlive.attributed(factory, name, here=name == here, now=ts):
            if s["pid"] is not None or not s.get("cwd"):
                continue
            key = (name, attr.norm(s["cwd"]))
            g = groups.setdefault(key, {"key": f"{name}:{fold.label(s['harness'])}:{len(groups)}", "machine": name,
                                        "cwd": s["cwd"], "harnesses": [], "sessions": 0, "last_at": None,
                                        "suggestions": attr.suggestions(factory, s["cwd"],
                                                                        devlive._git_remote(got, s["cwd"]))})
            g["sessions"] += 1
            g["harnesses"] = sorted({*g["harnesses"], s["harness"]})
            g["last_at"] = max(str(g["last_at"] or ""), str(s.get("last_active_at") or "")) or None
    return sorted(groups.values(), key=lambda g: str(g["last_at"] or ""), reverse=True)


def intake(front: str | None) -> dict[str, Any]:
    """Where a relay or a tool posts, and whether another machine can reach it (the cockpit's trusted https front,
    set when it starts with --public-origin)."""
    base = front.rstrip("/") if front else None
    return {"front": base, "local_only": base is None,
            "events": f"{base or '<this cockpit>'}/i/v1/events", "logs": f"{base or '<this cockpit>'}/i/v1/logs",
            "said": None if base else ("This cockpit is reached on this computer only. Set its trusted https front, "
                                       "or use the ssh pull or an import.")}


def _grouped(factory: Any, win: str, now: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Each project's sessions within the window (active first), and every row with its project."""
    from kernel import agent_sessions

    here, person = devlive.this_name(factory), devlive.who_here(factory)
    projects, rows = [], []
    for p in factory.projects():
        try:
            got = agent_sessions.sessions(p)
        except (OSError, ValueError, RuntimeError, KeyError):
            continue
        mine = [devlive_view.row(p, s, here, person, None) for s in got["sessions"]
                if s.get("active") or now - fold.epoch(s.get("last_active_at")) <= devlive.WINDOWS[win]]
        if mine:
            title = p.meta.get("title") or p.pid
            projects.append({"project": p.pid, "title": title, "href": f"#/p/{p.pid}/devlive",
                             "active": sum(1 for r in mine if r["active"]), "rows": mine})
            rows += [r | {"project": p.pid, "title": title} for r in mine]
    rows.sort(key=lambda r: (not r["active"], -fold.epoch(r["last_active_at"])))
    projects.sort(key=lambda g: (-g["active"], g["title"]))
    return projects, rows


def _figures(rows: list[dict[str, Any]], states: list[dict[str, Any]], loose: list[Any]) -> dict[str, Any]:
    return {"active": sum(1 for r in rows if r["active"]),
            "machines_read": sum(1 for m in states if m["level"] not in ("off", "unreachable")),
            "machines_known": len(states), "waiting": sum(1 for r in rows if r["waiting"]),
            "unattributed": len(loose), "uncommitted": None,
            "tests": next((dict(r["test"], machine=r["machine"]) for r in rows if r.get("test")), None)}


def across(factory: Any, *, window: str = "24h", persona: str | None = None,
           front: str | None = None) -> dict[str, Any]:
    """Every project's sessions grouped, every machine's level, the unattributed sessions, and for a developer or IT
    the relay tokens and the intake."""
    win, now = devlive_view.window_of(window), time.time()
    projects, rows = _grouped(factory, win, now)
    states = devlive.machines_view(factory)
    loose = unattributed(factory, now=now)
    fig = _figures(rows, states, loose)
    busy = len({r["project"] for r in rows if r["active"]})
    out = {"window": win, "figures": fig, "projects": projects, "rows": rows, "machines": states,
           "unattributed": loose, "said": devlive_view.said(fig, rows, states, busy), "technical": persona in TECHNICAL}
    if persona in TECHNICAL:
        from kernel import devlive_tokens

        out.update(tokens=devlive_tokens.listed(factory), intake=intake(front))
    return out


__all__ = ["across", "intake", "unattributed"]
