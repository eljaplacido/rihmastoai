"""An adopted project's code read from its origin, not only from the folder it was adopted from (FR-RPJ1).

A project is often adopted from a clone on this computer whose own origin is elsewhere: a folder on another machine
over ssh (``buildbox:work/agents``) or a hosted repository. Nothing updates that clone, so reading only it would
never see the commits made where the work happens. Here, by rule:

- **refresh**: Rihmasto's own mirror (``repo.git``) fetches the origin too, read-only (a fetch-only remote whose
  push address is not a transport, ssh in batch mode with a short connect limit, no credential helper), and the
  upstream's branches move forward to the origin's where the origin is ahead (never back, never across a fork).
  The person's own folders are never touched. When the origin does not answer, the mirror keeps what it held and
  the record says when it was tried and why it failed; it is tried again after ``RETRY_S``, not on every poll. One
  that answers is fetched at most once per ``FETCH_S`` however many automations poll it (one lock, one fetch), and
  the ledger records ``origin_fetched`` or ``origin_unreachable`` only when the origin's branches moved or whether it
  answers changed (sweep SW-adopt-data-4);
- **newest**: the head a branch has where the code is newest, the origin's when it is ahead of the local clone's,
  so a read never goes back to a stale clone between an upstream fetch and the catch-up;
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
FETCH_S = 4 * 60           # one that answers is fetched at most this often by the polls (a person's sync always)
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


def _since(rec: dict[str, Any], now: dt.datetime) -> float | None:
    """Seconds since the origin was last tried, or None."""
    try:
        tried = dt.datetime.fromisoformat(str(rec["tried"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return None
    return (now - tried).total_seconds()


def _waiting(rec: dict[str, Any], now: dt.datetime) -> bool:
    """Whether a poll leaves the origin alone now: one that did not answer within its retry wait, one that answered
    within FETCH_S (the other automations polling the same origin share that fetch)."""
    since = _since(rec, now)
    if since is None:
        return False
    return since < (FETCH_S if rec.get("ok") else RETRY_S)


def _heads(bare: Path) -> str:
    from kernel.lanes import _git

    return _git(bare, "for-each-ref", "--format=%(refname) %(objectname)", f"refs/remotes/{REMOTE}", check=False)


def newest(bare: Path, branch: str) -> str | None:
    """The branch's head where its code is newest: the origin's when the upstream (the local clone's, as last fetched)
    is behind it, else the upstream's. Never across a fork."""
    up = _ref(bare, f"refs/remotes/upstream/{branch}")
    there = _ref(bare, f"refs/remotes/{REMOTE}/{branch}")
    if there and (up is None or (up != there and _ancestor(bare, up, there))):
        return there
    return up


def refresh(project: Any, *, timeout: int = TIMEOUT, force: bool = False) -> dict[str, Any] | None:
    """Fetch the origin into the mirror (read-only) and move the upstream forward to it; record what happened in
    ``adopted.json``. None when the project has no such origin. A person's sync (``force``) always tries; the polls
    share one fetch per FETCH_S, and a poll that finds another fetch under way waits for it and uses it."""
    from kernel.filelock import LockHeld, locked

    org = remote(project)
    if org is None:
        return None
    try:
        with locked(project.path("origin_fetch.lock"), timeout=timeout + 30):
            return _refresh(project, org, timeout=timeout, force=force)
    except LockHeld:
        catch_up(project.path("repo.git"))
        return dict((project.read("adopted.json") or {}).get("origin_read") or {}) | {"skipped": True}


def _refresh(project: Any, org: dict[str, Any], *, timeout: int, force: bool) -> dict[str, Any]:
    from kernel import adopt

    bare = project.path("repo.git")
    a = project.read("adopted.json") or {}
    was = dict(a.get("origin_read") or {})
    rec = was | {"url": org["url"]}
    stamp = project.factory.clock.stamp()
    now = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not force and _waiting(rec, now):
        catch_up(bare)
        return rec | {"skipped": True}
    before = _heads(bare)
    try:
        _set_remote(bare, org["url"])
        adopt._net(bare, "fetch", "-q", "--prune", REMOTE, timeout=timeout)
        rec |= {"ok": True, "tried": stamp, "at": stamp, "why": None}
    except RuntimeError as exc:
        rec |= {"ok": False, "tried": stamp, "why": _why(str(exc))}
    rec["changed"] = _heads(bare) != before
    _log(project, org["url"], was, rec)
    rec["moved"] = catch_up(bare)
    a["origin_read"] = {k: v for k, v in rec.items() if k not in ("skipped", "changed")}
    project.write("adopted.json", a)
    return rec


def _log(project: Any, url: str, was: dict[str, Any], rec: dict[str, Any]) -> None:
    """One ledger record when something changed: the origin's branches moved, or whether it answers (and why not)."""
    if rec["ok"] and (rec["changed"] or was.get("ok") is not True):
        project.log("origin_fetched", {"url": url})
    elif not rec["ok"] and (was.get("ok") is not False or was.get("why") != rec["why"]):
        project.log("origin_unreachable", {"url": url, "why": rec["why"]})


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


__all__ = ["FETCH_S", "REMOTE", "RETRY_S", "catch_up", "newest", "refresh", "remote", "said"]
