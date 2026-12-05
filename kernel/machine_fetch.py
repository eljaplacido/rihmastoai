"""Read a project's official copy where it lives, on another machine, read-only (FR-MCH1-AC-3..5, FR-MCH2-AC-4).

kernel/adopt_origin.py's pattern for an origin elsewhere, for the official copy itself:

- **refresh**: under one lock per project, (1) check the folder there (``machine_ssh.run(probe)``), (2) fetch its
  branches into Rihmasto's own mirror, first into ``refs/remotes/reading/*`` (``STAGE``, a fetch-only ssh remote
  whose address is taken from the machines list at each read, so a changed address applies; git's ssh pinned), and
  only when they share history with the project's baseline into ``refs/remotes/upstream/*``: a folder that now
  holds another repository is ``unrelated`` (broken, with the fix) and the mirror keeps the last good branches,
  (3) read what is not committed there
  (kernel/machine_wip.py), (4) record it in ``machine_read.json``. Nothing is written on the machine. Polls share one
  fetch per ``FETCH_S`` and wait ``RETRY_S`` after the machine did not answer; a machine that did not answer in the
  last minute (any project, any process: kernel/machine_seen.py) is not tried again unless a person asked
  (``force``): ten projects on one sleeping laptop cost one timeout per poll. The ledger records only a change: it
  became reachable or its branches moved (``machine_copy_read``), it stopped answering or its verdict changed
  (``machine_copy_unreachable``, the verdict only: ssh's words can hold a host, a user or an IP). When the official
  branch moved, the project's own sources are read again (FR-SRC1), as the watch does;
- **upstream_fetch**: the one hook every existing fetch of the project goes through (a sync, the watch, the
  new-commits trigger, the own-sources read): None when the copy is not on a machine;
- **state** and **said**: what the card, the command line, MCP and Ask Rihma say: read at a time (never "fresh"),
  not read yet, or not measured with the verdict in words, when it was tried, when the machine was last seen, the
  fix for its system and a drafted ask to its agent. Branches and commits are read from the mirror, never the
  machine. A machine that answered about the folder itself (gone, not git, another repository) is ``broken``: that is
  measured, and needs a fix.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

FILE = "machine_read.json"          # per project: the last read and the last good one
LOCK = "machine_fetch.lock"
LIST_MAX, COMMITS_MAX = 20, 10
STAGE = "reading"                   # the mirror's remote a read fetches into first (upstream/* takes it once related)
READ, UNREACHABLE = "machine_copy_read", "machine_copy_unreachable"   # ledger kinds, only on change
ASKED = "machine_copy_read_asked"
STEPS = {"testing": "testing the connection", "fetching": "fetching its branches",
         "reading": "reading what is not committed", "recorded": "recorded"}
_OWN = {"unregistered": "it is not a registered ssh machine any more: register it in Settings, Machines",
        "unrelated": "its history shares nothing with the project's baseline: the folder holds another repository"}


def _limits() -> tuple[int, int]:
    from kernel.adopt_origin import FETCH_S, RETRY_S

    return FETCH_S, RETRY_S


def _when(at: Any) -> str:
    from kernel.adopt_origin import _when as when

    return when(at)


def words(verdict: str) -> str:
    from kernel import machine_ssh

    return _OWN.get(verdict) or machine_ssh.words(verdict)


def _git(project: Any, *args: str) -> str:
    from kernel.lanes import _git as git

    bare = project.path("repo.git")
    return git(bare, *args, check=False) if bare.is_dir() else ""


def _heads(project: Any) -> str:
    return _git(project, "for-each-ref", "--format=%(refname) %(objectname)", "refs/remotes/upstream")


def _default(project: Any) -> str:
    return str((project.read("adopted.json") or {}).get("default_branch") or "main")


def _branch(project: Any, rec: dict[str, Any] | None = None) -> str:
    """The branch checked out there at the last reading, else the project's default branch."""
    wip = (((rec or {}).get("last") or {}).get("wip") or {})
    return str(wip.get("branch") or _default(project))


def _official_head(project: Any) -> str:
    """The head of the branch the project tracks (its default branch), as the mirror holds it: what its own
    sources are read from (kernel/native_history.py ``upstream_ref``)."""
    from kernel.native_history import upstream_ref

    return _git(project, "rev-parse", "-q", "--verify", upstream_ref(project))


def _related(project: Any) -> bool:
    """Whether a branch just fetched into ``STAGE`` shares history with the project's baseline (no baseline
    recorded: nothing to compare, so it is taken)."""
    baseline = str((project.read("adopted.json") or {}).get("baseline") or "")
    if not baseline:
        return True
    refs = _git(project, "for-each-ref", "--format=%(objectname)", f"refs/remotes/{STAGE}").split()
    return any(_git(project, "merge-base", baseline, ref) for ref in refs)


def _publish(project: Any, url: str) -> None:
    """The staged branches become the mirror's ``upstream`` ones (a branch gone there is pruned here too)."""
    from kernel import machine_ssh as ms

    ms.configure_remote(project.path("repo.git"), "upstream", url)
    rows = _git(project, "for-each-ref", "--format=%(refname:strip=3) %(objectname)", f"refs/remotes/{STAGE}")
    staged = dict(line.split(" ", 1) for line in rows.splitlines() if " " in line)
    have = _git(project, "for-each-ref", "--format=%(refname:strip=3)", "refs/remotes/upstream").split()
    for name, sha in staged.items():
        _git(project, "update-ref", f"refs/remotes/upstream/{name}", sha)
    for name in have:
        if name != "HEAD" and name not in staged:
            _git(project, "update-ref", "-d", f"refs/remotes/upstream/{name}")


def _waiting(rec: dict[str, Any], now: dt.datetime) -> bool:
    fetch_s, retry_s = _limits()
    try:
        tried = dt.datetime.fromisoformat(str(rec["tried"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return False
    return (now - tried).total_seconds() < (fetch_s if rec.get("ok") else retry_s)


def refresh(project: Any, *, force: bool = False, runner: Any = None, timeout: int | None = None,
            progress: Callable[[str], None] = lambda step: None) -> dict[str, Any] | None:
    """Read the official copy on its machine now (see the module's docstring). None when it is on this computer.
    Never raises for the machine: what it says is in the record."""
    from kernel import machine_copy
    from kernel import machine_ssh as ms
    from kernel.filelock import LockHeld, locked

    copy = machine_copy.on_machine(project)
    if copy is None or not project.path("repo.git").is_dir():
        return None
    limit = int(timeout or ms.FETCH_S_TIMEOUT)
    try:
        with locked(project.path(LOCK), timeout=limit + 30):
            rec = _refresh(project, copy, force=force, runner=runner, timeout=limit, progress=progress)
    except LockHeld:
        return dict(project.read(FILE, {}) or {}) | {"skipped": True}
    if rec.get("branch_moved"):
        from kernel import native_sources

        native_sources.reread(project, "a new commit")        # its own sources, on a new commit (FR-SRC1)
    return rec


def _try(project: Any, copy: dict[str, Any], *, force: bool, runner: Any, timeout: int,
         progress: Callable[[str], None]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """(what the read said, the work in progress reading or None): probe, fetch, status."""
    from kernel import machine_ssh as ms
    from kernel import machine_wip

    try:
        m = ms.machine_for_read(project.factory, copy["machine"])
    except ms.RemoteRefused as exc:
        return {"ok": False, "verdict": "unregistered", "why": str(exc), "answered": False}, None
    progress(STEPS["testing"])
    got = ms.run(m, "probe", copy["path"], factory=project.factory, runner=runner, force=force)
    if not got["ok"]:
        return {"ok": False, "verdict": got["verdict"], "why": got["why"], "answered": got["answered"]}, None
    progress(STEPS["fetching"])
    bare, url = project.path("repo.git"), ms.git_url(m, copy["path"])
    try:
        ms.configure_remote(bare, STAGE, url)
        ms.fetch(bare, STAGE, machine=m, factory=project.factory, timeout=timeout, force=True)
    except ms.FetchFailed as exc:
        return {"ok": False, "verdict": exc.verdict, "why": str(exc),
                "answered": exc.verdict not in ms.NOT_ANSWERED}, None
    except ms.RemoteRefused as exc:
        return {"ok": False, "verdict": "unregistered", "why": str(exc), "answered": False}, None
    if not _related(project):                   # another repository in that folder: the mirror keeps the last good
        return {"ok": False, "verdict": "unrelated", "why": words("unrelated"), "answered": True}, None
    _publish(project, url)
    progress(STEPS["reading"])
    return {"ok": True, "verdict": "ok", "why": None, "answered": True}, machine_wip.take(
        project, m, copy["path"], runner=runner, force=True)


def _refresh(project: Any, copy: dict[str, Any], *, force: bool, runner: Any, timeout: int,
             progress: Callable[[str], None]) -> dict[str, Any]:
    clock = project.factory.clock
    stamp = clock.stamp()
    was = dict(project.read(FILE, {}) or {})
    if not force and was.get("machine") == copy["machine"] and was.get("path") == copy["path"] \
            and _waiting(was, clock.now()):
        return was | {"skipped": True}
    before, branch_before = _heads(project), _official_head(project)
    said, reading = _try(project, copy, force=force, runner=runner, timeout=timeout, progress=progress)
    same = was.get("machine") == copy["machine"]
    rec = {k: v for k, v in was.items() if k in ("at", "last")} if same else {}
    rec |= {"machine": copy["machine"], "path": copy["path"], "tried": stamp, "ok": said["ok"],
            "verdict": said["verdict"], "why": said["why"], "answered": said["answered"]}
    if said["verdict"] == "not_tried":
        rec |= _not_tried(project, copy["machine"], was if same and was.get("path") == copy["path"] else {})
    after = _heads(project)
    if said["ok"]:
        _read_into(project, rec, reading, stamp, moved=after != before, branches=len(after.splitlines()))
    branch_after = _official_head(project)
    progress(STEPS["recorded"])
    project.write(FILE, rec)
    _log(project, was, rec, moved=after != before)
    return rec | {"moved": after != before, "branch_moved": bool(branch_before and branch_after
                                                                  and branch_before != branch_after)}


def _not_tried(project: Any, name: str, was: dict[str, Any]) -> dict[str, Any]:
    """A read skipped because the machine did not answer a moment ago (another project or process tried it): the
    record keeps what that try found (its verdict, so the fix and the drafted ask stay, and when it was tried), and
    says it was skipped. Never a new verdict: the ledger records only a change."""
    from kernel import machine_ssh

    seen = machine_ssh.seen(project.factory, name)
    if was.get("ok") is False and was.get("verdict") not in (None, "not_tried"):
        own = {k: was.get(k) for k in ("verdict", "why", "answered")}
    elif seen.get("verdict") and seen.get("verdict") not in ("ok", "not_tried"):
        own = {"verdict": seen["verdict"], "why": words(str(seen["verdict"])),
               "answered": seen["verdict"] not in machine_ssh.NOT_ANSWERED}
    else:
        return {"skipped": True}
    return own | {"tried": seen.get("tried") or was.get("tried"), "skipped": True}


def _read_into(project: Any, rec: dict[str, Any], reading: dict[str, Any] | None, stamp: str, *, moved: bool,
               branches: int) -> None:
    """A read that answered: its time, the work in progress reading (when measured) and the branch head."""
    last = dict(rec.get("last") or {})
    measured = bool(reading and reading.get("measured"))
    if measured:
        last["wip"] = {k: v for k, v in (reading or {}).items() if k != "verdict"}
    rec["at"] = stamp
    rec["wip_now"] = {"measured": measured, "why": (reading or {}).get("why"),
                      "verdict": (reading or {}).get("verdict")}
    branch = str((last.get("wip") or {}).get("branch") or _default(project))     # this reading's branch
    head = _git(project, "rev-parse", "-q", "--verify", f"refs/remotes/upstream/{branch}")
    rec["last"] = last | {"at": stamp, "head": head or None, "branches": branches, "moved": moved}


def origin_said(project: Any) -> dict[str, Any] | None:
    """Where its code comes from, said (kernel/adopt_origin.py ``said``), or the machine copy's own words."""
    from kernel import adopt_origin

    return adopt_origin.said(project) or said_as_origin(project)


def _log(project: Any, was: dict[str, Any], rec: dict[str, Any], *, moved: bool) -> None:
    """One ledger record when something changed, naming the machine and never what ssh said."""
    if rec["ok"] and (moved or was.get("ok") is not True):
        project.log(READ, {"machine": rec["machine"], "head": (rec.get("last") or {}).get("head"),
                           "branch": _branch(project, rec), "moved": moved})
    elif not rec["ok"] and rec["verdict"] != "not_tried" and (was.get("ok") is not False
                                                              or was.get("verdict") != rec["verdict"]):
        project.log(UNREACHABLE, {"machine": rec["machine"], "verdict": rec["verdict"]})


def upstream_fetch(project: Any, *, timeout: int, asked: bool = False) -> dict[str, Any] | None:
    """The one hook the existing fetches of a project call (kernel/adopt_sync.py, kernel/native_history.py,
    kernel/automations_actions.py, the check): None when the copy is not on a machine (the caller does what it did);
    else the throttled read, ``{fetched, moved, ok, why, tried, machine, verdict, revision, line}``."""
    rec = refresh(project, force=asked, timeout=timeout)
    if rec is None:
        return None
    name, ok = rec.get("machine"), bool(rec.get("ok"))
    head = str((rec.get("last") or {}).get("head") or "")
    if ok:
        line = (f"read from {name} over ssh at {_when(rec.get('tried'))}: "
                + (f"it moved to {head[:12]}" if rec.get("moved") else "no new commit since the last read"))
    else:
        line = (f"not measured: {name} did not answer ({words(str(rec.get('verdict')))}): read from the revision "
                f"fetched before (last seen {_when(_seen(project, str(name)))})")
    return {"fetched": ok, "moved": bool(rec.get("moved")), "ok": ok, "why": None if ok else words(
        str(rec.get("verdict"))), "tried": rec.get("tried"), "machine": name, "verdict": rec.get("verdict"),
        "revision": head[:12] or None, "line": line, "skipped": bool(rec.get("skipped"))}


def _seen(project: Any, name: str) -> str | None:
    from kernel import machine_ssh

    return machine_ssh.seen(project.factory, name).get("at") if name else None


def _state_of(rec: dict[str, Any]) -> str:
    from kernel.machine_ssh import ANSWERED_THERE

    if not rec.get("tried"):
        return "never"
    if rec.get("ok"):
        return "read"
    return "broken" if rec.get("verdict") in (*ANSWERED_THERE, "unrelated") else "unreachable"


_OWN_FIX = {"unregistered": ["Register the machine in Settings, Machines (reached by ssh), or move the official copy"],
            "unrelated": ["Put the project's own repository back in that folder there (git clone it again)",
                          "Or, when the work now happens elsewhere, move the official copy there (Overview, Official "
                          "copy, Change): a move is checked against the baseline first"]}


def _help(project: Any, name: str, path: str, verdict: str) -> tuple[list[str], dict[str, Any] | None]:
    """The fix for that machine's system and the drafted ask to its agent (sent only on the person's Confirm)."""
    from kernel import machine_ssh, machines, reach

    m = machines.get(project.factory, name) or {"name": name}
    steps = _OWN_FIX.get(verdict) or machine_ssh.fix(verdict, m.get("os") or "unknown", path=path)
    if verdict in reach.VERDICTS:
        return steps, reach.draft_ask(m, {"fix": steps, "verdict": verdict, "tested_from": reach.this_machine()})
    title = project.meta.get("title") or project.pid
    text = (f"Rihmasto cannot read {title} at {path} on {name}: {words(verdict)}. Please, on {name}:\n"
            + "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)))
    return steps, {"to": (m.get("agents") or ["agent"])[0], "machine": name, "text": text,
                   "why": f"so Rihmasto reads {title}'s official copy on {name}",
                   "expects": "done, or the exact error you see at the step that fails",
                   "source": {"machine_copy": verdict, "machine": name, "project": project.pid}}


def _mirror_reads(project: Any, branch: str) -> tuple[list[str], list[dict[str, str]]]:
    refs = _git(project, "for-each-ref", "--format=%(refname:strip=3)", "refs/remotes/upstream").split()
    names = [r for r in refs if r != "HEAD" and not r.startswith("-")][:LIST_MAX]
    log = _git(project, "log", "-n", str(COMMITS_MAX), "--format=%h%x09%cI%x09%s",
               f"refs/remotes/upstream/{branch}", "--") if branch in refs else ""
    commits = []
    for line in log.splitlines():
        sha, _, rest = line.partition("\t")
        at, _, subject = rest.partition("\t")
        commits.append({"sha": sha, "at": at, "subject": subject[:200]})
    return names, commits


def state(project: Any) -> dict[str, Any]:
    """The official copy's read state (see the module's docstring)."""
    from kernel import machine_copy

    copy = machine_copy.official(project)
    if not copy["machine"]:
        return {"state": "here", "machine": None, "path": copy["path"], "said": said(project), "fix": [],
                "draft": None, "branches": [], "commits": [], "wip": None}
    rec = project.read(FILE, {}) or {}
    if rec.get("machine") != copy["machine"] or rec.get("path") != copy["path"]:
        rec = {}
    st = _state_of(rec)
    verdict = str(rec.get("verdict") or "")
    steps, draft = _help(project, copy["machine"], copy["path"], verdict) if st in ("unreachable", "broken") \
        else ([], None)
    branch = _branch(project, rec)
    names, commits = _mirror_reads(project, branch)
    wip = (rec.get("last") or {}).get("wip")
    head = {k: (wip or {}).get(k) for k in ("branch", "tracking", "ahead", "behind")} | {
        "oid": (rec.get("last") or {}).get("head")}
    return {"state": st, "machine": copy["machine"], "path": copy["path"], "tried": rec.get("tried"),
            "at": rec.get("at"), "last_seen": _seen(project, copy["machine"]), "verdict": verdict or None,
            "verdict_words": words(verdict) if verdict and verdict != "ok" else None, "said": said(project),
            "fix": steps, "draft": draft, "head": head, "branches": names, "commits": commits[:5], "wip": wip,
            "measured": st == "read" or st == "broken"}


def said(project: Any) -> str:
    """One honest line: read from the machine at a time (never "fresh"), not read yet, or not measured and why."""
    from kernel import machine_copy

    copy = machine_copy.official(project)
    if not copy["machine"]:
        return f"Its official copy is on this computer, at {copy['path'] or 'the folder it was brought in from'}."
    name, path = copy["machine"], copy["path"]
    rec = project.read(FILE, {}) or {}
    st = _state_of(rec if rec.get("machine") == name and rec.get("path") == path else {})
    if st == "never":
        return f"Its official copy is on {name} at {path}: not read yet. Read now fetches its branches and reads " \
               "what is not committed there; nothing is written there."
    if st == "read":
        return f"Read from {name} ({path}) over ssh at {_when(rec.get('tried'))}."
    seen = _seen(project, name)
    last = f"; the last reading is from {_when(rec.get('at'))}" if rec.get("at") else "; it was never read"
    if st == "broken":
        return (f"{name} answered at {_when(rec.get('tried'))}, but {words(str(rec.get('verdict')))}: it needs a "
                f"fix{last}.")
    return (f"Not measured: {name} did not answer at {_when(rec.get('tried'))} ({words(str(rec.get('verdict')))}); "
            f"last seen {_when(seen)}{last}.")


def said_as_origin(project: Any) -> dict[str, Any] | None:
    """kernel/adopt_origin.py ``said``'s shape for a copy on a machine (upstream_chat, data_sources), else None."""
    from kernel import machine_copy

    copy = machine_copy.on_machine(project)
    if copy is None:
        return None
    rec = project.read(FILE, {}) or {}
    st = _state_of(rec)
    url = f"{copy['machine']}:{copy['path']}"
    state_ = {"read": "fetched", "never": "never"}.get(st, "unreachable")
    return {"state": state_, "at": rec.get("at"), "tried": rec.get("tried"), "url": url, "machine": copy["machine"],
            "line": said(project)}


__all__ = ["ASKED", "FILE", "READ", "STEPS", "UNREACHABLE", "refresh", "said", "said_as_origin", "state",
           "upstream_fetch", "words"]
