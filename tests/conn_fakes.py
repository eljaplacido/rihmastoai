"""Fakes for Test connection (FR-RCH2, FR-RCH3): every way out of this computer a test takes, so no real ssh, git,
https, TCP connect, name lookup or ``ssh -G`` runs in a test. Names are generic: build-box, laptop, shop.example.com.
"""

from __future__ import annotations

import socket
import subprocess
import urllib.error
from email.message import Message
from typing import Any

from kernel import conn_test

KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExampleOnlyNotARealKey0000000000000000 dana@workstation"
DANA = {"person": "Dana Example", "persona": "developer"}
NAMES = {"build-box": "10.0.0.5", "laptop": "10.0.0.2", "shop.example.com": "93.184.216.34",
         "gitlab.example.com": "93.184.216.35", "github.com": "140.82.112.3", "db.internal": "10.1.1.1",
         "intranet.example": "10.2.2.2", "api.example.com": "93.184.216.36", "login.example.com": "93.184.216.37",
         "hooks.example.com": "93.184.216.38", "metadata.example": "169.254.169.254"}
SSH_SAID = {      # what `ssh -v -o BatchMode=yes ... exit` prints (tests/test_reach.py OUTPUTS)
    "ok": (0, "debug1: Authenticated to build-box ([10.0.0.5]:22) using \"publickey\".\ndebug1: Exit status 0"),
    "auth_denied": (255, "debug1: Offering public key: /home/dana/.ssh/id_ed25519 ED25519 SHA256:abc\n"
                         "me@build-box: Permission denied (publickey,password)."),
    "refused": (255, "ssh: connect to host 10.0.0.5 port 22: Connection refused"),
}
GIT_SAID = {      # git ls-remote's own words, per verdict
    "ok": (0, "ref: refs/heads/main\tHEAD\n0123456789abcdef0123456789abcdef01234567\tHEAD\n", ""),
    "repo_private": (128, "", "remote: Repository not found.\nfatal: Authentication failed for 'https://x/'"),
    "not_repo": (128, "", "fatal: repository 'https://x/' not found: 404"),
    "dns": (128, "", "fatal: unable to access 'https://x/': Could not resolve host: x"),
    "refused": (128, "", "fatal: unable to access 'https://x/': Failed to connect to x port 443: Connection refused"),
    "timeout": (128, "", "fatal: unable to access 'https://x/': Operation timed out after 20000 milliseconds"),
    "tls": (128, "", "fatal: unable to access 'https://x/': SSL certificate problem: unable to get local issuer"),
}


class Clock:
    """A clock a test moves: ``clock.t += 61``."""

    def __init__(self, t: float = 1000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class Conn:
    def __enter__(self) -> Conn:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None


def resolver(host: str, port: Any = None, *a: Any, **k: Any) -> list[tuple[Any, ...]]:
    if host in NAMES:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (NAMES[host], 0))]
    try:
        socket.inet_aton(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (host, 0))]
    except OSError:
        raise socket.gaierror(f"{host}: not known") from None


class Calls:
    """Every call each fake took, for a test to read."""

    def __init__(self) -> None:
        self.ssh: list[list[str]] = []
        self.git: list[tuple[list[str], dict[str, str]]] = []
        self.http: list[str] = []
        self.tcp: list[tuple[str, int]] = []

    def total(self) -> int:
        return len(self.ssh) + len(self.git) + len(self.http) + len(self.tcp)


def http_error(url: str, status: int, location: str | None = None) -> urllib.error.HTTPError:
    hdrs = Message()
    if location:
        hdrs["Location"] = location
    err = urllib.error.HTTPError(url, status, "status", hdrs, None)
    err.close()                       # nothing to read: no warning when it is dropped
    return err


def probes(*, ssh: str = "ok", git: str = "ok", http: int = 200, location: str | None = None, route: bool = True,
           ssh_config: dict[str, str] | None = None, tcp: str = "ok", clock: Clock | None = None,
           git_raises: BaseException | None = None) -> tuple[conn_test.Probes, Calls]:
    calls = Calls()

    def run_ssh(argv: list[str], stdin: bytes | None, timeout: float) -> tuple[int, bytes, bytes]:
        calls.ssh.append(list(argv))
        code, err = SSH_SAID[ssh]
        return code, b"", err.encode()

    def run_git(argv: list[str], env: dict[str, str], timeout: float) -> tuple[int, str, str]:
        calls.git.append((list(argv), dict(env)))
        if git_raises is not None:
            raise git_raises
        return GIT_SAID[git]

    def opener(url: str, timeout: float) -> int:
        calls.http.append(url)
        if http >= 300:
            raise http_error(url, http, location)
        return http

    def connect(address: tuple[str, int], timeout: float) -> Conn:
        calls.tcp.append(address)
        if tcp == "refused":
            raise ConnectionRefusedError("refused")
        if tcp == "timeout":
            raise TimeoutError("timed out")
        return Conn()

    return conn_test.Probes(ssh=run_ssh, opener=opener, git=run_git, connect=connect, route=lambda ip: route,
                            resolve=resolver, ssh_config=lambda host: dict(ssh_config or {}), gh=None,
                            clock=clock or Clock()), calls


def home_files(root: Any) -> dict[str, bytes]:
    """Every file under the home with its bytes: a test compares before and after."""
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


TIMEOUT = subprocess.TimeoutExpired(["git"], 20)
