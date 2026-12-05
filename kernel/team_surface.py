"""A team's models reach the surface its projects' cells run under (FR-TM8, D-0029).

A project's `.gnomon/` surface is compiled when its repository is made (kernel/compile.py init_repo) or adopted
(kernel/adopt.py), from this machine's routing with its team's models over it (kernel/team_settings.py routing_for).
A project that already has a repository keeps that surface until it is compiled again, so:

- a change of a team's models, and its undo, compile the surface again on main of each of the team's projects that
  has a repository (``for_team``);
- a project moved into or out of a team whose models differ is compiled again (``after_move``);
- an adopted project is compiled with its team's models once it exists (``adopted``).

A made project's surface is compiled through kernel/compile.py update_repo_surface; an adopted one's through the
same plumbing adoption uses (nothing checked out, no filter of the upstream's attributes runs). A compile that fails
is reported with its reason, and the setting stands: ``resurface`` on the command line compiles it again.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any

Doc = dict[str, Any]
TIMEOUT = 300


def _title(project: Any) -> str:
    return str((project.meta or {}).get("title") or project.pid)


def _adopted_surface(project: Any, reason: str) -> str | None:
    """Compile an adopted project's surface over main with the plumbing adoption uses; its revision, or None."""
    from kernel import adopt
    from kernel import team_settings as ts
    from kernel.confidential import confidential
    from kernel.lanes import _git

    bare = project.path("repo.git")
    head = _git(bare, "rev-parse", "refs/heads/main")
    with tempfile.TemporaryDirectory(prefix="gf-team-surface-", ignore_cleanup_errors=True) as tmp:
        out = adopt._own_surface(bare, Path(tmp), head, timeout=TIMEOUT, confidential=confidential(project),
                                 routing=ts.routing_for(project))
    if not out["compiled"]:
        return None
    project.log("surface_updated", {"revision": out["revision"], "reason": reason})
    return str(out["revision"])


def recompile(project: Any, reason: str) -> Doc:
    """Compile one project's surface again from its team's routing: ``{project, title, changed, revision}`` and,
    when it could not be compiled, ``error``. A project without a repository yet is compiled when it gets one."""
    from kernel import adopt
    from kernel import compile as kcompile

    row: Doc = {"project": project.pid, "title": _title(project), "changed": False, "revision": None}
    if not project.path("repo.git").exists():
        return row
    try:
        rev = (_adopted_surface(project, reason) if adopt.is_adopted(project)
               else kcompile.update_repo_surface(project, reason=reason))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        return row | {"error": str(exc)[:300]}
    return row | {"changed": rev is not None, "revision": rev}


def for_team(factory: Any, tid: str, reason: str) -> list[Doc]:
    """Each of the team's projects that has a repository, compiled again."""
    from kernel import teams

    return [recompile(p, reason) for p in teams.projects_of(factory, tid) if p.path("repo.git").exists()]


def _models(factory: Any, tid: str | None) -> Doc:
    from kernel import team_settings as ts

    return ts.for_team(factory, tid).get("models") or {}


def after_move(factory: Any, project: Any, before: str | None, after: str | None) -> list[Doc]:
    """A project moved between teams whose models differ, compiled again; nothing otherwise."""
    if _models(factory, before) == _models(factory, after):
        return []
    return [recompile(project, "moved to a team with other models")]


def adopted(project: Any) -> list[Doc]:
    """An adopted project, compiled with its team's models when the team chose any (adoption compiled the
    machine's)."""
    from kernel import team_settings as ts

    if not ts.for_project(project.factory, project).get("models"):
        return []
    return [recompile(project, "adopted into a team with its own models")]


def lines(rows: list[Doc]) -> list[str]:
    """Each compile in words, for the reply."""
    out = []
    for r in rows:
        if r.get("error"):
            out.append(f"{r['title']}: its surface could not be compiled again ({r['error']}); run `resurface` for "
                       "it.")
        elif r["changed"]:
            out.append(f"{r['title']}: its builder and verifier surface was recompiled on main "
                       f"({str(r['revision'])[:12]}); its next cells use it.")
    return out
