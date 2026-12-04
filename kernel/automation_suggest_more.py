"""More of what a project would want to run by itself, read from its evidence (FR-AUM1, with FR-SET1).

kernel/automation_suggest.py offers automations from a project's shape (a repository, a test command, releases...).
These rules add what its recorded evidence calls for, each with the numbers behind it:

- ``watch_commits``: an adopted repository with commits nothing watches: watch its new commits (a summary in
  Review and the timeline, kernel/adopt_watch.py), with how many commits landed in the last 30 days;
- ``failing_streak``: a check that failed several runs in a row for a **real** reason (Health's cause says real,
  kernel/health_causes.py): open a change proposal when it fails three times within three days, so a failure that
  keeps coming reaches a person. It stands down when Health has classified the failure as a setup gap (a folder, a
  link, a tool): Health owns those, with their own fix, and a change proposal for a setup gap would be noise.

The family rules (a harness's nightly evals, a failing CI told to a person) are kernel/automation_suggest_family.py's,
joined here. Nothing here suggests fixing CI links or triaging secret-scan hits: Health owns both (its ``ci_read``
and its judged secret hits). ``facts`` adds what these rules read: commits in the last 30 days (``git rev-list`` on
the project's own mirror or attached repository, read-only, kept briefly), the real failing streaks and whether
Health's CI check measured. Reading only.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

Facts = dict[str, Any]
STREAK = 3
_kept: dict[str, tuple[float, int | None]] = {}
KEEP_S = 300


def _repo_path(project: Any) -> tuple[Path, str] | None:
    """The repository to count commits in, and the revision: Rihmasto's mirror, else the attached folder."""
    from kernel import project_origin

    mir = project_origin.mirror(project)
    if mir and mir.get("rev"):
        return Path(mir["path"]), str(mir["rev"])
    repo = (project.meta.get("attached") or {}).get("repo")
    if repo and Path(repo).is_dir():
        return Path(repo), "HEAD"
    return None


def commits_30d(project: Any) -> int | None:
    """How many commits landed in the last 30 days on the project's main line, or None when there is no repository."""
    from kernel.material_git import git

    key = f"{project.factory.home}|{project.pid}"
    hit = _kept.get(key)
    if hit is not None and time.monotonic() - hit[0] < KEEP_S:
        return hit[1]
    where = _repo_path(project)
    n: int | None = None
    if where is not None:
        out = git(where[0], "rev-list", "--count", "--since=30.days", where[1], timeout=5)
        n = int(out.strip()) if out and out.strip().isdigit() else None
    _kept[key] = (time.monotonic(), n)
    return n


def streaks(project: Any) -> dict[str, dict[str, Any]]:
    """Each check whose last runs failed in a row for a real reason (Health's cause): its run count and cause."""
    from kernel import health_causes as hc
    from kernel.checks import store as cstore

    out = {}
    for key, entry in cstore.enabled(project).items():
        rows = cstore.results(project, key, 10)
        n = 0
        for r in reversed(rows):
            if r.get("verdict") != "failed":
                break
            n += 1
        if n < STREAK:
            continue
        cause = (hc.check_row(project, key, entry).get("cause") or {})
        out[key] = {"runs": n, "cause": cause.get("id"), "real": cause.get("realness") == "real",
                    "title": cause.get("title")}
    return out


def facts(project: Any) -> Facts:
    from kernel import automation_suggest_family as family

    return {"commits_30d": commits_30d(project), "streaks": streaks(project), **family.facts(project)}


def _s(sid: str, label: str, reason: str, draft: dict[str, Any], **evidence: Any) -> dict[str, Any]:
    return {"id": sid, "label": label, "reason": reason, "draft": draft, "needs": [], "evidence": evidence}


def _watch_commits(f: Facts, sub: str | None) -> dict[str, Any] | None:
    if f.get("source") != "adopted":
        return None
    n = f.get("commits_30d")
    draft = {"name": f"Watch {f['title']}: new commits", "trigger": {"kind": "repo"},
             "action": {"kind": "watch", "what": "commits"}, "scope": {"kind": "project", "projects": [f["pid"]]}}
    said = (f"{n} commit(s) landed in the last 30 days and nothing watches them" if n else
            "nothing watches its new commits")
    return _s("watch_commits", "Watch its new commits", f"{said}: each new commit becomes a summary in Review and "
              "the timeline", draft, commits_30d=n)


def _failing_streak(f: Facts, sub: str | None) -> dict[str, Any] | None:
    real = {k: v for k, v in (f.get("streaks") or {}).items() if v["real"]}
    if not real:
        return None
    key, s = max(real.items(), key=lambda kv: kv[1]["runs"])
    draft = {"name": "A check keeps failing", "trigger": {"kind": "event", "types": ["check_ran_failed"]},
             "guard": {"kind": "count", "event": "check_ran_failed", "at_least": STREAK, "within_hours": 72},
             "action": {"kind": "change", "text": "{project}: a check failed three times within three days: look "
                                                  "at why"}, "scope": {"kind": "project", "projects": [f["pid"]]}}
    return _s("failing_streak", "Open a change proposal when a check keeps failing",
              f"the {key} check failed {s['runs']} runs in a row ({s['title'] or 'a real failure'}) and no person was "
              "asked to look", draft, check=key, runs=s["runs"])


def _rules() -> tuple[Callable[[Facts, str | None], dict[str, Any] | None], ...]:
    from kernel import automation_suggest_family as family

    return (_watch_commits, _failing_streak, *family.RULES)


RULES: tuple[Callable[[Facts, str | None], dict[str, Any] | None], ...] = _rules()

__all__ = ["RULES", "STREAK", "commits_30d", "facts", "streaks"]
