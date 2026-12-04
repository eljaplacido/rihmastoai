"""What a project could follow (FR-DPL3), found by rule: its deploy workflows and their GitHub environments, its
GitHub Pages site, and the GitHub environments the repository has.

``suggest`` reads the project's own files (kernel/project_origin.py ``resolve``: each workflow with deploy jobs, and
its environments) and, when the GitHub command line is signed in here, GitHub's Pages and environments of its
repository. Each suggestion is the fields a ``follow`` takes, with why and where it was found. Nothing is written; the
result is kept 10 minutes per project, keyed on the project's own records (kernel/kept_answers.py).

``cached`` never runs gh: the panel and the fixes read it. A suggestion that would need an SSH reader is never made
here (an SSH reader is added by a person, one at a time). The fixes provider offers "Follow where it already runs" for
every project that follows nothing and has a suggestion, confirmed once for many projects.
"""

from __future__ import annotations

import re
import threading
import time
from pathlib import PurePosixPath
from typing import Any

CACHE_S = 600
_cache: dict[str, tuple[Any, float, list[dict[str, Any]], str | None]] = {}
NO_REPO = ("Suggestions from GitHub need the project's GitHub repository known (its origin or upstream): not needed "
           "to follow by hand.")
UNASKED = {"no_tool": "Suggestions from GitHub need the GitHub command line (gh) installed here: not needed to follow "
                      "by hand.",
           "gh_signed_out": "Suggestions from GitHub need the GitHub command line signed in here (gh auth login): not "
                            "needed to follow by hand."}
_lock = threading.Lock()
_NAME = re.compile(r"[^a-z0-9-]+")


def _name(text: str) -> str:
    name = _NAME.sub("-", str(text or "").lower()).strip("-")[:31].strip("-")
    return name or "deployment"


def _env(text: str) -> str:
    env = re.sub(r"[^a-z0-9._-]+", "-", str(text or "").lower()).strip("-.")[:40]
    return env or "production"


def _mark(project: Any) -> Any:
    from kernel import kept_answers

    try:
        return kept_answers.project_mark(project)
    except (OSError, ValueError):
        return None


def _workflows(project: Any) -> list[dict[str, Any]]:
    from kernel import project_origin

    try:
        found = project_origin.resolve(project, sessions=False)
    except (OSError, ValueError, KeyError):
        return []
    return [w for row in found.get("ci") or [] for w in row.get("workflows") or [] if w.get("deploy_jobs")]


def _local(project: Any, repo: str | None) -> list[dict[str, Any]]:
    """From the project's own files: each deploy workflow, and each of its GitHub environments."""
    if not repo:
        return []
    out = []
    for w in _workflows(project):
        stem = PurePosixPath(str(w["file"])).name
        envs = list(w.get("environments") or [])
        for env in envs[:3]:
            out.append({"fields": {"name": _name(env), "environment": _env(env), "label": "",
                                   "readers": [{"kind": "gh_deployments", "repo": repo, "environment": env},
                                               {"kind": "gh_actions", "repo": repo, "workflow": stem}]},
                        "why": f"its workflow {stem} deploys to the GitHub environment {env}",
                        "source": "workflow"})
        if not envs:
            out.append({"fields": {"name": _name(PurePosixPath(stem).stem), "environment": "production",
                                   "readers": [{"kind": "gh_actions", "repo": repo, "workflow": stem}]},
                        "why": f"its workflow {stem} has deploy jobs", "source": "workflow"})
    return out


def _github(repo: str) -> tuple[list[dict[str, Any]], str | None]:
    """GitHub's Pages site and environments of the repository, through the person's own gh sign-in; with why GitHub
    could not be asked (gh not installed, or not signed in), else None."""
    from kernel import deploy_gh

    out: list[dict[str, Any]] = []
    pages, bad = deploy_gh.gh("discover", ["api"], [f"repos/{repo}/pages"])
    if bad and bad.get("reach") in UNASKED:
        return out, UNASKED[str(bad["reach"])]
    if not bad and isinstance(pages, dict) and pages.get("html_url"):
        legacy = pages.get("build_type") == "legacy"
        reader = {"kind": "gh_pages", "repo": repo} if legacy else \
            {"kind": "gh_deployments", "repo": repo, "environment": "github-pages"}
        out.append({"fields": {"name": "pages", "environment": "pages", "label": "GitHub Pages",
                               "url": str(pages["html_url"]), "readers": [reader]},
                    "why": "its GitHub Pages site", "source": "pages"})
    envs, bad = deploy_gh.gh("discover", ["api"], [f"repos/{repo}/environments"])
    names = [str(e.get("name")) for e in ((envs or {}).get("environments") or []) if isinstance(e, dict)] \
        if not bad and isinstance(envs, dict) else []
    for env in names[:5]:
        if env != "github-pages":
            out.append({"fields": {"name": _name(env), "environment": _env(env),
                                   "readers": [{"kind": "gh_deployments", "repo": repo, "environment": env}]},
                        "why": f"the repository has the GitHub environment {env}", "source": "environment"})
    return out, None


def _fresh(project: Any, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Leave out what is followed already, and the same name twice."""
    from kernel import deploy_follow

    followed = deploy_follow.listed(project)
    names = {f["name"] for f in followed}
    covered = {(r.get("kind"), r.get("environment"), r.get("workflow")) for f in followed for r in f.get("readers")
               or []}
    out, seen = [], set()
    for s in found:
        f = s["fields"]
        keys = {(r.get("kind"), r.get("environment"), r.get("workflow")) for r in f.get("readers") or []}
        if f["name"] in names or f["name"] in seen or (keys and keys <= covered):
            continue
        seen.add(f["name"])
        out.append(s)
    return out[:6]


def _repo(project: Any) -> str | None:
    from kernel import project_origin

    try:
        return project_origin.github_repo(project).get("slug")
    except (OSError, ValueError, KeyError):
        return None


def suggest(project: Any, *, refresh: bool = False) -> dict[str, Any]:
    """What could be followed, with whether GitHub was asked (gh signed in here) and why not."""
    mark = _mark(project)
    with _lock:
        hit = _cache.get(project.pid)
    if hit and not refresh and hit[0] == mark and time.monotonic() - hit[1] < CACHE_S:
        found, note = hit[2], hit[3]
    else:
        repo = _repo(project)
        found, note = _local(project, repo), NO_REPO
        if repo:
            more, note = _github(repo)
            found = found + more
        with _lock:
            _cache[project.pid] = (mark, time.monotonic(), found, note)
    return {"project": project.pid, "suggestions": _fresh(project, found), "github": note is None, "note": note}


def cached(project: Any) -> list[dict[str, Any]]:
    """The last suggestions found, or those from the project's own files; never runs gh."""
    with _lock:
        hit = _cache.get(project.pid)
    found = hit[2] if hit else _local(project, _repo(project))
    return _fresh(project, found)


def forget() -> None:
    with _lock:
        _cache.clear()


def _fixes(factory: Any, project: Any = None) -> list[Any]:
    """Follow where it already runs, for every project that follows nothing and has a suggestion (no SSH reader)."""
    from kernel import deploy_follow
    from kernel.fixes import Fix

    projects = [project] if project is not None else list(factory.projects())
    args, said = {}, {}
    for p in projects:
        if p.pid.startswith("_") or p.meta.get("archived") or deploy_follow.listed(p):
            continue
        found = [s for s in cached(p) if all(r.get("kind") != "ssh" for r in s["fields"].get("readers") or [])]
        if found:
            args[p.pid] = dict(found[0]["fields"])
            said[p.pid] = found[0]["why"]
    if not args:
        return []
    pids = sorted(args)
    return [Fix(id="deployments.follow.found", area="deployments", kind="follow", title="Follow where it already runs",
                op="follow_deployment", projects=pids, args=args, priority="P2", cause="deploy_unfollowed",
                evidence={"said": "; ".join(f"{pid}: {said[pid]}" for pid in pids[:5]), "count": len(pids),
                          "href": f"#/p/{pids[0]}/destinations"},
                writes={pid: [f"projects/{pid}/deployments.json", f"projects/{pid}/checks.json"] for pid in pids})]


def register() -> None:
    from kernel import fixes

    fixes.register("deployments", _fixes)


register()
