"""A stand-in for ssh in tests and jobs: ``RIHMA_SSH_PROGRAM='["<python>", "tests/fake_ssh.py"]'``.

It is called exactly as kernel/machine_ssh.py calls ssh (``[-v] SSH_OPTS -- <address> <remote command>``) and as git
calls the pinned ``GIT_SSH_COMMAND`` (``SSH_OPTS [git's own -o/-p] <address> "git upload-pack '<path>'"``). It
refuses to run without ``BatchMode=yes`` and ``StrictHostKeyChecking=yes``, and a call of its own without ``--``
before the address. A machine is a folder: ``$FAKE_SSH_ROOT/<host>``; a remote path is read under it (``/srv/app``
and ``C:/work/app`` as ``srv/app`` and ``C/work/app``, ``~/x`` and ``x`` under ``home``). The one remote command is
parsed with shlex and run only when it is one of machine_ssh's COMMANDS or ``git upload-pack``; host ``sleepy``
answers as a machine that is off (exit 255, "Connection timed out"), host ``nogit`` as a machine without git.
"""

import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT_ENV = "FAKE_SSH_ROOT"


def _fail(code: int, text: str) -> None:
    sys.stderr.write(text + "\n")
    sys.exit(code)


def _split(argv: list[str]) -> tuple[list[str], str, str, bool]:
    """(options, address, remote command, whether '--' came before the address)."""
    opts: list[str] = []
    i, dashed = 0, False
    while i < len(argv):
        a = argv[i]
        if a == "--":
            dashed, i = True, i + 1
            break
        if a in ("-o", "-p", "-l", "-i", "-F"):
            opts += argv[i:i + 2]
            i += 2
            continue
        if a.startswith("-"):
            opts.append(a)
            i += 1
            continue
        break
    rest = argv[i:]
    if len(rest) != 2:
        _fail(2, f"fake ssh: one address and one remote command, got {rest!r}")
    return opts, rest[0], rest[1], dashed


def _local(host_dir: Path, remote: str) -> Path:
    p = remote.replace("\\", "/")
    if p.startswith("~/"):
        p = "home/" + p[2:]
    elif len(p) > 2 and p[1] == ":" and p[2] == "/":
        p = p[0] + p[2:]
    elif not p.startswith("/"):
        p = "home/" + p
    return host_dir / p.lstrip("/")


def _checked(opts: list[str], dashed: bool, upload: bool) -> None:
    for need in ("BatchMode=yes", "StrictHostKeyChecking=yes"):
        if need not in opts:
            _fail(2, f"fake ssh: refused without -o {need}")
    if not dashed and not upload:
        _fail(2, "fake ssh: refused: no '--' before the address")


def main(argv: list[str]) -> int:
    opts, address, remote, dashed = _split(argv)
    words = shlex.split(remote)
    upload = words[:2] == ["git", "upload-pack"] and len(words) == 3
    _checked(opts, dashed, upload)
    host = address.split("@")[-1]
    if "-v" in opts:
        sys.stderr.write(f"debug1: Connecting to {host} port 22.\n")
    if host == "sleepy":
        _fail(255, f"ssh: connect to host {host} port 22: Connection timed out")
    if "-v" in opts:
        sys.stderr.write(f"debug1: Authenticated to {host} using \"publickey\".\n")
    if host == "nogit":
        _fail(127, "bash: line 1: git: command not found")
    host_dir = Path(os.environ[ROOT_ENV]) / host
    if upload:
        return subprocess.run(["git", "upload-pack", str(_local(host_dir, words[2]))], check=False).returncode
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from kernel.machine_ssh import COMMANDS

    i = words.index("-C") if "-C" in words[:-1] else -1
    shape = [*words[:i + 1], "P", *words[i + 2:]]
    if i < 0 or not any(shlex.split(t.format(path='"P"')) == shape for t in COMMANDS.values()):
        _fail(2, f"fake ssh: refused: {remote!r} is not one of machine_ssh's COMMANDS")
    asked, local = words[i + 1], _local(host_dir, words[i + 1])
    words[i + 1] = str(local)
    got = subprocess.run(words, capture_output=True, check=False)
    out = got.stdout
    for form in {local.as_posix(), local.resolve().as_posix()}:     # the machine's own path, as it was asked
        out = out.replace(form.encode("utf-8"), asked.encode("utf-8"))
    sys.stdout.buffer.write(out)
    sys.stderr.buffer.write(got.stderr)
    return got.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
