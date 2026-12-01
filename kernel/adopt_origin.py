"""An adopted project's code read from its origin, not only from the folder it was adopted from (FR-RPJ1).

A project is often adopted from a clone on this computer whose own origin is elsewhere: a folder on a GPU machine
over ssh (``gpu-box:work/agents``) or a hosted repository. Nothing updates that clone, so reading only it would
never see the commits made where the work happens. Here, by rule:

- **refresh**: Rihmasto's own mirror (``repo.git``) fetches the origin too, read-only (a fetch-only remote whose
  push address is not a transport, ssh in batch mode with a short connect limit, no credential helper), and the
  upstream's branches move forward to the origin's where the origin is ahead (never back, never across a fork).
  The person's own folders are never touched. When the origin does not answer, the mirror keeps what it held and
  the record says when it was tried and why it failed; it is tried again after ``RETRY_S``, not on every poll;
- **said**: one honest line for the views and Ask Rihma: fetched from the origin at a time, never fetched from it
  (only the local copy, with its newest commit's date), or the origin did not answer (when, why, and the copy's
  date). A read is never called fresh: it says when it happened.

The record is ``adopted.json`` ``origin_read``: ``{url, ok, tried, at (the last fetch that worked), why, ahead}``.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

REMOTE = "origin"
SSH = "ssh -o BatchMode=yes -o ConnectTimeout=10"
RETRY_S = 15 * 60          # an origin that did not answer is tried again after this, not on every poll
TIMEOUT = 120
WHY_MAX = 300              # what git or ssh said, cut at a word


def remote(project: Any) -> dict[str, Any] | None:
    """The origin the project's code really comes from, when it was adopted from its last commit in a folder on this
    computer whose origin is an address (a machine over ssh, a hosted repository); else None."""
    from kernel import project_origin

    a = project.read("adopted.json", None) or {}
    url, source = str(a.get("origin") or ""), str(a.get("source") or "")
    taken_from_folder = (a.get("source_kind") in (None, "path", "folder") and (a.get("took") or "commit") == "commit"
                         and bool(source) and not project_origin.is_address(source))
    if not taken_from_folder or not project_origin.is_address(url):
        return None
    return project_origin.classify(url, factory=project.factory)


def _ref(bare: Path, ref: str) -> str | None:
    from kernel.lanes import _git

    return _git(bare, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}", check=False) or None


def _set_remote(bare: Path, url: str) -> None:
    """The origin as a fetch-only remote of the mirror (its push address is not a transport), ssh never prompting."""
    from kernel.adopt import NO_PUSH
    from kernel.lanes import _git

    have = _git(bare, "config", "--get", f"remote.{REMOTE}.url", check=False)
    if have != url:
        _git(bare, "remote", "set-url" if have else "add", REMOTE, url)
    for key, value in (("pushurl", NO_PUSH), ("fetch", f"+refs/heads/*:refs/remotes/{REMOTE}/*"),
                       ("tagOpt", "--no-tags")):
        _git(bare, "config", f"remote.{REMOTE}.{key}", value)
    _git(bare, "config", "core.sshCommand", SSH)


def catch_up(bare: Path) -> int:
    """Move each upstream branch forward to the origin's where the origin is ahead of it (or the upstream lacks it);
    never back, never across a fork. Returns how many moved."""
    from kernel.lanes import _git

    moved = 0
    heads = _git(bare, "for-each-ref", "--format=%(refname:strip=3) %(objectname)", f"refs/remotes/{REMOTE}",
                 check=False)
    for line in heads.splitlines():
        name, _, sha = line.partition(" ")
        if not sha or name == "HEAD":
            continue
        up = _ref(bare, f"refs/remotes/upstream/{name}")
        if up is None or (up != sha and _ancestor(bare, up, sha)):
            _git(bare, "update-ref", f"refs/remotes/upstream/{name}", sha)
            moved += 1
    return moved


def _ancestor(bare: Path, older: str, newer: str) -> bool:
    import subprocess

    from kernel.lanes import _git

    try:
        _git(bare, "merge-base", "--is-ancestor", older, newer)
    except (RuntimeError, subprocess.SubprocessError):
        return False
    return True


def _waiting(rec: dict[str, Any], now: dt.datetime) -> bool:
    """Whether an origin that did not answer is still within its retry wait."""
    if rec.get("ok") or not rec.get("tried"):
        return False
    try:
        tried = dt.datetime.fromisoformat(str(rec["tried"]).replace("Z", "+00:00"))
    except ValueError:
        return False
    return (now - tried).total_seconds() < RETRY_S


def refresh(project: Any, *, timeout: int = TIMEOUT, force: bool = False) -> dict[str, Any] | None:
    """Fetch the origin into the mirror (read-only) and move the upstream forward to it; record what happened in
    ``adopted.json``. None when the project has no such origin. A person's sync (``force``) always tries."""
    from kernel import adopt

    org = remote(project)
    if org is None:
        return None
    bare = project.path("repo.git")
    a = project.read("adopted.json") or {}
    rec = dict(a.get("origin_read") or {}) | {"url": org["url"]}
    stamp = project.factory.clock.stamp()
    now = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not force and _waiting(rec, now):
        catch_up(bare)
        return rec | {"skipped": True}
    try:
        _set_remote(bare, org["url"])
        adopt._net(bare, "fetch", "-q", "--prune", REMOTE, timeout=timeout)
        rec |= {"ok": True, "tried": stamp, "at": stamp, "why": None}
        project.log("origin_fetched", {"url": org["url"]})
    except RuntimeError as exc:
        rec |= {"ok": False, "tried": stamp, "why": _why(str(exc))}
        project.log("origin_unreachable", {"url": org["url"], "why": rec["why"]})
    rec["moved"] = catch_up(bare)
    a["origin_read"] = {k: v for k, v in rec.items() if k != "skipped"}
    project.write("adopted.json", a)
    return rec


def _why(err: str) -> str:
    """Why the origin did not answer, short: what ssh said (its name does not resolve, the connection timed out),
    else git's own reason, else the last line."""
    lines = [x.strip() for x in err.splitlines() if x.strip()]
    said = next((x[x.lower().index("ssh:"):] for x in lines if "ssh:" in x.lower()), None) or \
        next((x.split("fatal:", 1)[1] for x in lines if "fatal:" in x), None)
    said = (said or (lines[-1] if lines else err)).strip()
    return said if len(said) <= WHY_MAX else said[:WHY_MAX].rsplit(" ", 1)[0] + " ..."


def _copy_date(project: Any) -> str | None:
    from kernel.lanes import _git

    a = project.read("adopted.json") or {}
    bare = project.path("repo.git")
    if not bare.is_dir():
        return None
    ref = f"refs/remotes/upstream/{a.get('default_branch') or 'main'}"
    return _git(bare, "log", "-1", "--format=%cI", ref, "--", check=False)[:10] or None


def said(project: Any) -> dict[str, Any] | None:
    """Where the project's code was read from, in one line: fetched from its origin (when), never fetched from it,
    or the origin did not answer (when and why); the local copy's newest commit date said whenever it is all there
    is. None when the project has no origin elsewhere."""
    org = remote(project)
    if org is None:
        return None
    a = project.read("adopted.json") or {}
    rec = a.get("origin_read") or {}
    where = f" ({org.get('host')} over ssh)" if org.get("kind") == "machine" else ""
    copy, url = a.get("source") or "a folder on this computer", org["url"]
    if rec.get("ok"):
        return {"state": "fetched", "at": rec.get("at"), "url": url,
                "line": f"Read from its origin {url}{where}: last fetched {_when(rec.get('at'))}."}
    newest = _copy_date(project)
    dated = f" (its newest commit is from {newest})" if newest else ""
    if rec.get("tried"):
        last = f"; last fetched from there {_when(rec['at'])}" if rec.get("at") else "; never fetched from there"
        return {"state": "unreachable", "at": rec.get("at"), "tried": rec["tried"], "url": url,
                "line": f"Its origin {url}{where} did not answer at {_when(rec['tried'])} ({rec.get('why')}): "
                        f"Rihmasto reads its copy at {copy}{dated}{last}."}
    return {"state": "never", "at": None, "url": url,
            "line": f"Its origin is {url}{where}, but Rihmasto has read only the local copy at {copy}{dated}: "
                    "it was never fetched from there. Sync its code to read the origin."}


def _when(at: Any) -> str:
    return str(at or "")[:16].replace("T", " ") + " UTC" if at else "never"


__all__ = ["REMOTE", "RETRY_S", "catch_up", "refresh", "remote", "said"]
