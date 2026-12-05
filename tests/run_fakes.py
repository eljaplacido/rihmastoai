"""The run area's rows for the shared write tests (following existing deployments, FR-DPL1..3).

- ``write_rows(case, w)`` for tests/test_brief_ln.py: follow a deployment of the built project (a small server on
  127.0.0.1, so nothing leaves this machine), read it now, read every followed one as a job, and stop following it.
- ``cli_writes(pid, tmp)`` for tests/test_access.py: the signed `rihmasto deployments` commands, each with a
  persona the test's person is not granted where it acts.
"""

from __future__ import annotations

from typing import Any


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    from deploy_fakes import Site

    b = w["built"].pid
    site = Site(case)
    base = f"/api/projects/{b}/deployments"
    return [("post_deployment", "POST", base,
             lambda who, got: {"name": "web-prod", "environment": "production", "url": site.url("/"), "private": True,
                               "person": who, "persona": "developer"}),
            ("post_deployment_check", "POST", f"{base}/web-prod/check",
             lambda who, got: {"person": who, "persona": "operations"}),
            ("post_deployments_check", "POST", f"{base}/check",
             lambda who, got: {"person": who, "persona": "developer"}),
            ("post_deployment_remove", "POST", lambda got: _settled(w["built"], f"{base}/web-prod/remove"),
             lambda who, got: {"person": who, "persona": "it"})]


def _settled(project: Any, path: str) -> str:
    """``path``, once the "check all" job ended: nothing writes behind the next request's back."""
    import time

    from kernel import progress

    until = time.monotonic() + 30
    while time.monotonic() < until:
        rep = progress.live(progress.key_for(project, "deployments"))
        if rep is None or rep.since(0)["state"] != "running":
            break
        time.sleep(0.05)
    return path


def cli_writes(pid: str, tmp: Any = None) -> dict[str, list[str]]:
    who = ["--person", "Mallory Example"]
    return {"deployments follow": ["deployments", "follow", pid, "web-prod", "--environment", "production", "--url",
                                   "https://www.example.org/", *who, "--persona", "developer"],
            "deployments unfollow": ["deployments", "unfollow", pid, "web-prod", *who, "--persona", "developer"],
            "deployments check": ["deployments", "check", pid, "web-prod", *who, "--persona", "developer"]}
