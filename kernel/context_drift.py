"""How far the code moved since Rihma read it (FR-CTX2-AC-2, docs/guides/context-and-data.md).

kernel/data_sources.py says a source is behind when it was read before the last sync, and quotes the sync's
"new commits since it was brought in": that counts from the adoption, not from the read, and never sees commits in
the adopted local folder that were not synced yet. ``drift(project)`` counts both, read-only:

- ``head``: the revision Rihmasto's own copy (``repo.git``) is at: its upstream default branch, else the baseline,
  else HEAD;
- ``sources``: for each source read at a revision (the folder map through the inventory's revision, the structure
  scan, the own plans, the assessment, the inventory), ``commits_since``: ``git rev-list --count <rev>..<head>`` in
  ``repo.git``, and one plain line;
- ``folder``: the adopted local folder's commits not in Rihmasto's copy, ``git rev-list --count <head>..HEAD`` run in
  the folder only when the copy's head is an ancestor of the folder's HEAD (``merge-base --is-ancestor``); else it
  works on a branch of its own. A folder that is missing, or an address on another machine, is "not reachable
  here", never an error.

Every git call goes through kernel/material_git.py ``git`` (no optional locks, 15 seconds at most) and is one of
rev-parse, rev-list or merge-base: nothing is fetched or changed. A git failure says not measured, with why. The
answer is kept for ``KEEP_S`` keyed on the project, the copy's head, the folder's HEAD and the sources' revisions.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from kernel.data_sources import plural as _n

KEEP_S = 600.0
TIMEOUT = 15
REVISIONED = ("material", "structure", "own_plans", "assessment", "inventory")
_KEPT: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}
_LOCK = threading.Lock()


def _git(folder: Path | str, *args: str) -> str | None:
    from kernel import material_git

    out = material_git.git(folder, *args, timeout=TIMEOUT)
    return out.strip() if out is not None else None


def mirror_rev(project: Any) -> str | None:
    """The commit Rihmasto's copy of the project is at (read-only rev-parse), or None without a copy."""
    bare = project.path("repo.git")
    if not bare.is_dir():
        return None
    adopted = project.read("adopted.json", None) or {}
    branch = adopted.get("default_branch") if isinstance(adopted, dict) else None
    for ref in (f"refs/remotes/upstream/{branch}" if branch else None,
                adopted.get("baseline") if isinstance(adopted, dict) else None, "HEAD"):
        if ref and (rev := _git(bare, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}")):
            return rev
    return None


def local_folder(project: Any) -> str | None:
    """The adopted (or attached) project's own folder on this machine, as recorded; None for one built here."""
    from kernel.project_origin import is_address

    meta = project.meta
    if meta.get("source_kind") == "attached":
        where = (meta.get("attached") or {}).get("repo")
    else:
        adopted = project.read("adopted.json", None) or {}
        where = (adopted.get("source") if isinstance(adopted, dict) else None) or meta.get("upstream")
    return None if not where or is_address(str(where)) else str(where)


def _folder(project: Any, head: str | None) -> dict[str, Any]:
    from kernel.kept_answers import head as folder_head

    where = local_folder(project)
    meta_adopted = project.meta.get("source_kind") in ("adopted", "attached") or project.path("adopted.json").exists()
    if not meta_adopted:
        return {"path": None, "ahead": None, "said": "built here: there is no folder of its own to compare"}
    if where is None:
        return {"path": None, "ahead": None, "said": "its code lives at an address, not in a folder here: not "
                                                     "reachable here"}
    path = Path(where)
    if not path.is_dir():
        return {"path": where, "ahead": None, "said": "its folder is not reachable here (missing, or on another "
                                                      "machine)"}
    if head is None:
        return {"path": where, "ahead": None, "said": "not measured: Rihmasto's copy has no commit to compare with"}
    at = folder_head(path)
    if not at:
        return {"path": where, "ahead": None, "said": "not measured: its folder has no commit"}
    if at == head:
        return {"path": where, "ahead": 0, "head": at, "said": "its folder is at the same commit as Rihmasto's copy"}
    if _git(path, "merge-base", "--is-ancestor", head, "HEAD") is None:
        behind = _git(project.path("repo.git"), "rev-list", "--count", f"{at}..{head}") \
            if _git(project.path("repo.git"), "merge-base", "--is-ancestor", at, head) is not None else None
        if behind and behind.isdigit():
            return {"path": where, "ahead": 0, "behind": int(behind), "head": at,
                    "said": f"its folder is {_n(int(behind), 'commit')} behind Rihmasto's copy: pull it there"}
        return {"path": where, "ahead": None, "head": at,
                "said": "its folder works on a branch of its own (Rihmasto's copy is not behind it in a line)"}
    raw = _git(path, "rev-list", "--count", f"{head}..HEAD")
    if not raw or not raw.isdigit():
        return {"path": where, "ahead": None, "head": at, "said": "not measured: git could not count its commits"}
    n = int(raw)
    return {"path": where, "ahead": n, "head": at,
            "said": f"its folder is {_n(n, 'commit')} ahead of Rihmasto's copy: sync it" if n else
            "its folder holds nothing Rihmasto's copy has not"}


def _since(bare: Path, rev: str, head: str) -> dict[str, Any]:
    if head.startswith(rev[:12]) or rev.startswith(head[:12]):
        return {"commits_since": 0, "said": "fresh: read at the commit the code is at"}
    raw = _git(bare, "rev-list", "--count", f"{rev}..{head}")
    if not raw or not raw.isdigit():
        return {"commits_since": None, "state": "not_measured",
                "said": f"not measured: the revision it was read at ({rev[:12]}) is not in Rihmasto's copy"}
    n = int(raw)
    return {"commits_since": n, "said": f"behind {_n(n, 'commit')} since read" if n else
            "fresh: no commit since it was read"}


def _measure(project: Any, head: str | None, revisions: dict[str, str]) -> dict[str, Any]:
    bare = project.path("repo.git")
    sources = {}
    for sid, rev in revisions.items():
        row: dict[str, Any] = {"revision": rev}
        if head is None:
            row |= {"commits_since": None, "state": "not_measured", "said": "not measured: no copy of its code here"}
        else:
            row |= _since(bare, rev, head)
        sources[sid] = row
    return {"head": head, "sources": sources, "folder": _folder(project, head)}


def revisions(project: Any) -> dict[str, str]:
    """The revision each source was read at (kernel/data_sources.py rows), for the sources read at one."""
    from kernel import data_sources

    return {r["id"]: str(r["revision"]) for r in data_sources.sources(project)
            if r["id"] in REVISIONED and r.get("present") and r.get("revision")}


def drift(project: Any, *, fresh: bool = False) -> dict[str, Any]:
    """How far the code moved since each source was read, and whether the local folder holds more (kept KEEP_S)."""
    from kernel.kept_answers import head as folder_head

    head = mirror_rev(project)
    revs = revisions(project)
    where = local_folder(project)
    key = (str(project.factory.home), project.pid, head, folder_head(where) if where and Path(where).is_dir()
           else None, tuple(sorted(revs.items())))
    now = time.monotonic()
    with _LOCK:
        kept = _KEPT.get(key)
    if kept and not fresh and now - kept[0] <= KEEP_S:
        return kept[1]
    out = _measure(project, head, revs)
    with _LOCK:
        if len(_KEPT) > 256:
            _KEPT.clear()
        _KEPT[key] = (now, out)
    return out


def forget() -> None:
    with _LOCK:
        _KEPT.clear()


__all__ = ["KEEP_S", "drift", "forget", "local_folder", "mirror_rev", "revisions"]
