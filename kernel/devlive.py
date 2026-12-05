"""Development as it happens, on every machine (FR-DEV3): each machine's reading level, and a project's view.

Every machine says honestly how its development is read and when, or why not (``LEVELS``): read on this computer
(the local readers: kernel/agent_sessions.py, kernel/wip.py, kernel/devlive_git.py, the probe's IDE reader), reports
live (a relay, OpenTelemetry or an agent through MCP in the last ``LIVE_S``), read over ssh (kernel/devlive_remote.py),
imported by hand, last seen some time ago, not read, or can't reach (with the reach doctor's verdict, the fix and a
drafted ask). What was not read is "not measured" with why, never 0.

``remote_rows`` gives kernel/agent_sessions.py the sessions of other machines attributed to a project (and this
computer's sessions of harnesses it has no reader for), read from the buffer only, never over ssh, folded once per
change of a machine's buffer. ``project_view`` is a project's Development now; kernel/devlive_across.py the top page.
"""

from __future__ import annotations

import time
from typing import Any

from kernel import devlive_attr as attr
from kernel import devlive_fold as fold
from kernel import devlive_reading, devlive_remote, devlive_store, machines
from kernel.local_agents import ACTIVE_S

LIVE_S = 300
STALE_S = 1800
IMPORT_STALE_S = 86400
LEVELS = {"here": ("Read on this computer", "good"), "live": ("Reports live", "good"),
          "pulled": ("Read over ssh", "good"), "imported": ("Imported by hand", "info"),
          "stale": ("Last seen {ago}", "warning"), "off": ("Not read", "neutral"),
          "unreachable": ("Can't reach", "critical")}
WINDOWS = {"now": ACTIVE_S, "24h": 86400, "7d": 7 * 86400}
LOCAL_READERS = ("claude-code", "cursor", "codex")      # harnesses this computer reads live: never buffered here
PUSHED = ("relay", "otlp", "mcp")
_folds: dict[tuple[str, str], tuple[Any, dict[str, Any]]] = {}


def clear_cache() -> None:
    _folds.clear()
    attr.clear_cache()


def ago(seconds: float | None) -> str:
    if seconds is None:
        return "at an unknown time"
    s = max(0, int(seconds))
    for size, one in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if s >= size:
            n = s // size
            return f"{n} {one}{'' if n == 1 else 's'} ago"
    return "just now"


def this_name(factory: Any) -> str:
    """This computer's name: the registered machine it is (by name or alias), else its host name."""
    from kernel import project_origin, reach

    return project_origin.this_machine(machines.listed(factory))["machine"] or reach.this_machine()


def who_here(factory: Any) -> str | None:
    """This computer's person: the solo name working alone, else the access file's person for this account."""
    from kernel import team

    try:
        return team.solo_name(factory) if team.mode(factory) == team.SOLO else None
    except (OSError, ValueError, AttributeError):
        return None


def folded(factory: Any, machine: str) -> dict[str, Any]:
    """A machine's buffer folded (sessions, git states, IDE windows, newest per source), kept per buffer change."""
    key = (str(factory.home), machine)
    mark = devlive_store.stat(factory, machine)
    hit = _folds.get(key)
    if hit and hit[0] == mark and mark is not None:
        return hit[1]
    now = time.time()
    records = devlive_store.read(factory, machine, now=now)
    by_source: dict[str, str] = {}
    for r in records:
        src, at = str(r.get("source") or "import"), str(r.get("received") or r.get("at") or "")
        by_source[src] = max(by_source.get(src, ""), at)
    out = {"records": len(records), "sessions": fold.sessions(records, now=now),
           "git": fold.git_states(records, now=now), "ide": fold.ide(records), "by_source": by_source,
           "kinds": sorted({str(r.get("event")) for r in records})}
    _folds[key] = (mark, out)
    return out


def _newest(by_source: dict[str, str], sources: tuple[str, ...]) -> tuple[str | None, float | None]:
    picked = max((by_source[s] for s in sources if by_source.get(s)), default=None)
    return picked, (fold.epoch(picked) if picked else None)


def _level(here: bool, got: dict[str, Any], pull: dict[str, Any] | None, now: float) -> tuple[str, float | None]:
    """The level and the time of the newest reading."""
    if here:
        return "here", now
    _, pushed = _newest(got["by_source"], PUSHED)
    _, pulled = _newest(got["by_source"], ("ssh",))
    _, imported = _newest(got["by_source"], ("import",))
    newest = max((t for t in (pushed, pulled, imported) if t), default=None)
    if pull and pull.get("verdict") != "ok" and float(pull.get("epoch") or 0) >= (newest or 0):
        return "unreachable", newest
    for level, at, fresh in (("live", pushed, LIVE_S), ("pulled", pulled, STALE_S),
                             ("imported", imported, IMPORT_STALE_S)):
        if at and now - at <= fresh:
            return level, at
    return ("stale", newest) if newest else ("off", None)


def _facets(here: bool, got: dict[str, Any], why: str) -> dict[str, dict[str, Any]]:
    if here:
        return {k: {"measured": True, "why": None} for k in ("sessions", "git", "ide")}
    kinds = set(got["kinds"])
    has = {"sessions": bool(got["sessions"]), "git": "git.state" in kinds, "ide": "ide.active" in kinds}
    return {k: {"measured": v, "why": None if v else why} for k, v in has.items()}


def _actions(m: dict[str, Any] | None, here: bool, reading: dict[str, Any], got: dict[str, Any]) -> list[str]:
    if here or m is None:
        return ["forget"] if got["records"] and not here else []
    out = ["read"] if m.get("reach") == "ssh" and reading.get("on") else []
    out += ["reading"] if m.get("reach") == "ssh" else []
    out += ["relay", "import"]
    out += ["test"] if m.get("reach") in ("ssh", "https") else []
    out += ["ask", *(["forget"] if got["records"] else [])]
    return out


def _why_not(m: dict[str, Any] | None, level: str, pull: dict[str, Any] | None, name: str) -> str:
    if level == "unreachable" and pull:
        return f"{name} did not answer ({devlive_remote.words(str(pull.get('verdict')))}) at {pull.get('at')}"
    if m is None:
        return f"{name} is not on the machines list"
    if m.get("reach") == "ssh":
        return f"nobody turned on reading for {name}"
    return f"nobody set up the relay on {name}, and nothing was imported"


def machine_state(factory: Any, name: str, *, now: float | None = None) -> dict[str, Any]:
    """One machine's level, word, tone, sentence, when it was last read and how, its facets and the actions."""
    ts = time.time() if now is None else now
    here = name == this_name(factory)
    m = machines.get(factory, name)
    got = folded(factory, name)
    pull = devlive_remote.last_pull(factory, name) if not here else None
    reading = devlive_reading.reading_of(factory, name)
    level, at = _level(here, got, pull, ts)
    word, tone = LEVELS[level]
    word = word.format(ago=ago(ts - at if at else None))
    why = _why_not(m, level, pull, name)
    how = max(got["by_source"], key=lambda s: got["by_source"][s]) if got["by_source"] else None
    said = {"here": f"{name} is this computer: its sessions, work in progress and IDE windows are read live.",
            "off": f"Rihmasto does not read {name} yet: turn on reading over ssh, set up the relay there, or import "
                   "a reading."}.get(level) or f"{name}: {word.lower()}" + (f" ({why})" if level == "unreachable"
                                                                             else ".")
    out = {"machine": name, "here": here, "registered": m is not None, "reach": (m or {}).get("reach"),
           "os": (m or {}).get("os"), "level": level, "word": word, "tone": tone, "said": said,
           "last_at": None if at is None or here else fold_stamp(at), "how": how, "reading": reading,
           "events": got["records"], "facets": _facets(here, got, f"not measured: {why}"),
           "actions": _actions(m, here, reading, got), "last_pull": pull}
    if level == "unreachable" and pull:
        out.update(verdict=pull.get("verdict"), fix=pull.get("fix") or [], draft=pull.get("draft"))
    return out


def fold_stamp(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def machines_view(factory: Any) -> list[dict[str, Any]]:
    """This computer first, then every listed machine, then any machine only the buffer still knows."""
    first = this_name(factory)
    names = [first] + [m["name"] for m in machines.listed(factory) if m["name"] != first]
    names += [n for n in devlive_store.machines_with_data(factory) if n not in names]
    now = time.time()
    return [machine_state(factory, n, now=now) for n in names]


# -- the sessions of other machines, for kernel/agent_sessions.py ----------------------------------------------------

def _git_remote(got: dict[str, Any], cwd: Any) -> str | None:
    want = attr.norm(cwd)
    return next((g.get("remote") for g in got["git"] if attr.norm(g.get("path")) == want), None)


def attributed(factory: Any, machine: str, *, here: bool, now: float) -> list[dict[str, Any]]:
    """A machine's folded sessions, each with its project (``pid`` None when not attributed) and how."""
    got = folded(factory, machine)
    rows = [s for s in got["sessions"] if not here or s["harness"] not in LOCAL_READERS]
    if not rows:
        return []
    index, known = attr.index(factory, machine, here=here), attr.origins(factory)
    out = []
    for s in rows:
        found = attr.attribute(factory, s, rows=index, known=known, remote=_git_remote(got, s.get("cwd")))
        row = dict(s) | {"active": not s["ended"] and now - fold.epoch(s["last_active_at"]) <= ACTIVE_S, "here": here}
        out.append(row | {k: v for k, v in found.items() if k != "pid"} | {"pid": found.get("pid")})
    return out


def remote_rows(project: Any, *, now: float | None = None) -> dict[str, Any]:
    """The project's sessions read from the buffer: other machines', and this computer's harnesses without a local
    reader. ``{"sessions", "cannot_see"}``; never ssh."""
    factory = project.factory
    ts = time.time() if now is None else now
    here = this_name(factory)
    rows: list[dict[str, Any]] = []
    for name in devlive_store.machines_with_data(factory):
        rows += [r for r in attributed(factory, name, here=name == here, now=ts) if r["pid"] == project.pid]
    cannot = []
    for f in _project_machines(project):
        reading = devlive_reading.reading_of(factory, f)
        if f != here and not folded(factory, f)["records"] and not reading.get("on"):
            cannot.append(f"Development on {f} is not read: turn on reading over ssh, set up the relay there, or "
                          "import a reading (Development now)")
    return {"sessions": rows, "cannot_see": cannot}


def _project_machines(project: Any) -> list[str]:
    try:
        return sorted({f["machine"] for f in devlive_reading.remote_folders(project)})
    except (OSError, ValueError, KeyError):
        return []


def reported_harnesses(factory: Any) -> set[str]:
    """The harnesses this computer's buffer holds sessions of (they are lanes, so "cannot read" is not said)."""
    return {s["harness"] for s in folded(factory, this_name(factory))["sessions"]}


__all__ = ["LEVELS", "WINDOWS", "ago", "attributed", "clear_cache", "folded", "machine_state", "machines_view",
           "remote_rows", "reported_harnesses", "this_name", "who_here"]
