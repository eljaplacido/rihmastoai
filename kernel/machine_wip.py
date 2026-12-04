"""Work in progress from the machine that holds a project's official copy (FR-MCH1-AC-4; kernel/wip.py's shape).

``take`` runs the one fixed ``status`` read on the machine (kernel/machine_ssh.py ``COMMANDS``: no optional locks,
no fsmonitor, no untracked cache, submodules not entered: nothing is written there) and builds the reading kernel/wip.py
builds for a working copy here: the branch and how far it is ahead of or behind what it tracks, the last commit (from
Rihmasto's mirror, when it holds that commit), the changed files by kind and by top-level area, the generated piles,
and Start here's nudge by size. The oldest change's time is not measured over ssh, and says so. Changed paths that
fall under the project's own mapped sources (FR-SRC1) are counted, and the names are dropped right after: a reading
keeps counts and top-level area names only, never a file name.

Output a shell re-encoded (no NUL separators, no ``# branch.`` header) is ``unreadable_there``: not measured, never
parsed loosely.

``read`` is what kernel/wip.py ``read`` returns for a copy on a machine: always the reading kept by the last read
(kernel/machine_fetch.py), also when asked fresh: a GET never runs ssh. When the machine did not answer, it is not
measured, with why, when it was tried, when the machine was last seen, and the last reading as of its time.
"""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Any

from kernel import wip

FILE = "machine_read.json"          # kernel/machine_fetch.py keeps it


def _own_sources(project: Any, changes: list[tuple[str, str]]) -> int:
    """How many changed paths fall under the project's own mapped sources (the names are not kept)."""
    from kernel import native_sources

    try:
        globs = [s.get("glob") for s in native_sources.active(project) if s.get("glob")]
    except (OSError, ValueError, KeyError):
        return 0
    paths = [p for _, p in changes]
    return len({p for g in globs for p in native_sources.matching(paths, str(g))}) if globs and paths else 0


def _last_commit(project: Any, oid: str | None) -> int | None:
    from kernel.lanes import _git

    bare = project.path("repo.git")
    if not oid or not bare.is_dir():
        return None
    out = _git(bare, "log", "-1", "--format=%ct", oid, "--", check=False)
    return int(out) if out.isdigit() else None


def _stamp(epoch: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(epoch))


def said(r: dict[str, Any], machine: str, at: float) -> str:
    """"37 changed files not committed (30 modified, 7 untracked) across src, assets; read over ssh from laptop at
    ...; on main, 2 ahead ... The oldest change's time is not measured over ssh.\""""
    where = wip._where(r).lstrip("; ")
    read = f"read over ssh from {machine} at {_stamp(at)}"
    if not r["changed"]["total"]:
        return f"Nothing uncommitted on {machine}; {read}; {where}."
    work = r["work"]
    piled = {p["area"] for p in r["piles"]}
    worked = [a["area"] for a in r["areas"] if a["area"] not in piled]
    more = f" and {len(worked) - wip.SHOWN_AREAS} more area(s)" if len(worked) > wip.SHOWN_AREAS else ""
    kinds = ", ".join(f"{work[k]} {k}" for k in wip.KINDS if work[k])
    head = (f"{work['total']} changed file{'' if work['total'] == 1 else 's'} not committed ({kinds}) across "
            f"{', '.join(worked[:wip.SHOWN_AREAS])}{more}" if work["total"] else "No work to commit")
    text = f"{head}; {read}; {where}. The oldest change's time is not measured over ssh."
    if r.get("own_sources"):
        text += (f" {r['own_sources']} of them are in its own rules or tests, which Rihmasto reads only once "
                 "committed.")
    for p in r["piles"]:
        text += f" {p['untracked']} untracked files in {p['area']}/ look generated: add {p['area']}/ to .gitignore."
    if r["nudge"]:
        text += " Rihmasto reads committed work only: commit what is ready there so it reads it."
    return text


def not_measured(why: str, **more: Any) -> dict[str, Any]:
    return {"measured": False, "why": why, "said": f"Work in progress is not measured: {why}.", **more}


def take(project: Any, machine: dict[str, Any], path: str, *, runner: Any = None, now: float | None = None,
         force: bool = True) -> dict[str, Any]:
    """Read the work in progress on ``machine`` now: a reading in kernel/wip.py's shape, or not measured with why.
    Returns the machine read's ``verdict`` too."""
    from kernel import machine_ssh as ms

    now = time.time() if now is None else now
    got = ms.run(machine, "status", path, factory=project.factory, runner=runner, force=force)
    if not got["ok"]:
        return not_measured(f"{machine['name']} {ms.words(got['verdict'])}", verdict=got["verdict"])
    heads, changes = wip.parse_status(got["out"])
    if not any(k.startswith("branch.") for k in heads):
        return not_measured(f"{machine['name']} {ms.words('unreadable_there')}", verdict="unreadable_there")
    oid = heads.get("branch.oid")
    r = wip._reading(Path(path), heads, changes, _last_commit(project, oid if oid != "(initial)" else None), now,
                     stat=False)
    r["nudge"] = bool(r["work"]["total"]) and r["work"]["total"] >= wip.LARGE      # by size only: age not known
    r["oid"] = oid if oid and oid != "(initial)" else None
    r["own_sources"] = _own_sources(project, changes)
    r["oldest_change"] = "not measured over ssh"
    r["path"], r["verdict"] = path, "ok"
    r["said"] = said(r, machine["name"], now)
    return r


def _epoch(stamp: Any) -> float | None:
    try:
        return dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _why(name: str, rec: dict[str, Any], seen: Any) -> str:
    """Why the kept reading is not the work in progress now: not read at the last try, or the machine did not answer."""
    from kernel import machine_ssh as ms

    when = str(rec.get("tried"))[:16].replace("T", " ")
    if rec.get("ok"):
        return str((rec.get("wip_now") or {}).get("why") or f"its work in progress was not read at {when} UTC")
    return (f"{name} did not answer at {when} UTC ({ms.words(str(rec.get('verdict') or 'unknown'))}); last seen "
            + (str(seen)[:16].replace("T", " ") + " UTC" if seen else "never"))


def _base(project: Any, rec: dict[str, Any]) -> dict[str, Any]:
    """What every reading of a machine copy says: the machine, how it is read, the folder, when tried and seen."""
    from kernel import machine_copy
    from kernel import machine_ssh as ms

    copy = machine_copy.on_machine(project) or {}
    name = str(copy.get("machine") or "")
    return {"machine": name, "read_over": "ssh", "path": str(copy.get("path") or ""), "tried": rec.get("tried"),
            "last_seen": ms.seen(project.factory, name).get("at") if name else None, "read_at": rec.get("at")}


def read(project: Any, *, now: float | None = None, fresh: bool = False) -> dict[str, Any]:
    """The kept reading of the copy on its machine (never ssh, also with ``fresh``), or not measured with why."""
    rec = project.read(FILE, {}) or {}
    base = _base(project, rec)
    name = base["machine"]
    last = (rec.get("last") or {}).get("wip") or {}
    if not rec.get("tried"):
        return base | not_measured(f"not read yet from {name}: Read now fetches its branches and reads what is not "
                                   "committed there; nothing is written there")
    now_wip = rec.get("wip_now") or {}
    if rec.get("ok") and now_wip.get("measured", True) and last.get("measured"):
        return last | base | {"refresh": "read_now"}
    out = base | not_measured(_why(name, rec, base["last_seen"]), verdict=now_wip.get("verdict") or rec.get("verdict"))
    if last.get("measured"):
        out["last"] = last | {"as_of": (rec.get("last") or {}).get("at")}
    return out


__all__ = ["FILE", "not_measured", "read", "said", "take"]
