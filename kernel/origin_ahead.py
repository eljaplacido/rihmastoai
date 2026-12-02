"""Read an adopted project where its code is newest: the fetched origin when the local clone is behind it (FR-STA1,
FR-GNP1; sweep SW-board-1).

A project adopted from a local clone whose origin is a machine over ssh has Rihmasto's mirror fetched from that
origin (kernel/adopt_origin.py), while nothing updates the clone. A scan and the Gnomon posture that read only the
clone said "0 active in the last 7 days" and pointed at `.gnomon/` files the origin had changed since. By rule:

- ``ahead``: the origin's head of the tracked branch, as last fetched, when the commit the local clone has checked
  out is an ancestor of it (behind, never across a fork), with how many commits behind and one line saying so; None
  when the clone is as new or newer, works on a branch of its own, or the project has no origin elsewhere;
- ``folders``: the folders a scan reads, with the clone replaced by Rihmasto's mirror at that head (its label says
  fetched from the origin), so its activity, work lists and `.gnomon/` files are the origin's.

The clone is only read (git without optional locks); nothing is written there.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _local_head(folder: str) -> str | None:
    """The commit the clone has checked out: a clone working on a branch of its own is never called behind."""
    from kernel.material_git import git

    if not folder or not Path(folder).is_dir():
        return None
    out = git(Path(folder), "rev-parse", "--verify", "-q", "HEAD^{commit}", timeout=15)
    return out.strip() if out else None


def ahead(project: Any) -> dict[str, Any] | None:
    """The fetched origin's head when the local clone is behind it: {rev, behind, branch, folder, line}; else None."""
    from kernel import adopt_origin
    from kernel.lanes import _git

    org = adopt_origin.remote(project)
    if org is None:
        return None
    a = project.read("adopted.json") or {}
    bare, branch, folder = project.path("repo.git"), str(a.get("default_branch") or "main"), str(a.get("source") or "")
    there = adopt_origin._ref(bare, f"refs/remotes/{adopt_origin.REMOTE}/{branch}") if bare.is_dir() else None
    local = _local_head(folder)
    if not there or not local or local == there or adopt_origin._ref(bare, local) is None \
            or not adopt_origin._ancestor(bare, local, there):
        return None
    behind = int(_git(bare, "rev-list", "--count", f"{local}..{there}", check=False) or 0)
    at = str((a.get("origin_read") or {}).get("at") or "")[:16].replace("T", " ")
    line = (f"The local copy at {folder} is {behind} commit(s) behind its origin {org['url']}"
            + (f", fetched {at} UTC" if at else "") + ": Rihmasto read the fetched origin; pull there before editing.")
    return {"rev": there, "behind": behind, "branch": branch, "folder": folder, "line": line}


def folders(project: Any, rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str | None]:
    """The scan's folders with the local clone read at the fetched origin's head when it is behind, and the line
    that says so (else the rows as they are and None)."""
    got = ahead(project)
    if got is None:
        return rows, None
    key = str(Path(got["folder"]).resolve()).lower()
    out = []
    for f in rows:
        if f.get("here") and str(Path(f["path"]).resolve()).lower() == key:
            f = f | {"path": str(project.path("repo.git")), "label": f"{f['label']} (fetched from its origin)",
                     "kind": "git", "rev": got["rev"], "branch": got["branch"], "behind": got["behind"]}
        out.append(f)
    return out, got["line"]


__all__ = ["ahead", "folders"]
