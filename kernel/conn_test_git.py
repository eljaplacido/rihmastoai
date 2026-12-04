"""A repository address tested read-only, before it is saved (FR-RCH2): ``git ls-remote --symref -- <url> HEAD``.

- **no credential**: no credential helper, no askpass, no prompt (``GIT_TERMINAL_PROMPT=0``); the person's GitHub
  sign-in (``gh auth git-credential``) answers only for ``https://github.com/`` and only when the persona may save at
  the place (``lend``), so a member who may not learns only "private or not found";
- **protocols are an allow-list** (``protocol.allow=never`` then https, http, ssh, git), ``ext``, ``fd`` and
  ``file`` are never allowed, and git's redirect following is off (``http.followRedirects=false``): a public address
  cannot bounce the test to an internal one;
- **ssh in batch mode**: ``GIT_SSH_COMMAND`` is pinned to kernel/machine_ssh.py's command (batch mode, an unknown
  host key fails, no forwarding), whatever the person's own environment says;
- **at the judged address**: with ``ip``, git connects to the address kernel/conn_test.py judged and to no proxy
  (kernel/conn_pin.py ``git_pin``), never to a second answer of the name;
- **bounded**: kernel/adopt.py's ``_run`` (files, not pipes; every child stopped at the timeout), in a fresh empty
  folder, so no repository-local config applies.

Only the verdict and the default branch's name come back; git's output is classified and dropped.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

TIMEOUT = 20
GitRunner = Callable[[list[str], dict[str, str], float], tuple[int, str, str]]
PROTOCOLS = ["-c", "protocol.allow=never", "-c", "protocol.https.allow=always", "-c", "protocol.http.allow=always",
             "-c", "protocol.ssh.allow=always", "-c", "protocol.git.allow=always", "-c", "protocol.file.allow=never",
             "-c", "protocol.ext.allow=never", "-c", "http.followRedirects=false"]
_BRANCH = re.compile(r"^ref: refs/heads/(?P<b>[A-Za-z0-9._/-]{1,200})\tHEAD$", re.MULTILINE)
_SAID = (("repo_private", ("could not read Username", "Authentication failed", "Repository not found",
                           "terminal prompts disabled", "The requested URL returned error: 403",
                           "returned error: 401")),
         ("not_repo", ("does not appear to be a git repository", "not found: 404", "returned error: 404",
                       "Not a git repository")),
         ("tls", ("SSL certificate problem", "server certificate verification failed", "SSL: certificate")),
         ("redirect", ("returned error: 301", "returned error: 302", "returned error: 307", "returned error: 308")),
         ("dns", ("Could not resolve host", "Could not resolve hostname")),
         ("refused", ("Connection refused", "Failed to connect")),
         ("timeout", ("timed out", "Operation timed out")))
FIXES_GIT = {
    "repo_private": ["If the repository is on GitHub: a developer signs in on this computer (gh auth login), with "
                     "access to it, and tests again",
                     "Otherwise clone it yourself on this computer and give the folder instead",
                     "Check the address: a mistyped owner or name reads the same as a private repository"],
    "not_repo": ["Check the address: it answers, but no repository is at that path",
                 "Copy the clone address from the repository's own page"],
    "redirect": ["Use the address the repository's page gives for cloning: the one typed moved, and Rihmasto never "
                 "follows a redirect"],
}


def is_ssh(url: str) -> bool:
    return "://" not in url or url.lower().startswith("ssh://")


def argv(url: str, *, lend: bool, cwd: Path, ip: str | None = None) -> list[str]:
    """The whole command line: no credential, the protocol allow-list, curl's limits, the judged address (``ip``),
    then ``ls-remote``."""
    from kernel import adopt, conn_pin

    helper = adopt._github_sign_in(cwd, (url,)) if lend else []
    pin, target = conn_pin.git_pin(url, ip)
    return ["git", *adopt.NO_CREDENTIALS, *PROTOCOLS, *adopt.NET_LIMITS, *pin, *helper,
            "ls-remote", "--symref", "--", target, "HEAD"]


def env(url: str) -> dict[str, str] | None:
    """adopt's git environment (no prompt, no askpass, no LFS) with the ssh command pinned to machine_ssh's; None
    when an ssh address is to be read and this computer has no ssh client."""
    from kernel import adopt, machine_ssh
    from kernel.conn_pin import PROXY_ENV

    out = {k: v for k, v in adopt._git_env().items() if k not in PROXY_ENV}    # no proxy resolves the name again
    out.pop("GIT_SSH", None)
    try:
        out.update(GIT_SSH_COMMAND=machine_ssh.ssh_command(), GIT_SSH_VARIANT="ssh")
    except machine_ssh.RemoteRefused:
        if is_ssh(url):
            return None
        out.update(GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=10")
    return out


def classify_git(code: int, err: str, url: str = "") -> str:
    """The verdict of one ``git ls-remote`` from its exit code and what git (and ssh, under it) printed."""
    from kernel import reach

    if code == 0:
        return "ok"
    if is_ssh(url):
        verdict = reach.classify_ssh(255, err)
        if verdict not in ("unknown",):
            return verdict
    for verdict, needles in _SAID:
        if any(n in err for n in needles):
            return verdict
    return "unknown"


def default_branch(out: str) -> str | None:
    """The default branch from ``ref: refs/heads/main\\tHEAD``, or None."""
    m = _BRANCH.search(out or "")
    return m.group("b") if m else None


def _run(cmd: list[str], environ: dict[str, str], timeout: float) -> tuple[int, str, str]:
    from kernel import adopt

    with tempfile.TemporaryDirectory(prefix="rihma-conn-") as empty:
        return adopt._run(cmd, cwd=Path(empty), env=environ, timeout=timeout)


def test_git(url: str, *, runner: GitRunner | None = None, lend: bool = False, timeout: float = TIMEOUT,
             ip: str | None = None) -> tuple[str, str | None]:
    """(verdict, default branch). ``no_tool`` when git (or ssh, for an ssh address) is missing; ``timeout`` when it
    does not finish, every child stopped. ``ip``: the address the policy judged, the only one git connects to."""
    if runner is None and shutil.which("git") is None:
        return "no_tool", None
    environ = env(url)
    if environ is None:
        return "no_tool", None
    with tempfile.TemporaryDirectory(prefix="rihma-conn-") as empty:
        cmd = argv(url, lend=lend, cwd=Path(empty), ip=ip)
    try:
        code, out, err = (runner or _run)(cmd, environ, timeout)
    except subprocess.TimeoutExpired:
        return "timeout", None
    except OSError:
        return "no_tool", None
    verdict = classify_git(code, err, url)
    return verdict, default_branch(out) if verdict == "ok" else None


__all__ = ["FIXES_GIT", "PROTOCOLS", "TIMEOUT", "argv", "classify_git", "default_branch", "env", "is_ssh",
           "test_git"]
