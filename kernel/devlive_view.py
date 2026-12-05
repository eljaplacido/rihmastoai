"""A project's Development now (FR-DEV3): who works on it, where, now, and what each machine holds uncommitted.

``project_view`` reads the project's sessions from kernel/agent_sessions.py only (it already holds this computer's
and, through ``devlive.remote_rows``, every other machine's: one list, each lane once), the work in progress of this
computer's working copy (kernel/wip.py) and of the project's folders on other machines (their last git state), the
recent branches, and the IDE windows open on its folders. A figure is ``None`` ("not measured") when no machine of
the project was read; 0 only when one was read and there was nothing. ``step`` is Start here's next step, by rule.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from kernel import devlive, devlive_reading, devlive_store
from kernel import devlive_attr as attr
from kernel import devlive_fold as fold

WINDOWS = devlive.WINDOWS


def window_of(window: Any) -> str:
    if window not in WINDOWS:
        raise ValueError(f"the window is one of {', '.join(WINDOWS)}")
    return str(window)


def _now_said(s: dict[str, Any]) -> str | None:
    doing = s.get("now_doing") or {}
    if doing.get("tool"):
        return " ".join(str(x) for x in (doing["tool"], doing.get("target")) if x)
    return s.get("last_prompt")


def row(project: Any, s: dict[str, Any], here: str, person: str | None, reach: dict[str, Any] | None) -> dict[str, Any]:
    """One session as Development now draws it."""
    machine = s.get("machine") or here
    tests = s.get("tests") or []
    return {"person": s.get("person") or person, "harness": s["harness"], "harness_label": s.get("harness_label"),
            "lane": s["lane"], "session": s.get("id"), "machine": machine, "here": machine == here,
            "folder": s.get("folder"), "folder_path": s.get("folder_path") or s.get("cwd"), "branch": s.get("branch"),
            "now": _now_said(s), "last_prompt": s.get("last_prompt"), "files": list(s.get("files_touched") or [])[:20],
            "files_count": len(s.get("files_touched") or []), "tests": tests[:10], "test": tests[0] if tests else None,
            "started_at": s.get("started_at"), "last_active_at": s.get("last_active_at"), "active": bool(s["active"]),
            "waiting": bool(s.get("waiting")), "matched_by": s.get("matched_by"), "source": s.get("source") or "here",
            "reach": reach, "href": f"#/p/{project.pid}/swarm/{s['lane']}"}


def _in_window(s: dict[str, Any], window: str, now: float) -> bool:
    return bool(s.get("active")) or now - fold.epoch(s.get("last_active_at")) <= WINDOWS[window]


def _reach(project: Any, s: dict[str, Any]) -> dict[str, Any] | None:
    from kernel import swarm_reach

    try:
        return swarm_reach.of_session(project, s)
    except (OSError, ValueError, KeyError):
        return None


def _rows(project: Any, window: str, now: float, fresh: bool) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from kernel import agent_sessions

    got = agent_sessions.sessions(project, fresh=fresh)
    here, person = devlive.this_name(project.factory), devlive.who_here(project.factory)
    rows = [row(project, s, here, person, _reach(project, s)) for s in got["sessions"] if _in_window(s, window, now)]
    rows.sort(key=lambda r: (not r["active"], -fold.epoch(r["last_active_at"])))
    return rows, got


def _folders(project: Any) -> dict[str, list[str]]:
    """The project's folders by machine (normalised), for the git states and IDE windows of other machines."""
    out: dict[str, list[str]] = {}
    for f in devlive_reading.remote_folders(project):
        out.setdefault(f["machine"], []).append(attr.norm(f["path"]))
    return out


def _matches(path: Any, folders: list[str]) -> bool:
    p = attr.norm(path)
    return any(p == f or p.startswith(f + "/") or (f.startswith("~/") and p.endswith(f[1:])) for f in folders)


def _here_parts(project: Any, here: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    from kernel import agent_sessions, devlive_git, devprobe, project_origin, wip

    wips, branches, ides = [], [], []
    reading = wip.read(project)
    if reading.get("measured") or reading.get("applies"):
        wips.append({"machine": here, "folder": reading.get("path"), "here": True, "reading": reading})
    local = [f for f in project_origin.folders(project) if f.get("here")]
    for f in local[:6]:
        got = devlive_git.branches(f["path"])
        branches.append({"machine": here, "folder": f["label"], "branches": got, "measured": got is not None})
    want = [attr.norm(f["path"]) for f in local]
    for ev in devprobe.ide_events(agent_sessions.user_home()) if want else []:
        if _matches(ev["where"].get("cwd"), want):
            ides.append({"machine": here, "app": ev["what"]["ide"]["app"], "folder": Path(ev["where"]["cwd"]).name,
                         "folder_path": ev["where"]["cwd"], "at": ev["at"]})
    return wips, branches, ides


def _elsewhere(project: Any, sessions: list[dict[str, Any]], here: str) -> tuple[list[dict[str, Any]], ...]:
    """Work in progress, branches and IDE windows of the project's folders on other machines."""
    by_machine = _folders(project)
    for s in sessions:
        if s.get("machine") and s["machine"] != here and s.get("cwd"):
            by_machine.setdefault(s["machine"], []).append(attr.norm(s["cwd"]))
    wips, branches, ides = [], [], []
    for name, folders in sorted(by_machine.items()):
        got = devlive.folded(project.factory, name)
        for g in got["git"]:
            if _matches(g.get("path"), folders):
                wips.append({"machine": name, "folder": g.get("path"), "here": False, "reading": g})
                branches.append({"machine": name, "folder": g.get("path"), "branches": g.get("branches") or [],
                                 "measured": True})
        ides += [w for w in got["ide"] if _matches(w["folder"], folders)]
    return wips, branches, ides


def _uncommitted(wips: list[dict[str, Any]]) -> int | None:
    """Uncommitted files over the working copies read; None (not measured) when none was."""
    measured = [w["reading"] for w in wips if w["reading"].get("measured")]
    if not measured:
        return None
    return sum(int((w.get("changed") or {}).get("total") or 0) for w in measured)


def _figures(rows: list[dict[str, Any]], states: list[dict[str, Any]], wips: list[dict[str, Any]]) -> dict[str, Any]:
    read = [m for m in states if m["level"] not in ("off", "unreachable")]
    tests = sorted((dict(r["test"], machine=r["machine"]) for r in rows if r.get("test")),
                   key=lambda t: str(t.get("at") or ""), reverse=True)
    return {"active": sum(1 for r in rows if r["active"]), "machines_read": len(read), "machines_known": len(states),
            "uncommitted": _uncommitted(wips), "tests": tests[0] if tests else None,
            "waiting": sum(1 for r in rows if r["waiting"])}


def _plural(n: int, one: str, many: str) -> str:
    """``1 project``, ``2 projects``."""
    return f"{n} {(many, one)[n == 1]}"


def _head(active: list[dict[str, Any]], projects: int | None) -> str:
    if not active:
        return "Nobody is working right now on what Rihmasto reads"
    people = sorted({r["person"] for r in active if r.get("person")})
    what = f" on {_plural(projects, 'project', 'projects')}" if projects is not None else ""
    where = _plural(len({r["machine"] for r in active}), "computer", "computers")
    return (f"{_plural(len(active), 'agent session is', 'agent sessions are')} working{what} across {where} now"
            + (f" ({', '.join(people)})" if people else ""))


def said(fig: dict[str, Any], rows: list[dict[str, Any]], states: list[dict[str, Any]],
         projects: int | None = None) -> str:
    """The one sentence: who works on what, where, now."""
    if not states or not fig["machines_read"]:
        return "Nothing is read yet: no machine of this work is read."
    bits = [_head([r for r in rows if r["active"]], projects)]
    if fig["waiting"]:
        bits.append(f"{fig['waiting']} wait{'s' if fig['waiting'] == 1 else ''} on a person")
    t = fig.get("tests")
    if t:
        bits.append(f"tests on {t['machine']} {t.get('outcome')} {devlive.ago(time.time() - fold.epoch(t.get('at')))}")
    unread = [m["machine"] for m in states if m["level"] in ("off", "unreachable")]
    if unread:
        bits.append(f"not read: {', '.join(unread[:4])}")
    return "; ".join(bits) + "."


def project_view(project: Any, *, window: str = "24h", fresh: bool = False) -> dict[str, Any]:
    """A project's Development now (see the module's docstring)."""
    win = window_of(window)
    now = time.time()
    rows, got = _rows(project, win, now, fresh)
    here = devlive.this_name(project.factory)
    names = [here] + sorted(({r["machine"] for r in rows} | set(_folders(project))) - {here})
    states = [devlive.machine_state(project.factory, n, now=now) for n in names]
    w1, b1, i1 = _here_parts(project, here)
    w2, b2, i2 = _elsewhere(project, got["sessions"], here)
    fig = _figures(rows, states, w1 + w2)
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "window": win,
            "said": said(fig, rows, states), "measured_any": any(m["level"] != "off" for m in states),
            "figures": fig, "machines": states, "rows": rows, "wip": w1 + w2, "branches": b1 + b2, "ide": i1 + i2,
            "cannot_see": got.get("cannot_see") or []}


def step(project: Any) -> dict[str, Any] | None:
    """Start here's step by rule (never a blocker): answer a waiting agent elsewhere, turn on reading for the machine
    the project lives on, commit a large or old work in progress elsewhere."""
    try:
        rows = devlive.remote_rows(project)["sessions"]
        folders = devlive_reading.remote_folders(project)
    except (OSError, ValueError, KeyError):
        return None
    base = {"route": f"#/p/{project.pid}/devlive"}
    waiting = next((r for r in rows if r.get("waiting") and r.get("active")), None)
    if waiting:
        return base | {"id": "devlive_answer", "control": "ask_put",
                       "label": f"Answer the agent on {waiting['machine']}",
                       "why": f"{waiting['harness_label']} on {waiting['machine']} waits on a person"}
    for f in folders:
        m = __import__("kernel.machines", fromlist=["get"]).get(project.factory, f["machine"])
        if m and m.get("reach") == "ssh" and not devlive_reading.reading_of(project.factory, m["name"]).get("on") \
                and not devlive_store.stat(project.factory, m["name"]):
            return base | {"id": "devlive_reading", "control": "devlive_reading",
                           "label": f"Turn on reading for {m['name']}",
                           "why": f"{f['label']} is on {m['name']}: its agents and work in progress are not seen"}
    for g in _elsewhere(project, rows, devlive.this_name(project.factory))[0]:
        if g["reading"].get("nudge"):
            n = int((g["reading"].get("changed") or {}).get("total") or 0)
            return base | {"id": "devlive_commit", "control": "ask_put",
                           "label": f"Commit your work in progress on {g['machine']} ({n} files)",
                           "why": g["reading"]["said"]}
    return None


__all__ = ["project_view", "row", "said", "step", "window_of"]
