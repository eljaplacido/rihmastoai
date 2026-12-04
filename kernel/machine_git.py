"""git over ssh from another machine, read-only, into Rihmasto's own mirror (kernel/machine_ssh.py).

- ``git_env``: adopt's git environment (no prompt, no askpass, no LFS download) with the ssh command pinned:
  ``GIT_SSH_COMMAND`` = ``machine_ssh.ssh_command()``, ``GIT_SSH`` removed and ``GIT_SSH_VARIANT=ssh``, so a person's
  own ``GIT_SSH_COMMAND`` cannot drop batch mode or the host-key rule;
- ``fetch``: ``git fetch -q --prune <remote>`` (a remote's name, never an address) for a named machine (``who``: its
  address, or the mirror's own when its row has none, is taken out of a reason), with no credential helper, curl's
  low-speed limits and a timeout that stops git and its helpers; ``machine_ssh.FetchFailed`` with the verdict and a
  redacted reason when it fails (``remote_shell`` when cmd.exe kept git-upload-pack's single quotes);
- ``configure_remote``: the remote fetch-only (its push address is not a transport), no tags, ``uploadpack = git
  upload-pack``, ``core.sshCommand`` = the same pinned command for any other git call in the mirror, and only the ssh
  and file protocols allowed there (file for local folders in tests).

Nothing is written on the other machine: git there runs ``upload-pack`` only, which runs no hook.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kernel import machine_ssh

REMOTE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,40}\Z")


def git_env() -> dict[str, str]:
    from kernel import adopt

    env = adopt._git_env()
    env.pop("GIT_SSH", None)
    env.update(GIT_SSH_COMMAND=machine_ssh.ssh_command(), GIT_SSH_VARIANT="ssh")
    return env


def who(bare: Path, remote: str, machine: dict[str, Any]) -> dict[str, Any]:
    """The machine as ``redact`` needs it: a row without an address takes the address from the mirror's own remote
    (``user@host:path`` or ``ssh://user@host:port/path``), so a reason never keeps the host or the account."""
    if machine.get("address"):
        return machine
    from kernel.lanes import _git

    try:
        url = _git(Path(bare), "config", "--get", f"remote.{remote}.url", check=False)
    except OSError:
        url = ""
    head = url.split(":", 1)[0] if ":" in url else ""
    if "://" in url:
        try:
            parts = urlsplit(url)
            head = (f"{parts.username}@" if parts.username else "") + (parts.hostname or "")
        except ValueError:
            head = ""
    return {**machine, "name": machine.get("name") or "machine", "address": head} if head else machine


def fetch(bare: Path, remote: str, *, machine: dict[str, Any],
          timeout: float = machine_ssh.FETCH_S_TIMEOUT) -> None:
    from kernel import adopt

    if not REMOTE.match(str(remote or "")):
        raise machine_ssh.RemoteRefused("a fetch names one of the mirror's remotes, never an address")
    who_ = who(bare, remote, machine)
    try:
        code, _, err = adopt._run(["git", *adopt.NO_CREDENTIALS, *adopt.NET_LIMITS, "fetch", "-q", "--prune", remote],
                                  cwd=Path(bare), env=git_env(), timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise machine_ssh.FetchFailed("timeout", f"the fetch did not finish in {int(timeout)} s") from exc
    except OSError as exc:
        raise machine_ssh.FetchFailed("no_tool", "git could not start: " + machine_ssh.redact(str(exc), who_)) from exc
    if code != 0:
        verdict = machine_ssh.classify(code, err, fetch=True)
        raise machine_ssh.FetchFailed(verdict, machine_ssh.redact(err, who_) or machine_ssh.words(verdict))


def configure_remote(bare: Path, remote: str, url: str | None = None) -> None:
    from kernel.adopt import NO_PUSH
    from kernel.lanes import _git

    if not REMOTE.match(str(remote or "")):
        raise machine_ssh.RemoteRefused("a remote's name is letters, digits and . _ -")
    if url is not None:
        have = _git(bare, "config", "--get", f"remote.{remote}.url", check=False)
        if have != url:
            _git(bare, "remote", "set-url" if have else "add", remote, url)
    for key, value in (("pushurl", NO_PUSH), ("fetch", f"+refs/heads/*:refs/remotes/{remote}/*"),
                       ("tagOpt", "--no-tags"), ("uploadpack", machine_ssh.UPLOAD_PACK)):
        _git(bare, "config", f"remote.{remote}.{key}", value)
    for key, value in (("core.sshCommand", machine_ssh.ssh_command()), ("protocol.allow", "never"),
                       ("protocol.ssh.allow", "always"), ("protocol.file.allow", "always")):
        _git(bare, "config", key, value)
