"""How far what runs is from the code line (FR-DPL2): drift, what is not live yet, where a fix runs, promotion gaps.

``drift`` resolves the deployed commit (the reading's commit, else its version as a tag), then compares it with the
branch head **locally first**, in the folder with full history Rihmasto reads (the project's mirror ``repo.git``,
else its working copy), else **on GitHub** (``gh api repos/{repo}/compare/{branch}...{commit}``). git runs through
this module's own guarded ``_git`` (no hook, no fsmonitor, a timeout) that returns the exit code, because
``merge-base --is-ancestor`` answers by its code. A commit that is not in the copy read is **not measured**, with why:
never "same".

Reads only; nothing here writes.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

from kernel import git_guard

GIT_S = 15
HEX = re.compile(r"[0-9a-f]{7,40}\Z")
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/+-]{0,99}\Z")
BRANCH = re.compile(r"(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._/-]{0,99}\Z")


def _git(folder: Path, *args: str) -> tuple[int | None, str, str]:
    """(exit code, stdout, stderr) of one guarded git call in ``folder``; (None, "", why) when git could not run."""
    try:
        run = subprocess.run(["git", "--no-optional-locks", *git_guard.flags(), *args], cwd=folder,
                             capture_output=True, stdin=subprocess.DEVNULL, timeout=GIT_S, check=False,
                             env={**os.environ, **git_guard.env()})
    except (OSError, subprocess.SubprocessError):
        return None, "", "git could not run here"
    return run.returncode, run.stdout.decode("utf-8", "replace"), run.stderr.decode("utf-8", "replace")


def folder(project: Any) -> Path | None:
    """The folder with the code line's history: the mirror, else the working copy here."""
    from kernel import project_origin, wip

    found = project_origin.mirror(project)
    if found and found.get("path"):
        return Path(found["path"])
    bare = project.path("repo.git")
    if bare.is_dir():
        return bare
    path, _ = wip.working_copy(project)
    return path if path is not None and Path(path).is_dir() else None


def head(where: Path, branch: str) -> str | None:
    """The branch head's full commit: upstream's, else the branch's own, else origin's."""
    for ref in (f"refs/remotes/upstream/{branch}", f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"):
        code, out, _ = _git(where, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}")
        if code == 0 and out.strip():
            return out.strip()
    return None


def deployed_commit(where: Path | None, reading: dict[str, Any]) -> str | None:
    """The reading's commit, else its version found as a tag ``v<version>`` or ``<version>``."""
    commit = str(reading.get("commit") or "").lower()
    if HEX.match(commit):
        return commit
    version = str(reading.get("version") or "")
    if where is None or not version:
        return None
    for tag in (version, f"v{version}"):
        if TAG.match(tag):
            code, out, _ = _git(where, "rev-parse", "--verify", "-q", f"refs/tags/{tag}^{{commit}}")
            if code == 0 and out.strip():
                return out.strip()
    return None


def _count(where: Path, spec: str) -> int | None:
    code, out, _ = _git(where, "rev-list", "--count", "--end-of-options", spec)
    return int(out.strip()) if code == 0 and out.strip().isdigit() else None


def _local(where: Path, dep: str, main: str) -> dict[str, Any]:
    from kernel.incidents import mask_text

    for sha in (dep, main):
        code, _, _ = _git(where, "cat-file", "-e", f"{sha}^{{commit}}")
        if code != 0:
            return {"state": "unknown", "why": f"commit {sha[:7]} is not in the copy Rihmasto reads: it may be newer "
                                               "than the last fetch, or come from another repository"}
    code, _, err = _git(where, "merge-base", "--is-ancestor", "--end-of-options", dep, main)
    if code == 0:
        behind = _count(where, f"{dep}..{main}")
        return {"state": "same" if behind == 0 else "behind", "behind": behind, "ahead": 0}
    code2, _, err2 = _git(where, "merge-base", "--is-ancestor", "--end-of-options", main, dep)
    if code2 == 0:
        return {"state": "ahead", "behind": 0, "ahead": _count(where, f"{main}..{dep}")}
    if code == 1 and code2 == 1:
        code3, out, _ = _git(where, "rev-list", "--left-right", "--count", "--end-of-options", f"{dep}...{main}")
        parts = out.split()
        if code3 == 0 and len(parts) == 2 and all(p.isdigit() for p in parts):
            return {"state": "diverged", "ahead": int(parts[0]), "behind": int(parts[1])}
    said = ((err or err2).strip().splitlines() or ["git could not compare them"])[0]
    return {"state": "unknown", "why": mask_text(said, 200)}


def _github(spec: dict[str, Any], dep: str, branch: str) -> dict[str, Any] | None:
    """GitHub's compare of the branch (base) and the deployed commit (head): how the head relates to the base."""
    from kernel import deploy_gh

    repo = next((r.get("repo") for r in spec.get("readers") or [] if r.get("repo")), None)
    if not repo or not BRANCH.match(branch):
        return None
    found, bad = deploy_gh.gh("compare", ["api"], [f"repos/{repo}/compare/{branch}...{dep}"])
    if bad or not isinstance(found, dict):
        return None
    status = {"identical": "same", "behind": "behind", "ahead": "ahead", "diverged": "diverged"}.get(
        str(found.get("status") or ""))
    if status is None:
        return None
    return {"state": status, "behind": found.get("behind_by"), "ahead": found.get("ahead_by"), "source": "github",
            "commits": _commits(found.get("commits"))}


def _commits(rows: Any) -> list[dict[str, Any]]:
    """GitHub's compare commits as (short sha, subject), at most 20."""
    out = []
    for c in [r for r in rows or [] if isinstance(r, dict)][:20]:
        message = str((c.get("commit") or {}).get("message") or "")
        out.append({"sha": str(c.get("sha") or "")[:12], "subject": (message.splitlines() or [""])[0][:160]})
    return out


def drift(project: Any, spec: dict[str, Any], reading: dict[str, Any] | None) -> dict[str, Any]:
    """Deployed vs the code line: same, behind, ahead, diverged, unknown (with why) or not measured."""
    branch = str(spec.get("branch") or "main")
    base = {"state": "not_measured", "behind": None, "ahead": None, "branch": branch, "main": None, "deployed": None,
            "why": None, "source": "local"}
    reading = reading or {}
    if not reading.get("commit") and not reading.get("version"):
        return base | {"why": "the reader gave no commit or version"}
    where = folder(project)
    dep = deployed_commit(where, reading)
    main = head(where, branch) if where is not None else None
    if dep and where is not None and main:
        return base | {"main": main[:12], "deployed": dep[:12]} | _local(where, dep, main)
    if dep:
        found = _github(spec, dep, branch)
        if found:
            return base | {"deployed": dep[:12], **{k: v for k, v in found.items() if k != "commits"}}
        return base | {"deployed": dep[:12], "why": f"commit {dep[:7]} could not be compared: Rihmasto has no copy of "
                                                    f"the code line {branch} here and GitHub did not answer"}
    return base | {"why": f"version {reading.get('version')} is no tag in the copy Rihmasto reads"}


def said(d: dict[str, Any]) -> str:
    """The drift in a few words, as a chip says it."""
    state, branch = d.get("state"), d.get("branch") or "main"
    if state == "same":
        return f"same as {branch}"
    if state == "behind":
        return f"{d.get('behind')} commit{'s' if d.get('behind') != 1 else ''} behind {branch}"
    if state == "ahead":
        return f"{d.get('ahead')} ahead of {branch}"
    if state == "diverged":
        return f"diverged from {branch} ({d.get('ahead')} ahead, {d.get('behind')} behind)"
    return "drift not measured" + (f": {d['why']}" if d.get("why") else "")


def _log(where: Path, spec: str, limit: int) -> list[dict[str, Any]]:
    from kernel.incidents import mask_text

    code, out, _ = _git(where, "log", "--format=%h%x09%cI%x09%s", "-n", str(limit), "--end-of-options", spec)
    if code != 0:
        return []
    rows = []
    for line in out.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            rows.append({"sha": parts[0], "at": parts[1], "subject": mask_text(parts[2], 160)})
    return rows


def _fixed_in(project: Any, commits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Feedback items of this project whose fix commit is among the commits not deployed yet."""
    from kernel import feedback_loop

    shas = [c["sha"] for c in commits if c.get("sha")]
    if not shas:
        return []
    try:
        items = feedback_loop.items(project.factory)
    except (OSError, ValueError, KeyError):
        return []
    out = []
    for item in items:
        fix = str((item.get("fix") or {}).get("commit") or "")
        if item.get("project") == project.pid and fix and any(fix.startswith(s) or s.startswith(fix) for s in shas):
            out.append({"id": item.get("id"), "title": str(item.get("title") or "")[:120], "commit": fix[:12]})
    return out


def changes(project: Any, spec: dict[str, Any], reading: dict[str, Any] | None, limit: int = 20) -> dict[str, Any]:
    """The commits on the code line not deployed yet, and the feedback items fixed in them."""
    d = drift(project, spec, reading)
    where, commits = folder(project), []
    if d["state"] in ("behind", "diverged") and where is not None and d.get("deployed") and d.get("main"):
        commits = _log(where, f"{d['deployed']}..{d['main']}", limit)
    elif d.get("source") == "github" and d["state"] in ("behind", "diverged") and d.get("deployed"):
        found = _github(spec, d["deployed"], d["branch"]) or {}
        commits = found.get("commits") or []
    return {"deployment": spec["name"], "drift": d, "said": said(d), "commits": commits,
            "fixed": _fixed_in(project, commits)}


def contains(project: Any, sha: str, deployed: str) -> bool | None:
    """Whether the deployed commit contains ``sha``: True, False, or None when it cannot be told here."""
    where = folder(project)
    if where is None or not HEX.match(str(sha or "").lower()) or not HEX.match(str(deployed or "").lower()):
        return None
    code, _, _ = _git(where, "merge-base", "--is-ancestor", "--end-of-options", sha, deployed)
    return True if code == 0 else False if code == 1 else None


def placed(project: Any, sha: str) -> dict[str, list[dict[str, Any]]]:
    """Where ``sha`` is among the followed deployments: ``live`` (its deployed commit contains it, since when),
    ``not_in`` (it does not) and ``unknown`` (no commit read, or no copy of the code here to tell; each with why)."""
    from kernel import deploy_events, deploy_follow

    out: dict[str, list[dict[str, Any]]] = {"live": [], "not_in": [], "unknown": []}
    here = folder(project) is not None
    for spec in deploy_follow.listed(project):
        rows = [r for r in deploy_events.seen(project, spec["name"]) if r.get("commit")]
        named = {"deployment": spec["name"], "environment": spec["environment"]}
        if not rows:
            out["unknown"].append(named | {"why": "no commit read there yet"})
            continue
        found = contains(project, sha, rows[-1]["commit"])
        if found is None:
            out["unknown"].append(named | {"why": "no copy of the code here to tell" if not here else
                                           f"commit {str(rows[-1]['commit'])[:7]} is not in the copy Rihmasto reads"})
        elif not found:
            out["not_in"].append(named | {"commit": str(rows[-1]["commit"])[:12]})
        else:
            since = next((r["at"] for r in rows if contains(project, sha, r["commit"])), rows[-1]["at"])
            out["live"].append(named | {"since": since, "commit": str(rows[-1]["commit"])[:12]})
    return out


def live_in(project: Any, sha: str) -> list[dict[str, Any]]:
    """The followed deployments whose deployed commit contains ``sha``, each with since when it was seen there."""
    return placed(project, sha)["live"]


def gap(project: Any, a: str, b: str, limit: int = 20) -> dict[str, Any]:
    """The promotion gap: commits deployed in ``a`` and not in ``b`` (what is in staging but not in production)."""
    from kernel import deploy_events

    def last(name: str) -> str:
        commit = next((str(r["commit"]) for r in reversed(deploy_events.seen(project, name)) if r.get("commit")), "")
        return commit.lower() if HEX.match(commit.lower()) else ""      # a stored row is text: only a hash is used

    have, want, where = last(a), last(b), folder(project)
    if not have or not want or where is None:
        return {"from": a, "to": b, "commits": [], "state": "not_measured",
                "why": "both deployments need a commit read, and Rihmasto a copy of the code here"}
    commits = _log(where, f"{want}..{have}", limit)
    return {"from": a, "to": b, "commits": commits, "state": "measured",
            "said": f"{len(commits)} commit{'s' if len(commits) != 1 else ''} in {a} not in {b}"}
