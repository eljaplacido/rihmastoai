"""A project's official copy: the folder its work really happens in, on this computer or on another machine (FR-MCH1,
FR-MCH2).

A project adopted or attached from a folder on this computer has its official copy there. When the work happens on a
laptop, a GPU box or a server reached over ssh, the official copy is that machine's folder: Rihmasto reads its
branches, commits and work in progress there (kernel/machine_fetch.py, kernel/machine_wip.py), read-only, over the
person's own ssh (kernel/machine_ssh.py).

- ``official``: where the official copy is (``official_copy.json``; without it, the folder the project was brought in
  from). Reading creates nothing;
- ``set_official``: move it to another machine or back to this computer, signed by a developer or IT (``MOVERS``).
  The target is checked read-only first and fetched into the mirror beside the baseline; a target whose history
  shares nothing with the project's baseline, or that does not answer, is refused. The baseline, the contract, the
  default branch and every record stay; the previous place is kept in the history, and ``official_copy_set`` is
  logged with the machine's name and a short hash of the path (``path_sha``), never the path or the address: a path
  can carry an account's name, and the ledger is append-only (the path itself stays in ``official_copy.json``);
- ``held_by``: which projects' official copies each machine holds, for Settings, Machines (a holder cannot be
  removed until the copy moves).

The record is per project (scope: this project). The machines list it names is platform-wide (kernel/machines.py).
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

FILE = "official_copy.json"         # per project
MOVERS = ("developer", "it")        # who moves a project's official copy (solo: the person holds both)
HISTORY_MAX = 20
SET = "official_copy_set"           # ledger kind
THIS = "this computer"


class CopyRefused(ValueError):
    """A move of the official copy that is not made, with the reason and what to do instead."""


def path_sha(path: Any) -> str | None:
    """What the ledger keeps of a folder: the first 12 hex digits of its sha256, never the path (None for none)."""
    import hashlib

    return hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:12] if path else None


def _brought_from(project: Any) -> tuple[str | None, str | None]:
    """(machine, path) of the folder the project was brought in from, without a record."""
    meta = project.meta
    if meta.get("source_kind") == "attached":
        return None, (meta.get("attached") or {}).get("repo")
    if meta.get("source_kind") != "adopted":
        return None, None
    a = project.read("adopted.json", {}) or {}
    if a.get("source_kind") == "machine":
        name, _, path = str(a.get("source") or "").partition(":")
        return (name or None), (path or None)
    return None, (a.get("source") if a.get("source_kind") in (None, "path") else None)


def official(project: Any) -> dict[str, Any]:
    """Where the official copy is: ``{machine, path, where, since, by, why, history, recorded}``."""
    rec = project.read(FILE, None)
    if isinstance(rec, dict) and rec.get("path"):
        machine = rec.get("machine") or None
        return {"machine": machine, "path": rec["path"], "where": machine or THIS, "since": rec.get("since"),
                "by": rec.get("by"), "why": rec.get("why") or "", "history": list(rec.get("history") or []),
                "recorded": True}
    machine, path = _brought_from(project)
    return {"machine": machine, "path": path, "where": machine or THIS, "since": None, "by": None, "why": "",
            "history": [], "recorded": False}


def on_machine(project: Any) -> dict[str, Any] | None:
    """The official copy when it is on another machine (an adopted project), else None."""
    if project.meta.get("source_kind") != "adopted":
        return None
    copy = official(project)
    return copy if copy["machine"] and copy["path"] else None


def ssh_machines(factory: Any) -> list[dict[str, str]]:
    """The machines a copy may be read from: name and system only, never an address."""
    from kernel import machines

    return [{"name": m["name"], "os": m.get("os") or "unknown"} for m in machines.listed(factory)
            if m.get("reach") == "ssh" and m.get("address")]


def describe(project: Any) -> dict[str, Any]:
    """The card's whole state: where it is, how it was read, who may move it and where to."""
    from kernel import machine_fetch

    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "official": official(project),
            "read": machine_fetch.state(project), "scope": "project", "movers": list(MOVERS),
            "machines": ssh_machines(project.factory), "adopted": project.meta.get("source_kind") == "adopted"}


def _write(project: Any, machine: str | None, path: str, *, person: str, persona: str, why: str,
           history: list[dict[str, Any]]) -> None:
    project.write(FILE, {"machine": machine, "path": path, "since": project.factory.clock.stamp(),
                         "by": {"person": person, "persona": persona}, "why": why[:300],
                         "history": history[-HISTORY_MAX:]})


def record_adopted(project: Any, label: str, *, person: str, persona: str) -> None:
    """After an adoption from a machine: the official copy is that machine's folder (``laptop:C:/work/game``)."""
    name, _, path = label.partition(":")
    _write(project, name, path, person=person, persona=persona, why="adopted from it", history=[])


# -- moving it ----------------------------------------------------------------------------------------------------

def _git(bare: Path, *args: str, check: bool = False) -> str:
    from kernel.lanes import _git as git

    return git(bare, *args, check=check)


def _check_who(person: str, persona: str) -> None:
    from kernel.people import is_person

    if not is_person(person):
        raise CopyRefused(f"{person!r} is not a person: moving a project's official copy is a person's act")
    if persona not in MOVERS:
        raise CopyRefused(f"a developer or IT moves a project's official copy, not {persona.replace('_', ' ')}: "
                          "switch persona, or ask one of them")


def _local_top(path: str) -> str:
    """A folder on this computer that is the top of a git working copy, as git names it; else CopyRefused."""
    folder = Path(path).expanduser()
    if not folder.is_dir():
        raise CopyRefused(f"there is no folder {path} on this computer")
    got = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=folder, capture_output=True, text=True,
                         stdin=subprocess.DEVNULL, timeout=20, check=False)
    top = got.stdout.strip()
    if got.returncode != 0 or not top:
        raise CopyRefused(f"{path} is not a git working copy")
    if Path(top).resolve() != folder.resolve():
        raise CopyRefused(f"{path} is inside a git working copy: give its top folder ({top})")
    return Path(top).resolve().as_posix()


def _target(factory: Any, machine: str | None, path: str, runner: Any) -> tuple[dict[str, Any] | None, str]:
    """The machine (None for this computer) and the path, both checked read-only: it answers, it is a top folder."""
    from kernel import machine_ssh as ms

    if machine is None:
        return None, _local_top(path)
    try:
        m = ms.machine_for_read(factory, machine)
        clean = ms.remote_path(path)
    except ms.RemoteRefused as exc:
        raise CopyRefused(str(exc)) from None
    got = ms.run(m, "probe", clean, factory=factory, runner=runner, force=True)
    if not got["ok"]:
        raise CopyRefused(f"{m['name']} was checked first and the copy was not moved: {ms.words(got['verdict'])}. "
                          + " ".join(ms.fix(got["verdict"], m.get("os") or "unknown", path=clean)[:2]))
    return m, clean


def _fetch_candidate(project: Any, m: dict[str, Any] | None, path: str, timeout: int) -> None:
    from kernel import adopt
    from kernel import machine_ssh as ms

    bare = project.path("repo.git")
    _git(bare, "remote", "remove", "candidate")
    if m is None:
        _git(bare, "remote", "add", "candidate", path, check=True)
        _git(bare, "config", "remote.candidate.pushurl", adopt.NO_PUSH, check=True)
        _git(bare, "config", "remote.candidate.tagOpt", "--no-tags", check=True)
        try:
            adopt._net(bare, "fetch", "-q", "candidate", timeout=timeout)
        except RuntimeError as exc:
            raise CopyRefused(f"the folder could not be read: {str(exc)[:200]}") from None
        return
    ms.configure_remote(bare, "candidate", ms.git_url(m, path))
    try:
        ms.fetch(bare, "candidate", machine=m, factory=project.factory, timeout=timeout, force=True)
    except ms.FetchFailed as exc:
        raise CopyRefused(f"{m['name']} answered the check, but its branches could not be fetched: "
                          f"{ms.words(exc.verdict)}") from None


MIRROR_KEYS = ("core.sshCommand", "protocol.allow", "protocol.ssh.allow", "protocol.file.allow")


def _mirror_config(bare: Path) -> dict[str, str | None]:
    """The mirror-wide settings a machine remote writes (kernel/machine_git.py ``configure_remote``), as they are."""
    return {key: _git(bare, "config", "--get", key) or None for key in MIRROR_KEYS}


def _restore(bare: Path, saved: dict[str, str | None]) -> None:
    """A move not made leaves the mirror's settings as they were: an https upstream keeps fetching."""
    for key, value in saved.items():
        if value is None:
            _git(bare, "config", "--unset-all", key)
        else:
            _git(bare, "config", key, value)


def _related(project: Any) -> bool:
    """Whether a branch of the candidate shares history with the project's baseline."""
    bare = project.path("repo.git")
    baseline = str((project.read("adopted.json") or {}).get("baseline") or "")
    refs = _git(bare, "for-each-ref", "--format=%(objectname)", "refs/remotes/candidate").split()
    return bool(baseline) and any(_git(bare, "merge-base", baseline, ref) for ref in refs)


def _point_upstream(project: Any, m: dict[str, Any] | None, path: str) -> None:
    from kernel import machine_ssh as ms

    bare = project.path("repo.git")
    if m is not None:
        ms.configure_remote(bare, "upstream", ms.git_url(m, path))
        return
    _git(bare, "remote", "set-url", "upstream", path, check=True)
    _git(bare, "remote", "remove", __import__("kernel.machine_fetch", fromlist=["STAGE"]).STAGE)   # no machine read
    for key in ("remote.upstream.uploadpack", "core.sshCommand", "protocol.allow", "protocol.ssh.allow",
                "protocol.file.allow"):
        _git(bare, "config", "--unset-all", key)


def _own_origin(factory: Any, m: dict[str, Any] | None, path: str, runner: Any) -> str | None:
    from kernel import machine_source, material_git

    if m is None:
        return material_git.origin(Path(path))
    return machine_source.origin_of(factory, m, path, runner=runner)


def _record(project: Any, m: dict[str, Any] | None, path: str, origin: str | None, *, person: str,
            persona: str, why: str) -> dict[str, Any]:
    was = official(project)
    label = f"{m['name']}:{path}" if m is not None else path
    a = project.read("adopted.json") or {}
    previous = {"machine": was["machine"], "path": was["path"]}
    history = [*was["history"], previous | {"since": was["since"], "until": project.factory.clock.stamp(),
                                            "by": was["by"], "why": was["why"]}]
    a.update(source=label, source_kind="machine" if m is not None else "path", origin=origin,
             source_history=[*(a.get("source_history") or []), {"source": a.get("source"),
                                                                 "source_kind": a.get("source_kind")}][-HISTORY_MAX:])
    a.pop("origin_read", None)
    project.write("adopted.json", a)
    project.update_meta(upstream=label)
    _write(project, m["name"] if m is not None else None, path, person=person, persona=persona, why=why,
           history=history)
    project.log(SET, {"machine": m["name"] if m is not None else None, "path_sha": path_sha(path),
                      "previous": {"machine": previous["machine"], "path_sha": path_sha(previous["path"])},
                      "person": person, "persona": persona, "why": why[:300]})
    return previous


def set_official(project: Any, machine: str | None, path: str, *, person: str, persona: str, why: str = "",
                 runner: Any = None, timeout: int = 300) -> dict[str, Any]:
    """Make ``machine``:``path`` (``machine`` None: a folder on this computer) the project's official copy, signed."""
    from kernel import machine_fetch, project_origin, wip

    _check_who(person, persona)
    if project.meta.get("source_kind") != "adopted" or not project.path("repo.git").is_dir():
        raise CopyRefused("only an adopted project's official copy moves here (attaching a repository on a machine "
                          "comes later): adopt it from the machine instead")
    m, clean = _target(project.factory, machine or None, path, runner)
    bare, moved = project.path("repo.git"), False
    saved = _mirror_config(bare)
    try:
        _fetch_candidate(project, m, clean, timeout)
        if not _related(project):
            raise CopyRefused("its history shares nothing with the project's baseline: it is another repository, "
                              "so the official copy was not moved")
        origin = _own_origin(project.factory, m, clean, runner)
        _point_upstream(project, m, clean)
        _record(project, m, clean, origin, person=person, persona=persona, why=str(why or ""))
        moved = True
    finally:
        _git(bare, "remote", "remove", "candidate")
        if not moved:
            _restore(bare, saved)
    project_origin.clear_cache()
    wip._cache.clear()
    if m is not None:
        machine_fetch.refresh(project, force=True, runner=runner, timeout=timeout)
    return describe(project)


# -- across projects ----------------------------------------------------------------------------------------------

def last_seen(factory: Any, name: str) -> str | None:
    """When the machine last answered a read (kernel/machine_seen.py), or None."""
    from kernel import machine_ssh

    return machine_ssh.seen(factory, name).get("at")


def held_by(factory: Any) -> dict[str, list[dict[str, Any]]]:
    """Machine name -> the projects whose official copy it holds: ``{project, title, path, last_seen}``."""
    out: dict[str, list[dict[str, Any]]] = {}
    for project in factory.projects():
        try:
            copy = on_machine(project)
        except (OSError, ValueError):
            continue
        if copy:
            out.setdefault(copy["machine"], []).append(
                {"project": project.pid, "title": project.meta.get("title") or project.pid, "path": copy["path"],
                 "last_seen": last_seen(factory, copy["machine"])})
    return out


def part(factory: Any, machine: dict[str, Any]) -> list[dict[str, Any]]:
    """Settings, Machines' line for ``machine`` (kernel/machine_parts.py): the official copies it holds, last seen."""
    if factory is None:            # no home to read: nothing to say of it
        return []
    held = held_by(factory).get(machine.get("name") or "", [])
    seen = last_seen(factory, machine.get("name") or "")
    out: list[dict[str, Any]] = []
    if held:
        names = ", ".join(h["title"] for h in held[:5]) + (f" and {len(held) - 5} more" if len(held) > 5 else "")
        out.append({"key": "copies", "label": "Holds the official copy of", "value": names, "tone": "info",
                    "href": f"#/p/{held[0]['project']}/overview"})
    if held or seen:
        out.append({"key": "seen", "label": "Last seen", "value": (str(seen)[:16].replace("T", " ") + " UTC")
                    if seen else "not seen yet", "tone": "neutral" if seen else "warning", "href": None})
    return out


__all__ = ["FILE", "MOVERS", "SET", "CopyRefused", "describe", "held_by", "last_seen", "official", "on_machine",
           "part", "path_sha", "record_adopted", "set_official", "ssh_machines"]
