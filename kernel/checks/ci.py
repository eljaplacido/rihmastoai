"""CI/CD status (FR-CHK1): the latest workflow runs on the repository's default branch.

In this order:
1. the GitHub API, when a token is configured: the variable this check's ``token_env`` names (default
   ``GITHUB_TOKEN``), the same ``env:`` reference a connector's credentials use. Its value is sent as the
   bearer token to the API and nowhere else; it is never shown, recorded or put in a command line. ``api``
   may name a GitHub Enterprise address (https, or a loopback address for a test);
2. else ``gh run list``, when the GitHub CLI is installed (it uses its own sign-in);
3. else not measured, saying which of these was missing.

The repository is ``repo`` (``owner/name``), else read from the workspace's ``origin``. The branch is
``branch``, else the repository's default branch. The latest finished run decides: success passes; failure,
a timeout or a cancellation fails; no finished run is not measured. The latest 30 runs read are kept on the result
and merged into the project's CI run history (kernel/ci_run_history.py), each with its run id, event and branch.
"""

from __future__ import annotations

import contextlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from kernel.checks import Check, Ctx, not_measured, result
from kernel.checks.tools import json_of, run_tool

DEFAULT_API = "https://api.github.com"
_SLUG = re.compile(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}\Z")
_REMOTE = re.compile(r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?\Z")
_ENV = re.compile(r"[A-Z][A-Z0-9_]{1,63}\Z")
RUNS = 30                  # runs read per look: about a day of a busy repository, kept in the run history
GH_FIELDS = "name,workflowName,status,conclusion,headSha,createdAt,url,event,databaseId,headBranch"
PASS = ("success",)
FAIL = ("failure", "timed_out", "cancelled", "startup_failure", "action_required")


def _api(ctx: Ctx) -> str:
    api = str(ctx.config.get("api") or DEFAULT_API).rstrip("/")
    parts = urllib.parse.urlsplit(api)
    loopback = parts.hostname in ("127.0.0.1", "localhost", "::1")
    if parts.scheme != "https" and not (parts.scheme == "http" and loopback):
        raise ValueError("the CI check's api is an https address (or a loopback http one, for a test)")
    return api


def _found(ctx: Ctx) -> dict[str, Any]:
    """Where the repository was read from: this check's ``repo`` setting, else the project's own origin followed to
    GitHub (kernel/checks/repo_of.py: an adopted folder cloned from GitHub says GitHub ``owner/name``, though
    Rihmasto's mirror of it points at the folder), else the workspace's ``origin``. ``{"slug", "how"}``, or
    ``{"slug": None, "why"}`` saying what to do."""
    named = str(ctx.config.get("repo") or "").strip()
    if named:
        if not _SLUG.match(named):
            raise ValueError("repo is owner/name")
        return {"slug": named, "how": "named in this check's settings"}
    from kernel.checks.repo_of import repo_of

    try:
        got = repo_of(ctx.project)
    except (OSError, ValueError, KeyError) as exc:
        got = {"slug": None, "why": f"the project's origin could not be read ({type(exc).__name__})"}
    if got.get("slug"):
        return {"slug": got["slug"], "how": f"followed from {got.get('source') or 'its origin'}"}
    from kernel.attach import git

    try:
        root, _ = ctx.workspace()
    except ValueError:
        return {"slug": None, "why": got.get("why") or "the project has no repository"}
    m = _REMOTE.search(git(root, "remote", "get-url", "origin", check=False).strip())
    if m:
        return {"slug": m.group(1), "how": "the workspace's origin"}
    return {"slug": None, "why": got.get("why") or "no GitHub repository is recorded for it"}


def _repo(ctx: Ctx) -> str | None:
    return _found(ctx)["slug"]


def _get(url: str, token: str, timeout: float = 20) -> Any:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "rihmasto-checks",
               "Authorization": f"Bearer {token}", "X-GitHub-Api-Version": "2022-11-28"}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))


def _name(run: dict[str, Any], default: str = "run") -> str:
    return str(run.get("name") or run.get("workflowName") or default)


def _line(run: dict[str, Any]) -> str:
    sha = str(run.get("head_sha") or run.get("headSha") or "")[:12]
    return f"{_name(run)}: {run.get('status')} / {run.get('conclusion')} ({sha})"


def _verdict(runs: list[dict[str, Any]], source: str, branch: str) -> dict[str, Any]:
    return _runs(_judged(runs, source, branch), runs)


def _judged(runs: list[dict[str, Any]], source: str, branch: str) -> dict[str, Any]:
    finished = [r for r in runs if str(r.get("status") or "").lower() == "completed"]
    lines = [_line(r) for r in runs[:5]]
    if not finished:
        return not_measured(f"no finished run on {branch} ({source})", lines, source=source, cause="ci_no_runs")
    latest = finished[0]
    conclusion = str(latest.get("conclusion") or "").lower()
    name = _name(latest, "the latest run")
    sha = str(latest.get("head_sha") or latest.get("headSha") or "")[:40]
    seen = {"source": source, **({"commit": sha} if sha else {})}      # the commit the run was on, for its trace
    if conclusion in PASS:
        return result("passed", f"{name} on {branch}: {conclusion} ({source})", lines, **seen)
    if conclusion in FAIL:
        return result("failed", f"{name} on {branch}: {conclusion} ({source})", lines, cause="ci_failing", **seen)
    return not_measured(f"{name} on {branch} ended {conclusion or 'without a conclusion'} ({source})", lines, **seen)


def _by_api(ctx: Ctx, repo: str, token: str) -> dict[str, Any]:
    api = _api(ctx)
    try:
        branch = str(ctx.config.get("branch") or _get(f"{api}/repos/{repo}", token).get("default_branch") or "")
        if not branch:
            return not_measured(f"{repo} names no default branch", source="GitHub API")
        query = urllib.parse.urlencode({"branch": branch, "per_page": RUNS})
        doc = _get(f"{api}/repos/{repo}/actions/runs?{query}", token)
    except urllib.error.HTTPError as exc:
        exc.close()
        return not_measured(f"the GitHub API answered {exc.code} for {repo}", source="GitHub API")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return not_measured(f"the GitHub API could not be reached ({type(exc).__name__})", source="GitHub API")
    runs = doc.get("workflow_runs") if isinstance(doc, dict) else None
    return _verdict(runs if isinstance(runs, list) else [], "GitHub API", branch)


def _by_gh(ctx: Ctx, repo: str | None) -> dict[str, Any]:
    branch = str(ctx.config.get("branch") or "")
    if not branch:
        ran = run_tool(ctx, ["gh", "repo", "view", *([repo] if repo else []), "--json", "defaultBranchRef"],
                       timeout=60)
        doc = json_of(ran.out) if ran.code == 0 else None
        branch = str(((doc or {}).get("defaultBranchRef") or {}).get("name") or "") if isinstance(doc, dict) else ""
        if not branch:
            return not_measured(ran.why or "gh could not say the repository's default branch", ran.tail(3),
                                source="gh run list")
    ran = run_tool(ctx, ["gh", "run", "list", *(["--repo", repo] if repo else []), "--branch", branch, "--limit",
                         str(RUNS), "--json", GH_FIELDS], timeout=60)
    runs = json_of(ran.out) if ran.code == 0 else None
    if not isinstance(runs, list):
        return not_measured(ran.why or "gh run list gave no runs it could read", ran.tail(3), source="gh run list")
    return _verdict(runs, "gh run list", branch)


def _runs(out: dict[str, Any], runs: list[dict[str, Any]]) -> dict[str, Any]:
    """The run history kept on the result (FR-HLT1): Automations and the agent swarm read CI runs from here."""
    keep = [{"name": _name(r), "workflow": r.get("workflowName") or r.get("name"), "path": r.get("path"),
             "status": r.get("status"), "conclusion": r.get("conclusion"),
             "commit": str(r.get("head_sha") or r.get("headSha") or "")[:12],
             "at": r.get("created_at") or r.get("createdAt"), "url": r.get("html_url") or r.get("url"),
             "id": r.get("databaseId") or r.get("id"), "event": r.get("event"),
             "branch": r.get("head_branch") or r.get("headBranch")}
            for r in runs[:RUNS] if isinstance(r, dict)]
    return out | {"runs": keep} if keep else out


def ci(ctx: Ctx) -> dict[str, Any]:
    """The CI verdict, its runs kept in the project's run history too (FR-AUM1)."""
    out = _measure(ctx)
    from kernel import ci_run_history

    with contextlib.suppress(OSError):
        ci_run_history.keep(ctx.project, out.get("runs"))
    return out


def _measure(ctx: Ctx) -> dict[str, Any]:
    env_name = str(ctx.config.get("token_env") or "GITHUB_TOKEN").removeprefix("env:")   # a connector's reference
    if not _ENV.match(env_name):
        raise ValueError("token_env names an environment variable (GITHUB_TOKEN)")
    found = _found(ctx)
    repo = found["slug"]
    token = ctx.environ.get(env_name)
    seen = {"repo": repo, "repo_how": found.get("how") or found.get("why")}
    if not repo:
        return not_measured(f"Rihmasto does not know which GitHub repository to read CI from: {found['why']}",
                            cause="ci_repo_unknown", **seen)
    if token:
        return _by_api(ctx, repo, token) | seen
    if ctx.which("gh"):
        out = _by_gh(ctx, repo) | seen
        if out["verdict"] == "not measured" and "cause" not in out:
            out["cause"] = "ci_no_access"
        return out
    return not_measured(f"{env_name} is not set and the GitHub CLI (gh) is not installed: one of them lets "
                        f"Rihmasto read {repo}'s runs", cause="ci_no_access", **seen)


CHECKS = (Check("ci", "CI/CD status", "the latest CI/CD runs on the repository's default branch: the GitHub API with "
                "a token, else gh run list", ci, options=("repo", "branch", "token_env", "api"), every="1h"),)
