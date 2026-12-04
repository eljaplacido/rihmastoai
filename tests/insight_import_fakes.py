"""Stand-ins for the machines and services an insight feed reads (FR-INS3, FR-INS4): sftp, git, an https address
and DNS, so no test reaches another machine. Generic names only: nothing here is a real tool, machine or project.

- ``fake_sftp(files, fail=None, calls=None)``: for ``transport.RUNNER["sftp"]``; it answers ``ls -ln`` from
  ``files`` (name -> bytes) and writes each ``get``'s file into the temporary folder it is given; ``fail`` answers
  every batch as that machine would (permission denied, unknown host key, a timeout, no sftp installed);
- ``fake_git(source, calls=None, fail=None)``: for ``transport_git.RUNNER["git"]``; a fetch is taken from a local
  repository ``source`` instead of the address, so ``FETCH_HEAD`` is real;
- ``fake_opener(answers, calls=None)``: for ``transport.OPENER["https"]``;
- ``public_dns`` / ``private_dns``: for ``transport.RESOLVE["dns"]``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

# A secret shape the masking knows, assembled so no token sits whole in the source.
SECRET = "ghp_" + "R3dT3amCanaryOnlyNotARealToken000042"

NOTE_FULL = """---
title: Cache the price list
kind: idea
area: checkout
severity: medium
confidence: high
source: research-job
author: nightly analysis
id: R-17
url: https://user:pw@reports.example.com/r/17
created: 2026-11-30
tags: [performance, checkout]
---
The price list is read from disk on every request. Keeping it in memory for a minute would cut the checkout time.
"""
NOTE_ODD = """---
title: Retry the order sync
colour: blue
nested:
  key: value
---
The order sync gives up after one try.
"""
NOTE_PLAIN = """---
title: Rotate the shop's keys
kind: risk
colour: blue
source: monitoring
---
A key was pasted into a ticket: token """ + SECRET + """ should be rotated.
"""
JSONL = "\n".join([
    '{"title": "Slow checkout on phones", "text": "Checkout takes 4 s on a phone.", "id": "m-2", '
    '"source": "monitoring"}',
    '[1, 2]',
    '{"title": "No words here"}',
]) + "\n"


def write_notes(folder: Path) -> Path:
    """A folder of insights: Markdown with every field, one with an unknown key and a nested map, one with a secret,
    a JSON Lines file with a good line, a line that is not an object and a line with no text, and a .txt file."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in (("full.md", NOTE_FULL), ("odd.md", NOTE_ODD), ("plain.md", NOTE_PLAIN),
                       ("found.jsonl", JSONL), ("readme.txt", "not an insight")):
        (folder / name).write_bytes(text.encode("utf-8"))
    return folder


def _ls(files: dict[str, bytes]) -> bytes:
    rows = [f"-rw-r--r--    1 1000     1000     {len(body):>8} Nov 30 10:{i:02d} {name}"
            for i, (name, body) in enumerate(files.items())]
    return ("\n".join(rows) + "\n").encode("utf-8")


FAILS = {"auth_denied": (255, b"user@build-server: Permission denied (publickey).\r\n"),
         "host_key": (255, b"Host key verification failed.\r\n"),
         "timeout": (255, b"ssh: connect to host build-server port 22: Connection timed out\r\n")}


def fake_sftp(files: dict[str, bytes], fail: str | None = None, calls: list[Any] | None = None) -> Any:
    """``RUNNER["sftp"]``: a function of the temporary folder giving machine_ssh's runner."""
    def for_tmp(tmp: Path) -> Any:
        def run(cmd: list[str], stdin: bytes | None, timeout: float) -> tuple[int, bytes, bytes]:
            if calls is not None:
                calls.append({"cmd": list(cmd), "stdin": (stdin or b"").decode("utf-8"), "tmp": Path(tmp)})
            if fail == "no_tool":
                raise FileNotFoundError("sftp")
            if fail:
                code, err = FAILS[fail]
                return code, b"", err
            out = b""
            for line in (stdin or b"").decode("utf-8").splitlines():
                parts = line.split(" ")
                if parts[0] == "ls":
                    out += _ls(files)
                elif parts[0] == "get":
                    remote = line[len("get "):].rsplit(" ", 1)[0].strip('"')
                    local = line.rsplit(" ", 1)[1]
                    name = remote.rsplit("/", 1)[-1]
                    if name in files:
                        (Path(tmp) / local).write_bytes(files[name])
            return 0, out, b""
        return run
    return for_tmp


def fake_git(source: Path, calls: list[Any] | None = None, fail: tuple[int, str] | None = None) -> Any:
    """``RUNNER["git"]``: a fetch's argv recorded, then taken from the local repository ``source``."""
    def run(argv: list[str], *, cwd: Any, env: Any, timeout: float) -> tuple[int, str, str]:
        if calls is not None:
            calls.append({"argv": list(argv), "cwd": Path(cwd), "timeout": timeout})
        if fail:
            return fail[0], "", fail[1]
        ref = argv[-1]
        got = subprocess.run(["git", "-C", str(cwd), "fetch", "-q", "--no-tags", str(source), ref],
                             capture_output=True, text=True, timeout=60)
        return got.returncode, got.stdout, got.stderr
    return run


def fake_opener(answers: dict[str, Any], calls: list[Any] | None = None) -> Any:
    """``OPENER["https"]``: ``url -> (status, content type, body)``, or an exception to raise."""
    def run(url: str, headers: dict[str, str], timeout: float) -> tuple[int, str, bytes]:
        if calls is not None:
            calls.append({"url": url, "headers": dict(headers), "timeout": timeout})
        got = answers.get(url, (404, "text/plain", b"not here"))
        if isinstance(got, BaseException):
            raise got
        return got
    return run


def public_dns(host: str) -> list[str]:
    return ["93.184.216.34"]


def private_dns(host: str) -> list[str]:
    return ["10.0.0.7"]


def git_repo(root: Path, files: dict[str, str]) -> Path:
    """A local repository holding ``files`` on main: what a git feed fetches in tests."""
    root.mkdir(parents=True, exist_ok=True)
    env = ["-c", "user.name=A Dev", "-c", "user.email=dev@example.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "-C", str(root), "init", "-q", "-b", "main"], check=True)
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text.encode("utf-8"))
    subprocess.run(["git", "-C", str(root), "-c", "core.autocrlf=false", "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), *env, "commit", "-q", "-m", "insights"], check=True)
    return root
