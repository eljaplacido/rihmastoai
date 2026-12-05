"""A followed deployment read through GitHub (FR-DPL1): Deployments, an Actions run, a release, a Pages build.

Every call goes through kernel/gh_run.py: the person's own gh sign-in and nothing else (the environment's tokens are
removed, no prompt, no pager), an argv list with the repository as one ``--repo=owner/name`` argument or an endpoint
built from validated parts only, a 20 s timeout and an output cap. A reader makes at most two calls.

When gh cannot read (not installed, signed out, the repository or environment not there, GitHub's rate limit, a
timeout), the reading is **not read** with the reason and its fix: never a failure. gh's own words are only matched,
never kept.
"""

from __future__ import annotations

import json
import urllib.parse
from typing import Any

from kernel import gh_run, reach
from kernel.checks.ci import FAIL, PASS
from kernel.deploy_readers import READERS, Reader, not_read, reading

GH_S = 20
MAX_OUT = 256 * 1024
REPO = r"(?![-.])[A-Za-z0-9_.-]{1,39}/(?![-.])[A-Za-z0-9_.-]{1,100}"
ENVIRONMENT = r"[A-Za-z0-9][A-Za-z0-9 ._/-]{0,59}"
WORKFLOW = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\.ya?ml"
BRANCH = r"(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._/-]{0,99}"
TAG = r"[A-Za-z0-9][A-Za-z0-9._/+-]{0,99}"
RUN_FIELDS = "databaseId,name,workflowName,status,conclusion,headSha,createdAt,updatedAt,url,event"
NO_GH = ["Install the GitHub command line (gh) here", "Run gh auth login (you sign in yourself)"]
STATE = {"success": "success", "failure": "failure", "error": "failure", "in_progress": "in_progress",
         "queued": "in_progress", "pending": "in_progress"}


def gh(kind: str, args: list[str], values: list[str] | None = None) -> tuple[Any, dict[str, Any] | None]:
    """(parsed JSON, None) from one gh call, or (None, a reading not read with why and the fix)."""
    try:
        got = gh_run.run(args, values=values or [], timeout=GH_S, max_out=MAX_OUT)
    except gh_run.GhRefused:
        return None, not_read(kind, "a value given to gh was refused")
    if got["verdict"] == "no_tool":
        return None, not_read(kind, "the GitHub command line (gh) is not installed here", verdict="no_tool", fix=NO_GH)
    if got["verdict"] in ("timeout", "too_large"):
        said = "gh did not answer in time" if got["verdict"] == "timeout" else "gh answered with too much to read"
        return None, not_read(kind, said, verdict=got["verdict"])
    if got["verdict"] == "failed":
        return None, _failed(kind, str(got.get("err") or ""))
    try:
        return json.loads(got["out"] or "null"), None
    except ValueError:
        return None, not_read(kind, "gh answered with something Rihmasto could not read")


def _failed(kind: str, err: str) -> dict[str, Any]:
    """Why gh could not read: signed out (asked again with ``gh auth status``), not there, or rate-limited."""
    if "rate limit" in err.lower():
        return not_read(kind, "GitHub's rate limit: read again later", verdict="rate_limit")
    if "HTTP 404" in err or "Not Found" in err or "could not find" in err.lower():
        return not_read(kind, "the repository or environment is not there, or your gh account cannot see it",
                        verdict="not_found")
    if reach.test_gh(runner=gh_run.reach_runner) == "gh_signed_out":
        return not_read(kind, reach.VERDICTS["gh_signed_out"], verdict="gh_signed_out",
                        fix=reach.fix("gh_signed_out"))
    return not_read(kind, "gh could not read it", verdict="unknown")


def _short(text: Any, limit: int = 200) -> str:
    from kernel.incidents import mask_text

    return mask_text(str(text or ""), limit)


def _sha(value: Any) -> str | None:
    text = str(value or "").lower()
    return text if len(text) in range(7, 41) and all(c in "0123456789abcdef" for c in text) else None


# -- the readers --------------------------------------------------------------------------------------------------

def read_deployments(project: Any, reader: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    repo, env = reader["repo"], reader["environment"]
    found, bad = gh("gh_deployments", ["api", "-X", "GET", "-f", f"environment={env}", "-f", "per_page=5"],
                    [f"repos/{repo}/deployments"])
    if bad:
        return bad
    if not isinstance(found, list) or not found:
        return not_read("gh_deployments", f"GitHub has no deployment to the {env} environment")
    newest = _first(found)
    dep_id = str(newest.get("id") or "")
    if not dep_id.isdigit():
        return not_read("gh_deployments", "GitHub's deployment had no id Rihmasto could read")
    statuses, bad = gh("gh_deployments", ["api"], [f"repos/{repo}/deployments/{dep_id}/statuses?per_page=3"])
    return bad or _deployment(env, newest, _first(statuses))


def _first(rows: Any) -> dict[str, Any]:
    """The first row of a JSON list when it is an object, else an empty one."""
    return rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else {}


def _deployment(env: str, newest: dict[str, Any], last: dict[str, Any]) -> dict[str, Any]:
    deploy = STATE.get(str(last.get("state") or ""), "unknown")
    link = last.get("log_url") or last.get("target_url") or None
    at = last.get("created_at") or newest.get("created_at")
    failures = [{"at": at, "what": f"deployment to {env}: {last.get('state')}", "url": link}] \
        if deploy == "failure" else []
    return reading("gh_deployments", commit=_sha(newest.get("sha")), at=at, deploy=deploy, failures=failures,
                   link=link)


def _run_state(run: dict[str, Any]) -> str:
    if run.get("status") != "completed":
        return "in_progress"
    conclusion = str(run.get("conclusion") or "")
    return "success" if conclusion in PASS else "failure" if conclusion in FAIL else "unknown"


def _run_failure(run: dict[str, Any]) -> dict[str, Any]:
    return {"at": run.get("updatedAt") or run.get("createdAt"), "url": run.get("url"),
            "what": f"{_short(run.get('workflowName'), 80)}: {run.get('conclusion')}"}


def read_actions(project: Any, reader: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    args = ["run", "list", gh_run.repo_arg(reader["repo"]), f"--workflow={reader['workflow']}", "--limit=10",
            f"--json={RUN_FIELDS}", *([f"--branch={reader['branch']}"] if reader.get("branch") else [])]
    runs, bad = gh("gh_actions", args)
    if bad:
        return bad
    runs = [r for r in runs or [] if isinstance(r, dict)]
    if not runs:
        return not_read("gh_actions", f"the workflow {reader['workflow']} has no run yet")
    return _actions(runs)


def _actions(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """The reading of a workflow's runs, newest first: the last good commit, the latest state and the failures."""
    newest, done = runs[0], next((r for r in runs if r.get("status") == "completed"), None)
    good = next((r for r in runs if _run_state(r) == "success"), None)
    failures = [_run_failure(r) for r in runs if _run_state(r) == "failure"]
    deploy = "in_progress" if _run_state(newest) == "in_progress" else _run_state(done or newest)
    return reading("gh_actions", commit=_sha((good or {}).get("headSha")), at=(good or {}).get("updatedAt"),
                   deploy=deploy, failures=failures, link=newest.get("url"))


def read_release(project: Any, reader: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    tag = reader.get("tag")
    found, bad = gh("gh_release", ["release", "view", gh_run.repo_arg(reader["repo"]),
                                   "--json=tagName,publishedAt,isDraft,isPrerelease,url"], [tag] if tag else [])
    if bad:
        return bad
    found = found if isinstance(found, dict) else {}
    name = str(found.get("tagName") or "")
    if not name:
        return not_read("gh_release", "GitHub named no release")
    sha, bad = gh("gh_release", ["api"], [f"repos/{reader['repo']}/commits/{urllib.parse.quote(name, safe='')}"])
    commit = _sha((sha or {}).get("sha")) if isinstance(sha, dict) else None
    return reading("gh_release", commit=commit, version=name, at=found.get("publishedAt"),
                   deploy="success" if not found.get("isDraft") else "unknown", link=found.get("url"))


def read_pages(project: Any, reader: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    found, bad = gh("gh_pages", ["api"], [f"repos/{reader['repo']}/pages/builds/latest"])
    if bad:
        return bad
    found = found if isinstance(found, dict) else {}
    status = str(found.get("status") or "")
    deploy = {"built": "success", "errored": "failure", "building": "in_progress", "queued": "in_progress"}.get(
        status, "unknown")
    error = (found.get("error") or {}).get("message") if isinstance(found.get("error"), dict) else None
    failures = [{"at": found.get("created_at"), "what": "Pages build errored" + (f": {_short(error, 160)}"
                                                                                 if error else ""), "url": None}] \
        if deploy == "failure" else []
    return reading("gh_pages", commit=_sha(found.get("commit")), at=found.get("created_at"), deploy=deploy,
                   failures=failures)


_REPO_W = "owner/name, such as owner/website"
READERS.update({
    "gh_deployments": Reader("gh_deployments", "GitHub Deployments",
                             {"repo": (REPO, _REPO_W), "environment": (ENVIRONMENT, "a GitHub environment's name, "
                                                                                    "such as production")},
                             ("repo", "environment"), "gh", read_deployments),
    "gh_actions": Reader("gh_actions", "GitHub Actions deploy workflow",
                         {"repo": (REPO, _REPO_W), "workflow": (WORKFLOW, "a workflow file, such as deploy.yml"),
                          "branch": (BRANCH, "a branch name, such as main")},
                         ("repo", "workflow"), "gh", read_actions),
    "gh_release": Reader("gh_release", "GitHub release", {"repo": (REPO, _REPO_W),
                                                          "tag": (TAG, "a release tag, such as v1.4.2")},
                         ("repo",), "gh", read_release),
    "gh_pages": Reader("gh_pages", "GitHub Pages build", {"repo": (REPO, _REPO_W)}, ("repo",), "gh", read_pages),
})
