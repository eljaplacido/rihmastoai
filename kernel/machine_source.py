"""Adopting a project from a folder on another machine: the source ``machine:<name>:<path>`` (FR-MCH2-AC-1, AC-2).

A person adopts the copy where the work happens (``machine:laptop:C:/work/game``) without cloning it here by hand.
The machine is one of the machines list's ssh machines (the list is the allow-list; its address is never in a
record); the path is checked by kernel/machine_ssh.py ``remote_path``.

- ``checked``: the syntax only (no factory), so kernel/adopt.py ``check_source`` can accept it first;
- ``probe``: read-only, records nothing but when the machine was seen: it is a git working copy's top folder, its
  branch and head, its own origin (credentials out), how many files are not committed. The New project dialog's
  Check, ``rihmasto official-copy probe`` and Ask Rihma's "check /srv/app on build-server" say it;
- ``taking``: what adoption takes from it, a developer's or IT's act (``require_user``, C14): its last commit only (a
  snapshot, its working copy or documents over ssh are refused with why), its origin and the uncommitted counts left
  out;
- ``mirror``: Rihmasto's bare mirror, its ``upstream`` a fetch-only ssh remote configured BEFORE the first fetch, the
  fetch through the pinned ssh (``machine_ssh.fetch``), main at the copy's current branch.

The label recorded is ``laptop:C:/work/game``: the machine's name, never its address. It matches kernel/
project_origin.py ``SCP``, so where-it-lives reads it as on machine ``laptop`` already.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

PREFIX = "machine:"


def _refused(text: str) -> Exception:
    from kernel.adopt import AdoptionRefused

    return AdoptionRefused(text)


def is_machine(text: Any) -> bool:
    return str(text or "").strip().startswith(PREFIX)


def parse(text: str) -> tuple[str, str]:
    """(name, path) of ``machine:<name>:<path>``; AdoptionRefused when it is not that."""
    from kernel import machine_ssh, machines

    body = str(text or "").strip()[len(PREFIX):]
    name, sep, path = body.partition(":")
    name = name.strip().lower()
    if not sep or not machines.NAME.match(name):
        raise _refused("a source on another machine is machine:<name>:<path>, the name as in Settings, Machines "
                       "(machine:laptop:C:/work/game)")
    try:
        return name, machine_ssh.remote_path(path)
    except machine_ssh.RemoteRefused as exc:
        raise _refused(str(exc)) from None


def checked(text: str) -> str:
    """``machine:<name>:<path>`` with the path normalised (syntax only)."""
    name, path = parse(text)
    return f"{PREFIX}{name}:{path}"


def label(text: str) -> str:
    """``laptop:C:/work/game``: the machine's name and the path, never its address."""
    name, path = parse(text)
    return f"{name}:{path}"


def _clean(url: str | None) -> str | None:
    from kernel.material_git import _clean_url

    return _clean_url(url) if url and url.strip() else None


def origin_of(factory: Any, m: dict[str, Any], path: str, *, runner: Any = None) -> str | None:
    """The copy's own origin there (its GitHub repository, say), credentials taken out; None without one."""
    from kernel import machine_ssh as ms

    got = ms.run(m, "origin", path, factory=factory, runner=runner, force=True)
    line = got["out"].decode("utf-8", "replace").strip().splitlines() if got["ok"] else []
    return _clean(line[0]) if line else None


def _counts(raw: bytes) -> dict[str, Any]:
    from kernel import wip

    heads, changes = wip.parse_status(raw)
    untracked = sum(1 for kind, _ in changes if kind == "untracked")
    oid = heads.get("branch.oid")
    return {"branch": wip._branch(heads)["branch"], "head": oid if oid and oid != "(initial)" else None,
            "changed": len(changes), "left_out": {"uncommitted": len(changes) - untracked, "untracked": untracked}}


def _not_answered(factory: Any, m: dict[str, Any], path: str, got: dict[str, Any]) -> dict[str, Any]:
    from kernel import machine_ssh as ms
    from kernel import reach

    verdict = got["verdict"]
    steps = ms.fix(verdict, m.get("os") or "unknown", path=path)
    out = {"ok": False, "machine": m["name"], "path": path, "verdict": verdict, "measured": got["measured"],
           "said": f"{m['name']}: {ms.words(verdict)}.", "fix": steps, "why": got.get("why"), "tried": got["tried"],
           "last_seen": ms.seen(factory, m["name"]).get("at"), "draft": None}
    if verdict in reach.VERDICTS:
        out["draft"] = reach.draft_ask(m, {"fix": steps, "verdict": verdict, "tested_from": reach.this_machine()})
    return out


def probe(factory: Any, name: str, path: str, *, runner: Any = None) -> dict[str, Any]:
    """Check a folder on a machine, read-only: ``{ok, verdict, said, fix, draft, branch, head, origin, changed}``.
    A machine or a path this module will not read is ``refused`` with why."""
    from kernel import machine_ssh as ms

    try:
        m = ms.machine_for_read(factory, name)
        clean = ms.remote_path(path)
    except ms.RemoteRefused as exc:
        return {"ok": False, "machine": name, "path": path, "verdict": "refused", "measured": False,
                "said": str(exc), "fix": [], "draft": None}
    got = ms.run(m, "probe", clean, factory=factory, runner=runner, force=True)
    if not got["ok"]:
        return _not_answered(factory, m, clean, got)
    status = ms.run(m, "status", clean, factory=factory, runner=runner, force=True)
    if not status["ok"]:
        return _not_answered(factory, m, clean, status)
    seen = _counts(status["out"])
    origin = origin_of(factory, m, clean, runner=runner)
    branch = seen["branch"] or "a detached commit"
    head = f" at {seen['head'][:12]}" if seen["head"] else ""
    said = (f"{m['name']}:{clean} is a git working copy on {branch}{head}; {seen['changed']} file(s) not committed"
            + (f"; its own origin is {origin}" if origin else "; it has no origin of its own") + ". Nothing was "
            "written there.")
    return {"ok": True, "machine": m["name"], "os": m.get("os") or "unknown", "path": clean, "verdict": "ok",
            "measured": True, "said": said, "fix": [], "draft": None, "branch": seen["branch"], "head": seen["head"],
            "origin": origin, "changed": seen["changed"], "left_out": seen["left_out"], "tried": got["tried"]}


def require_user(kind: str, persona: str) -> None:
    """A source on another machine reads it over ssh with this computer's keys: a per-project use of a registered
    machine (C14), so a developer's or IT's act (``machine_ssh.may_use``); AdoptionRefused for anyone else."""
    from kernel import machine_ssh

    if kind == "machine" and not machine_ssh.may_use(persona):
        raise _refused("adopting from another machine reads it over ssh with this computer's keys: a developer or IT "
                       f"does that, not {str(persona or 'this persona').replace('_', ' ')}. Switch persona, or ask "
                       "one of them; nothing was run there")


def taking(factory: Any, text: str, *, working_copy: bool, documents: bool, persona: str,
           runner: Any = None) -> tuple[str, dict[str, Any]]:
    """What an adoption from ``machine:<name>:<path>`` takes: its last commit, its own origin and the uncommitted
    counts it leaves out. Refused when the persona may not use a machine (``require_user``), and when the folder does
    not answer as a top folder of a git working copy."""
    require_user("machine", persona)
    if working_copy or documents:
        raise _refused("a snapshot over ssh is not read: commit it there (or ask the agent there to), then adopt its "
                       "last commit from the machine")
    name, path = parse(text)
    got = probe(factory, name, path, runner=runner)
    if not got["ok"]:
        raise _refused(f"{got['said']} " + " ".join(got.get("fix") or [])[:300])
    return "commit", {"origin": got.get("origin"), "left_out": got.get("left_out"),
                      "machine_branch": got.get("branch")}


def git_url(factory: Any, text: str) -> str:
    from kernel import machine_ssh as ms

    name, path = parse(text)
    try:
        return ms.git_url(ms.machine_for_read(factory, name), path)
    except ms.RemoteRefused as exc:
        raise _refused(str(exc)) from None


def fetcher(factory: Any, text: str, branch: str | None) -> dict[str, Any]:
    """What ``mirror`` needs for an adoption from ``text``: the machine row, the factory, the copy's branch."""
    from kernel import machine_ssh as ms

    name, _ = parse(text)
    return {"machine": ms.machine_for_read(factory, name), "factory": factory, "branch": branch}


def mirror(dest: Path, location: str, how: dict[str, Any], *, timeout: int) -> tuple[str, str]:
    """kernel/adopt.py ``_mirror`` for a machine: (default branch, baseline revision)."""
    from kernel import adopt
    from kernel import machine_ssh as ms
    from kernel.lanes import _git

    dest.parent.mkdir(parents=True, exist_ok=True)
    _git(dest.parent, "init", "-q", "--bare", "-b", "main", dest.name)
    ms.configure_remote(dest, "upstream", location)            # before the first fetch: ssh pinned, fetch-only
    try:
        ms.fetch(dest, "upstream", machine=how["machine"], factory=how["factory"], timeout=timeout, force=True)
    except ms.FetchFailed as exc:
        raise _refused(f"{how['machine']['name']} could not be fetched from: {ms.words(exc.verdict)} ({exc})") \
            from None
    branches = _git(dest, "for-each-ref", "--format=%(refname:strip=3)", "refs/remotes/upstream").split()
    if not branches:
        raise adopt.AdoptionRefused("the source has no branch with commits")
    wanted = how.get("branch")          # the copy's current branch; no ls-remote (it would leave the pinned ssh)
    branch = wanted if wanted in branches else next((b for b in ("main", "master", "trunk", "develop")
                                                     if b in branches), sorted(branches)[0])
    baseline = _git(dest, "rev-parse", f"refs/remotes/upstream/{branch}")
    _git(dest, "update-ref", "refs/heads/main", baseline)
    return branch, baseline


def adopted(project: Any, label_: str, *, person: str, persona: str) -> None:
    """After an adoption from a machine: its official copy is that folder (kernel/machine_copy.py)."""
    from kernel import machine_copy

    machine_copy.record_adopted(project, label_, person=person, persona=persona)


__all__ = ["PREFIX", "adopted", "checked", "fetcher", "git_url", "is_machine", "label", "mirror", "origin_of", "parse",
           "probe", "require_user", "taking"]
