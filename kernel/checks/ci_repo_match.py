"""Read CI from the right repository (FR-HLT2): the GitHub repositories the signed-in account sees, matched by name.

The CI check reads the repository named in its settings, else the project's origin followed to GitHub
(kernel/checks/repo_of.py). A local folder with no remote, an ssh host or a mirror has neither, so the check was not
measured (``ci_repo_unknown``) and nothing proposed a repository: the only way out was typing ``owner/name`` at
enable time. Here, reading only and with a time limit:

- ``visible()``: the repositories of the signed-in account and of each organisation it belongs to, through the GitHub
  command line's own sign-in (kernel/gh_run.py), kept in this process's memory for a few minutes, never on disk;
  ``why`` says so when gh is missing or not signed in;
- ``matches(project)``: only when no repository is followed. The project's id, its title, its folder's name and its
  upstream's name are folded (lower case; ``-``, ``_``, ``.`` and spaces as one). A repository whose name equals one
  of them is a ``name`` match (strong: proposed when it is the only one); a token overlap of two thirds or more is
  ``similar`` (listed, never proposed). Archived repositories are skipped; several equal matches are listed and none
  is guessed;
- ``set_repo(project, key, repo, ...)``: the CI check enabled again with ``repo`` merged into its settings, keeping
  its schedule and what a failure does, signed; ``check_repo_set`` on the ledger; then it runs once.

``RUNNER["gh"]`` is the seam a test replaces: ``(args, values) -> {"code", "out", "err", "verdict"}``.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

CACHE_S = 300.0
LIMIT = "400"
SIMILAR = 0.666            # two thirds of the name's words or more
FIELDS = "nameWithOwner,name,isArchived"
_SUFFIX = re.compile(r"-[0-9a-f]{6}$")
_FOLD = re.compile(r"[\s._-]+")
_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_LOCK = threading.Lock()


def _gh(args: list[str], values: list[str]) -> dict[str, Any]:
    from kernel import gh_run

    return gh_run.run(args, values=values, timeout=20)


RUNNER: dict[str, Callable[[list[str], list[str]], dict[str, Any]]] = {"gh": _gh}


def _why(got: dict[str, Any]) -> str:
    if got.get("verdict") == "no_tool":
        return "the GitHub command line (gh) is not installed on this computer"
    if got.get("verdict") == "timeout":
        return "GitHub did not answer in time"
    err = str(got.get("err") or "").lower()
    if "auth" in err or "login" in err or "not logged" in err:
        return "the GitHub command line is not signed in here (gh auth login)"
    return "GitHub refused the list of repositories"


def _repos(owner: str | None) -> tuple[list[dict[str, Any]], str | None]:
    got = RUNNER["gh"](["repo", "list", "--limit", LIMIT, "--json", FIELDS], [owner] if owner else [])
    if got.get("verdict") != "ok":
        return [], _why(got)
    try:
        rows = json.loads(got.get("out") or "[]")
    except ValueError:
        return [], "GitHub's list of repositories could not be read"
    return [{"repo": str(r.get("nameWithOwner")), "name": str(r.get("name")), "archived": bool(r.get("isArchived"))}
            for r in rows if isinstance(r, dict) and r.get("nameWithOwner")], None


def visible(*, fresh: bool = False, look: bool = True) -> dict[str, Any]:
    """``{"repos": [{repo, name, archived}], "why": None}``, or no repositories and why. ``look=False`` answers from
    what was read in the last few minutes only and never calls GitHub (Health's fixes, listed on every page)."""
    with _LOCK:
        kept = _CACHE.get("visible")
        if kept and not fresh and time.monotonic() - kept[0] < CACHE_S:
            return kept[1]
    if not look:
        return {"repos": [], "why": "the repositories GitHub shows were not read in the last few minutes"}
    repos, why = _repos(None)
    if why is None:
        orgs = RUNNER["gh"](["api", "user/orgs", "--jq", ".[].login"], [])
        for org in (orgs.get("out") or "").split() if orgs.get("verdict") == "ok" else []:
            more, _ = _repos(org)
            repos += [r for r in more if r["repo"] not in {x["repo"] for x in repos}]
    out = {"repos": repos, "why": why}
    with _LOCK:
        _CACHE["visible"] = (time.monotonic(), out)
    return out


def fold(text: Any) -> str:
    return _FOLD.sub("-", str(text or "").strip().lower()).strip("-")


def names_of(project: Any) -> set[str]:
    """The project's names, folded: its id (without its short suffix), title, folder and upstream's names."""
    meta = project.meta
    raw = [_SUFFIX.sub("", project.pid), meta.get("title"), meta.get("upstream"),
           (meta.get("attached") or {}).get("repo")]
    out = set()
    for value in raw:
        if not value:
            continue
        text = str(value)
        name = Path(text.replace("\\", "/")).name if ("/" in text or "\\" in text) else text
        if fold(name):
            out.add(fold(name.removesuffix(".git")))
    return out


def _jaccard(a: str, b: str) -> float:
    x, y = set(a.split("-")), set(b.split("-"))
    return len(x & y) / len(x | y) if x | y else 0.0


def _configured(project: Any, key: str | None = None) -> str | None:
    from kernel.checks import store as cstore

    enabled = cstore.enabled(project)
    if key and key in enabled:
        named = str((enabled[key].get("config") or {}).get("repo") or "").strip()
        if named:
            return named
    for _, entry in sorted(enabled.items()):
        if entry.get("kind") == "ci":
            named = str((entry.get("config") or {}).get("repo") or "").strip()
            if named:
                return named
    return None


def _followed(project: Any) -> str | None:
    if named := _configured(project):
        return named
    from kernel.checks.repo_of import repo_of

    try:
        return repo_of(project).get("slug")
    except (OSError, ValueError, KeyError):
        return None


def matches(project: Any, *, look: bool = True) -> dict[str, Any]:
    """``{"followed", "matches": [{repo, how, strength}], "proposed", "why"}`` for one project (``look``: as
    ``visible``)."""
    followed = _followed(project)
    if followed:
        return {"followed": followed, "matches": [], "proposed": None, "why": None}
    seen = visible(look=look)
    names = names_of(project)
    found = []
    for r in seen["repos"]:
        if r["archived"]:
            continue
        n = fold(r["name"])
        if n in names:
            found.append({"repo": r["repo"], "how": "name", "strength": 1.0})
        elif (best := max((_jaccard(n, x) for x in names), default=0.0)) >= SIMILAR:
            found.append({"repo": r["repo"], "how": "similar", "strength": round(best, 2)})
    found.sort(key=lambda m: (-m["strength"], m["repo"]))
    strong = [m for m in found if m["how"] == "name"]
    why = seen["why"] or (None if found else "no GitHub repository the signed-in account sees has its name")
    return {"followed": None, "matches": found[:12], "proposed": strong[0]["repo"] if len(strong) == 1 else None,
            "why": why}


def set_repo(project: Any, key: str, repo: str, *, person: str, persona: str, how: str = "named by a person",
             run: bool = True) -> dict[str, Any]:
    """Read the CI check ``key`` from ``repo``: enabled again with it, signed, recorded, then run once."""
    from kernel import gh_run
    from kernel.checks import store as cstore

    check, key = cstore.check_of(key)
    if check.kind != "ci":
        raise ValueError(f"{key} is not a CI check: only the CI check reads a GitHub repository")
    slug = str(repo or "").strip()
    if not gh_run.SLUG.match(slug) or ".." in slug:
        raise ValueError("a repository is owner/name, such as acme/shop")
    entry = cstore.enabled(project).get(key) or {}
    config = {**dict(entry.get("config") or {}), "repo": slug}
    out = cstore.enable(project, key, person=person, persona=persona, config=config,
                        every=entry.get("every") if entry else check.every,
                        on_fail=list(entry.get("on_fail") or []))
    project.log("check_repo_set", {"check": key, "repo": slug, "how": how[:80], "person": person,
                                   "persona": persona})
    result = cstore.run(project, key, person=person, persona=persona, via="cockpit") if run else None
    return {"check": key, "repo": slug, "enabled": out, "result": result}


__all__ = ["RUNNER", "fold", "matches", "names_of", "set_repo", "visible"]
