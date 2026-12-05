"""Fakes for following existing deployments (FR-DPL1..3). Nothing reaches GitHub, another machine or the internet.

- ``FakeGh``: stands in for ``gh`` at ``kernel.gh_run.RUNNER["gh"]``. It records every argv and the environment it
  was given, and answers by the first rule whose words are all in the argv (``answers``: a list of
  ``(words, code, stdout, stderr)``); ``missing=True`` is gh not installed.
- ``FakeSsh``: stands in for ssh at ``kernel.deploy_ssh.RUNNER["ssh"]`` (machine_ssh's runner shape
  ``(argv, stdin, timeout)``), answering by the words of the remote command.
- ``Site``: a small HTTP server on 127.0.0.1 serving ``/`` with a settable status and ``/version.json`` with a
  settable body, plus ``/moved`` redirecting elsewhere. Its addresses are private, so a deployment that follows them
  is marked ``private``.
- ``with_history(case, project, n)``: the project's mirror (``repo.git``) with ``n`` commits on main and the tag
  ``v1.4.2`` on the first; returns the commits, oldest first.
- ``github(case)``: the project's origin taken as the GitHub repository ``owner/website``.
"""

from __future__ import annotations

import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from kernel import deploy_ssh, gh_run

PERSON = "Dana Developer"
REPO = "owner/website"
FAKE_KEY = "sk-live-0123456789abcdefFAKEKEY"
SHA = "a" * 40


def j(obj) -> bytes:
    return json.dumps(obj).encode()


class FakeGh:
    def __init__(self, answers=None, *, missing=False):
        self.answers = list(answers or [])
        self.missing = missing
        self.calls: list[list[str]] = []
        self.envs: list[dict] = []

    def __call__(self, argv, timeout, stdin, env):
        if self.missing:
            raise FileNotFoundError("gh")
        self.calls.append(list(argv))
        self.envs.append(dict(env))
        joined = " ".join(argv)
        for words, code, out, err in self.answers:
            if all(w in joined for w in words):
                return code, out, err
        return 1, b"", b"HTTP 404: Not Found"

    def use(self, case) -> FakeGh:
        patcher = mock.patch.dict(gh_run.RUNNER, {"gh": self})
        patcher.start()
        case.addCleanup(patcher.stop)
        return self


def gh_answers(*, deploy_state="success", run_conclusion="failure", pages_status="errored", sha=SHA):
    """Answers for every reader: a deployment with its status, Actions runs, a release with its commit, Pages."""
    return [
        (("api", "/statuses"), 0, j([{"state": deploy_state, "created_at": "2026-11-22T10:00:00Z",
                                      "log_url": "https://github.com/owner/website/actions/runs/7"}]), b""),
        (("api", "environment=production", "/deployments"), 0,
         j([{"id": 42, "sha": sha, "created_at": "2026-11-22T09:58:00Z"}]), b""),
        (("run", "list", "--workflow=deploy.yml"), 0,
         j([{"databaseId": 9, "workflowName": "Deploy", "status": "completed", "conclusion": run_conclusion,
             "headSha": "b" * 40, "createdAt": "2026-11-22T11:00:00Z", "updatedAt": "2026-11-22T11:02:00Z",
             "url": "https://github.com/owner/website/actions/runs/9", "event": "push"},
            {"databaseId": 8, "workflowName": "Deploy", "status": "completed", "conclusion": "success",
             "headSha": sha, "createdAt": "2026-11-21T11:00:00Z", "updatedAt": "2026-11-21T11:02:00Z",
             "url": "https://github.com/owner/website/actions/runs/8", "event": "push"}]), b""),
        (("release", "view"), 0, j({"tagName": "v1.4.2", "publishedAt": "2026-11-20T08:00:00Z", "isDraft": False,
                                    "isPrerelease": False, "url": "https://github.com/owner/website/releases/v1.4.2"}),
         b""),
        (("api", "/commits/v1.4.2"), 0, j({"sha": "c" * 40}), b""),
        (("api", "/pages/builds/latest"), 0, j({"status": pages_status, "commit": "d" * 40,
                                                "created_at": "2026-11-22T07:00:00Z",
                                                "error": {"message": "Page build failed."}}), b""),
        (("auth", "status"), 0, b"", b"Logged in"),
    ]


class FakeSsh:
    """Answers each remote command by its words: ``answers`` is a list of ``(words, code, out, err)``."""

    def __init__(self, answers=None):
        self.answers = list(answers or [])
        self.calls: list[list[str]] = []

    def __call__(self, argv, stdin, timeout):
        self.calls.append(list(argv))
        remote = argv[-1]
        for words, code, out, err in self.answers:
            if all(w in remote for w in words):
                return code, out, err
        return 127, b"", b"command not found"

    def use(self, case) -> FakeSsh:
        patcher = mock.patch.dict(deploy_ssh.RUNNER, {"ssh": self})
        patcher.start()
        case.addCleanup(patcher.stop)
        return self


def inspect_out(*, status="running", revision=SHA):
    return j([{"Config": {"Image": "ghcr.io/owner/website:1.4.2", "Env": [f"API_KEY={FAKE_KEY}", "PORT=8080"],
                          "Labels": {"org.opencontainers.image.revision": revision}},
               "State": {"Status": status, "StartedAt": "2026-11-22T09:00:00Z", "ExitCode": 0},
               "RestartCount": 1, "Args": [f"--key={FAKE_KEY}"]}])


LOGS = (b"GET / 200\nERROR upstream timed out after 30s\nGET /health 200\nfatal: worker died\n"
        b"ERROR could not reach cache\nERROR token=abcdef0123456789abcdef0123456789\n")


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        site = self.server.site
        site.hits += 1
        if self.path.startswith("/moved"):
            self.send_response(302)
            self.send_header("Location", "https://elsewhere.example.org/version.json")
            self.end_headers()
            return
        if self.path.startswith("/version.json"):
            status, data = 200, site.version
        else:
            status, data = site.status, b"ok"
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        return


class Site:
    def __init__(self, case=None):
        self.status, self.hits = 200, 0
        self.version = j({"build": {"commit": SHA}})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.server.site = self
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        if case is not None:
            case.addCleanup(self.stop)

    def url(self, path: str = "/") -> str:
        return self.base + path

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                           "commit.gpgsign=false", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()


def with_history(case, project, n: int = 4) -> list[str]:
    """The mirror ``repo.git`` with ``n`` commits on main (``tag v1.4.2`` on the first), oldest first."""
    work = Path(case.tmp) / f"work-{project.pid}"
    work.mkdir(parents=True, exist_ok=True)
    _git(work, "init", "-q", "-b", "main")
    shas = []
    for i in range(n):
        (work / "app.txt").write_text(f"change {i}\n", encoding="utf-8")
        _git(work, "add", "-A")
        _git(work, "commit", "-q", "-m", f"change {i}")
        shas.append(_git(work, "rev-parse", "HEAD"))
        if i == 0:
            _git(work, "tag", "v1.4.2")
    _git(work.parent, "clone", "-q", "--bare", str(work), str(project.path("repo.git")))
    return shas


def github(case) -> None:
    found = {"slug": REPO, "url": f"https://github.com/{REPO}", "source": "its mirror's upstream"}
    patcher = mock.patch("kernel.project_origin.github_repo", return_value=found)
    patcher.start()
    case.addCleanup(patcher.stop)


def ssh_machine(factory, name="build-server", *, agents=None, os_name="linux") -> dict:
    from kernel import machines

    fields = {"name": name, "reach": "ssh", "address": "deploy@build-server.example.org", "os": os_name}
    if agents:
        fields["agents"] = agents
    return machines.add(factory, fields, person=PERSON, persona="it")["machine"]
