"""Reading another machine over ssh, safely: the one place in Rihmasto that builds an ssh command line.

Every read on another machine goes through here: a project's official copy (its probe, its origin, its status and
git's fetch), a deployment's fixed read-only templates, a development probe piped on stdin, an insight folder read by
sftp. Nothing else composes ssh options, so the rules below hold for each of them:

- **only registered ssh machines** (``machine_for_read``): the machines list is the allow-list, and the address comes
  from it, never from a request;
- **the person's own ssh**: the system ``ssh`` with the person's ``~/.ssh/config`` and keys; no ``-F``, no ``-i``,
  nothing stored. ``RIHMA_SSH_PROGRAM`` (a JSON argv list, read from the process environment only) is a test seam;
- **never interactive, never forwarding** (``SSH_OPTS``): batch mode, an unknown host key fails (the command line wins
  over a person's ``accept-new``), known_hosts is never rewritten, no agent, X11 or port forwarding, no local
  command, no tty, no shared connection left behind;
- **no injection**: the address follows ``--``; a remote command is a caller's constant template in which only
  values passed through ``quoted`` (a charset that is literal inside double quotes in sh, cmd.exe and PowerShell)
  are substituted; a remote command holding a newline or starting with ``-`` is refused;
- **untrusted output**: capped at ``MAX_OUT`` (more is ``too_large``, not measured), parsed by the caller, and ssh's
  stderr only classified and then ``redact``-ed, so no address, user, IP or key path is kept;
- **timeouts**: ``ConnectTimeout`` plus a subprocess timeout; a timeout is the verdict ``timeout``, never a hang;
- **one timeout per sleeping machine**: ``mark``/``seen``/``down`` keep, in ``_factory/machine_seen.json`` (shared by
  the cockpit, the automations poller and command-line jobs), when each machine last answered and whether its last
  try failed. A read skips a machine that did not answer in the last ``DOWN_S`` seconds unless a person asked
  (``force``). ``run_remote``, ``run``, ``run_sftp`` and ``fetch`` take ``factory`` as a required keyword, so no
  caller leaves the memo out by omission.

Without ``-v`` (``verbose``), only exit 255 (ssh's own failure) is a connection verdict, and ``session_reset`` reads
as ``unknown``: the probe, the status and Test connection run with ``-v``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel import machines, reach
from kernel.machine_seen import DOWN_S, SEEN, down, mark, seen
from kernel.machine_seen import now as _now
from kernel.machine_seen import stamp as _stamp
from kernel.remote_io import WHY_MAX, Runner, capped_runner, redact

CONNECT_S = 10                     # ssh ConnectTimeout
STATUS_S = 60                      # one remote git status (a large working copy)
FETCH_S_TIMEOUT = 300              # a fetch after the first one (an adoption uses its own job's limit)
MAX_OUT = 16 * 1024 * 1024         # bytes of remote output kept; more is "not measured: too large"
SSH_OPTS = ("-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no",
            "-o", f"ConnectTimeout={CONNECT_S}", "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
            "-o", "ClearAllForwardings=yes", "-o", "PermitLocalCommand=no", "-o", "RequestTTY=no",
            "-o", "ControlMaster=no", "-o", "ControlPath=none")
UPLOAD_PACK = "git upload-pack"    # git.exe on PATH there; Git for Windows keeps git-upload-pack.exe off it
PREFIX = "machine:"                # a source "machine:<name>:<path>"
PATH_RE = re.compile(r"(?:~/|/|[A-Za-z]:/)?[\w .+,-]+(?:/[\w .+,-]+)*/?\Z")
PATH_MAX = 300
_REFUSED_CHARS = "\"'$`%!^&|;<>()*?[]{}#"
SFTP_PATH = re.compile(r"[A-Za-z0-9 ._~/:()+,-]{1,240}\Z")
USERS = ("developer", "it")        # who may use a registered machine for one project's read (C14)
PROGRAM_ENV, SFTP_ENV = "RIHMA_SSH_PROGRAM", "RIHMA_SFTP_PROGRAM"

COMMANDS = {                       # the whole list of what Rihmasto's own reads run there; only the path varies
    "probe": "git -C {path} rev-parse --is-inside-work-tree --show-toplevel",
    "origin": "git -C {path} config --get remote.origin.url",
    "status": ("git --no-optional-locks -c core.fsmonitor=false -c core.untrackedCache=false "
               "-c submodule.recurse=false -C {path} status --porcelain=v2 --branch -z --untracked-files=all "
               "--ignore-submodules=all"),
}
VERBOSE = ("probe", "status")      # run with -v, so every connection verdict (session_reset too) is told apart

VERDICTS_THERE = {                 # beside reach.VERDICTS, for a read that got past the connection
    "no_git_there": "the machine answers, but git is not installed or not on the PATH of that account",
    "not_found_there": "the folder is not there on that machine",
    "not_git_there": "the folder on that machine is not a git working copy",
    "not_top_there": "the folder is inside a git working copy, not its top folder",
    "not_trusted_there": "git there refuses the folder: it belongs to another account (dubious ownership)",
    "remote_shell": "the machine's SSH server runs a shell that git's fetch does not work in (cmd.exe)",
    "unreadable_there": "the machine answered with output Rihmasto cannot read (its shell changed it)",
    "too_large": "the machine answered with more than Rihmasto reads at once",
    "remote_error": "the command ran on that machine and failed there",
    "not_tried": "not tried again: it did not answer a moment ago",
}

# stderr of a command that ran on the machine (exit not 255), read in this order: the first that matches is it
_THERE = (("not_trusted_there", ("detected dubious ownership",)),
          ("no_git_there", ("is not recognized as an internal or external command", "The term 'git' is not recognized",
                            "git: command not found", "git: not found", "command not found")),
          ("not_found_there", ("cannot change to", "No such file or directory", "The system cannot find the path",
                               "Cannot find path", "does not exist")),
          ("not_git_there", ("not a git repository", "does not appear to be a git repository")))
# what git's fetch prints when cmd.exe kept the single quotes of git-upload-pack '<path>' (or has no git)
_SHELL = re.compile(r"is not recognized|The filename, directory name, or volume label syntax is incorrect|"
                    r"''[^'\n]+'' does not appear to be a git repository")


class RemoteRefused(ValueError):
    """A machine, a path or a command this module will not run, with the reason."""


class FetchFailed(RuntimeError):
    """A fetch from a machine that did not work: its verdict, and a reason with no address in it."""

    def __init__(self, verdict: str, why: str) -> None:
        super().__init__(why)
        self.verdict = verdict


# -- paths --------------------------------------------------------------------------------------------------------

def remote_path(text: str) -> str:
    """A folder on another machine, validated and normalised (``\\`` -> ``/``; ``~/x`` kept); else RemoteRefused."""
    raw = str(text or "").strip()
    path = raw.replace("\\", "/")
    if not path:
        raise RemoteRefused("name the folder on that machine")
    if len(path) > PATH_MAX:
        raise RemoteRefused(f"a folder on another machine is at most {PATH_MAX} characters")
    if any(ord(c) < 32 or ord(c) == 127 for c in path):
        raise RemoteRefused("a folder on another machine holds no control characters or new lines")
    bad = sorted({c for c in path if c in _REFUSED_CHARS})
    if bad:
        raise RemoteRefused(f"a folder on another machine may not hold {' '.join(bad)}: rename it, or read a folder "
                            "above it")
    if path.startswith("-"):
        raise RemoteRefused("a folder on another machine may not start with '-'")
    if any(part == ".." for part in path.split("/")):
        raise RemoteRefused("a folder on another machine is named without '..'")
    if not PATH_RE.match(path):
        raise RemoteRefused("a folder on another machine is an absolute path (/srv/app, C:/work/app) or one under "
                            "the account's home (~/work/app), of letters, digits, spaces and _ . + , -")
    return path


def command_path(path: str) -> str:
    """The path as a remote command names it: ``~/x`` is ``x`` (ssh starts in the account's home); else as is."""
    return path[2:] if path.startswith("~/") else path


def quoted(path: str) -> str:
    """The path double-quoted for a remote command. Its charset makes it literal in sh, cmd.exe and PowerShell."""
    return '"' + command_path(remote_path(path)) + '"'


def sftp_path(text: str) -> str:
    """A folder for an sftp batch: no new line, quote, backslash, ``!`` (a local shell command in batch mode), glob
    or leading ``-``; a ``~/`` prefix is dropped (sftp starts in the account's home)."""
    path = str(text or "").strip()
    if path.startswith("~/"):
        path = path[2:]
    if not SFTP_PATH.match(path) or path.startswith("-") or any(p == ".." for p in path.split("/")):
        raise RemoteRefused("an sftp folder is letters, digits, spaces and . _ ~ / : ( ) + , - (a Windows folder as "
                            "/C:/Users/...), not starting with '-' and without '..'")
    return path


# -- the ssh program and its options ------------------------------------------------------------------------------

def _seam(name: str) -> list[str] | None:
    raw = os.environ.get(name)
    if not raw:
        return None
    try:
        argv = json.loads(raw)
    except ValueError:
        return None
    return [str(a) for a in argv] if isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv) else None


def ssh_program() -> list[str]:
    """The person's own ssh client (the PATH entry ``reach.test_ssh``'s bare ``ssh`` resolves to), or [] when there is
    none. Test seam: ``RIHMA_SSH_PROGRAM`` (a JSON argv list)."""
    seam = _seam(PROGRAM_ENV)
    if seam:
        return seam
    found = shutil.which("ssh")
    return [found] if found else []


def sftp_program() -> list[str]:
    seam = _seam(SFTP_ENV)
    if seam:
        return seam
    found = shutil.which("sftp")
    return [found] if found else []


def ssh_command() -> str:
    """The same program and ``SSH_OPTS`` as one shell string, for ``GIT_SSH_COMMAND`` and ``core.sshCommand``: each
    word single-quoted with forward slashes (Git for Windows runs it through sh, which eats backslashes and splits
    "Program Files"). A program path holding a single quote is refused."""
    program = ssh_program()
    if not program:
        raise RemoteRefused("this machine has no ssh client")
    words = [w.replace("\\", "/") for w in (*program, *SSH_OPTS)]
    if any("'" in w for w in words):
        raise RemoteRefused("the ssh program's path holds a quote: install ssh in a folder without one")
    return " ".join(f"'{w}'" for w in words)


def _address(machine: dict[str, Any]) -> str:
    address = str(machine.get("address") or "")
    if not machines.SSH_ADDRESS.match(address) or address.startswith("-"):
        raise RemoteRefused(f"{machine.get('name') or 'the machine'} has no ssh address Rihmasto can use")
    return address


def ssh_argv(machine: dict[str, Any], remote: str, *, verbose: bool = False) -> list[str]:
    """``ssh [-v] SSH_OPTS -- <address> <remote>``. ``remote`` is a caller's constant template with quoted values."""
    if not remote or "\n" in remote or "\r" in remote or "\0" in remote or remote.lstrip().startswith("-"):
        raise RemoteRefused("a remote command is one line, not starting with '-'")
    return [*(ssh_program() or ["ssh"]), *(["-v"] if verbose else []), *SSH_OPTS, "--", _address(machine), remote]


def argv(machine: dict[str, Any], what: str, path: str) -> list[str]:
    """The argv of one of ``COMMANDS`` on ``machine`` for ``path``."""
    if what not in COMMANDS:
        raise RemoteRefused(f"{what!r} is not one of the reads Rihmasto runs on another machine")
    return ssh_argv(machine, COMMANDS[what].format(path=quoted(path)), verbose=what in VERBOSE)


def sftp_argv(machine: dict[str, Any]) -> list[str]:
    """``sftp -b - SSH_OPTS -- <address>``: the batch comes on stdin, one ``ls``/``get`` line per read."""
    program = sftp_program()
    if not program:
        raise RemoteRefused("this machine has no sftp client")
    return [*program, "-b", "-", *SSH_OPTS, "--", _address(machine)]


def git_url(machine: dict[str, Any], path: str) -> str:
    """The scp form git fetches from: ``<address>:<path>``. A one-letter host would read as a Windows drive."""
    address = _address(machine)
    if len(address.split("@")[-1]) < 2:
        raise RemoteRefused("a machine's host name for git is at least two characters (one would read as a drive)")
    return f"{address}:{command_path(remote_path(path))}"


def machine_for_read(factory: Any, name: str) -> dict[str, Any]:
    """A registered machine reached by ssh with an address; else RemoteRefused with what to do instead."""
    m = machines.get(factory, name)
    if m is None:
        raise RemoteRefused(f"there is no machine {name!r}: register it in Settings, Machines first")
    if m.get("reach") == "https":
        raise RemoteRefused(f"{m['name']} is reached over https: an https front carries asks, not git; register its "
                            "ssh address too")
    if m.get("reach") != "ssh":
        raise RemoteRefused(f"nothing connects to {m['name']}: ask the agent there")
    _address(m)
    return m


def may_use(persona: str) -> bool:
    """Whether a persona may use an already registered machine for one project's read (moving the official copy, a
    deployment's ssh reader, an insight folder): a developer or IT. Registering a machine stays machines.editors."""
    return persona in USERS


# -- running it ---------------------------------------------------------------------------------------------------

NOT_ANSWERED = ("dns", "no_route", "refused", "timeout", "unknown", "no_tool", "not_tried")
ANSWERED_THERE = ("no_git_there", "not_found_there", "not_git_there", "not_top_there", "not_trusted_there",
                  "remote_error")     # the machine answered about the read itself: measured, not a connection fault


def _result(machine: dict[str, Any], verdict: str, tried: str, *, code: int | None = None, out: bytes = b"",
            err: str = "") -> dict[str, Any]:
    ok = verdict == "ok"
    return {"ok": ok, "verdict": verdict, "code": code, "out": out if ok else b"", "tried": tried,
            "why": None if ok else (redact(err, machine) or words(verdict)),
            "measured": ok or verdict in ANSWERED_THERE, "answered": verdict not in NOT_ANSWERED}


def _not_tried(factory: Any, name: str, force: bool) -> str | None:
    """Why ``name`` is not tried now (it was ``down`` a moment ago and no person asked), or None to try it."""
    if factory is None or force or not name or not down(factory, name):
        return None
    last = seen(factory, name)
    return f"{name} did not answer at {last.get('tried')} ({words(str(last.get('verdict') or 'unknown'))})"


def _attempt(machine: dict[str, Any], cmd: list[str], stdin: bytes | None, *, factory: Any, force: bool,
             runner: Runner | None, timeout: float, max_out: int, cwd: Any = None) -> dict[str, Any]:
    """Run one ssh or sftp command line: the memo first, then the capped runner, the verdict, ``mark`` and redact."""
    tried = _stamp(_now(factory))
    name = str(machine.get("name") or "")
    skipped = _not_tried(factory, name, force)
    if skipped:
        return _result(machine, "not_tried", tried, err=skipped)
    if runner is None and (not cmd or not cmd[0]):
        return _result(machine, "no_tool", tried)
    try:
        code, out, raw = (runner or capped_runner(max_out, cwd=cwd))(cmd, stdin, timeout)
    except subprocess.TimeoutExpired:
        code, out, raw = 255, b"", b"ssh: connect: Connection timed out"
    except OSError as exc:
        return _result(machine, "no_tool", tried, err=str(exc))
    err = raw.decode("utf-8", "replace")
    verdict = "too_large" if len(out) > max_out else classify(code, err)
    if factory is not None and name:
        mark(factory, name, verdict not in NOT_ANSWERED, verdict)
    return _result(machine, verdict, tried, code=code, out=out, err=err)


def run_remote(machine: dict[str, Any], remote: str, *, factory: Any, stdin: bytes | None = None,
               verbose: bool = False, force: bool = False, runner: Runner | None = None, timeout: float = STATUS_S,
               max_out: int = MAX_OUT) -> dict[str, Any]:
    """Run one remote command a caller built from its constant template, read-only, never raising for the machine.

    Returns ``{"ok", "verdict", "code", "out" (bytes, capped; empty unless ok), "why" (redacted, or None), "tried",
    "measured", "answered"}``. ``measured`` is False when the read could not be taken (no answer, too large, not
    tried): never a failure, never zero. ``factory`` is required, so the memo is never left out by omission (None
    only where there is no factory: a test, a one-off probe): a machine ``down`` is not tried again unless ``force``
    (a person asked), and every try is ``mark``-ed (last seen)."""
    cmd = ssh_argv(machine, remote, verbose=verbose)
    if runner is None and not ssh_program():
        cmd = []
    return _attempt(machine, cmd, stdin, factory=factory, force=force, runner=runner, timeout=timeout,
                    max_out=max_out)


SFTP_S = 120                       # one sftp batch (a listing, or the files of one read)
LOCAL_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}(?:\.[A-Za-z0-9]{1,12})?\Z")


def _sftp_line(line: Any) -> str:
    """``ls -ln "<path>"`` or ``get "<path>" <local name>``: a checked path, a bare local name (no folder)."""
    parts = tuple(line) if isinstance(line, (tuple, list)) else ()
    if parts[:1] == ("ls",) and len(parts) == 2:
        return f'ls -ln "{sftp_path(parts[1])}"'
    if parts[:1] == ("get",) and len(parts) == 3:
        if not LOCAL_NAME.match(str(parts[2])):
            raise RemoteRefused("a fetched file is named by Rihmasto with a bare name (f0001.md), never a path")
        return f'get "{sftp_path(parts[1])}" {parts[2]}'
    raise RemoteRefused("an sftp read is ('ls', path) or ('get', path, local name): nothing else runs there")


def run_sftp(machine: dict[str, Any], lines: list[Any], *, factory: Any, force: bool = False,
             runner: Runner | None = None, timeout: float = SFTP_S, max_out: int = MAX_OUT,
             cwd: Any = None) -> dict[str, Any]:
    """One sftp batch on ``machine`` (``sftp_argv``), its lines checked and fed on stdin, run in ``cwd`` (where
    ``get`` writes): ``run_remote``'s result, memo, cap and redaction. Without ``-v``, ``session_reset`` reads as
    ``unknown``."""
    if not lines:
        raise RemoteRefused("an sftp read names at least one ls or get")
    batch = "".join(_sftp_line(line) + "\n" for line in lines).encode("utf-8")
    cmd = [*(sftp_program() or [""]), "-b", "-", *SSH_OPTS, "--", _address(machine)]
    return _attempt(machine, cmd, batch, factory=factory, force=force, runner=runner, timeout=timeout,
                    max_out=max_out, cwd=cwd)


def _top_ok(top: str, path: str) -> bool:
    """Whether git's top folder is the folder asked for (upload-pack serves a top folder only)."""
    t = top.strip().replace("\\", "/").rstrip("/")
    p = command_path(remote_path(path)).rstrip("/")
    if path.startswith("~/") or not (p.startswith("/") or re.match(r"[A-Za-z]:/", p)):
        return t.endswith("/" + p) or t == p
    return t.casefold() == p.casefold() if re.match(r"[A-Za-z]:/", p) else t == p


def run(machine: dict[str, Any], what: str, path: str, *, factory: Any, runner: Runner | None = None,
        timeout: float = STATUS_S, force: bool = False) -> dict[str, Any]:
    """One of ``COMMANDS`` on ``machine`` for ``path``: ``run_remote``'s result, where a probe whose top folder is
    not the path is ``not_top_there`` and a status without git's NUL-separated header is ``unreadable_there`` (a
    shell re-encoded it): both answered, neither measured."""
    remote = COMMANDS[what].format(path=quoted(path)) if what in COMMANDS else ""
    if not remote:
        raise RemoteRefused(f"{what!r} is not one of the reads Rihmasto runs on another machine")
    got = run_remote(machine, remote, verbose=what in VERBOSE, force=force, runner=runner, timeout=timeout,
                     factory=factory)
    if not got["ok"]:
        return got
    text = got["out"].decode("utf-8", "replace")
    bad = None
    if what == "probe":
        lines = [ln for ln in text.splitlines() if ln.strip()]
        bad = None if len(lines) >= 2 and lines[0].strip() == "true" and _top_ok(lines[1], path) else "not_top_there"
    elif what == "status" and (b"\0" not in got["out"] or b"# branch." not in got["out"]):
        bad = "unreadable_there"
    if bad:
        return got | {"ok": False, "verdict": bad, "out": b"", "why": words(bad), "measured": bad == "not_top_there"}
    return got


# -- what went wrong, and how to fix it ---------------------------------------------------------------------------

def classify(code: int, err: str, *, fetch: bool = False) -> str:
    """The verdict of a read: ``ok``; for exit 255 (ssh's own failure) reach's connection verdicts; otherwise a
    verdict of ``VERDICTS_THERE`` from what the machine said, or ``remote_error``. ``fetch``: git's fetch, whose
    exit is git's own (128) even when ssh failed, and whose cmd.exe failure is ``remote_shell``."""
    if code == 0:
        return "ok"
    if code == 255:
        return reach.classify_ssh(code, err)
    if fetch and _SHELL.search(err):
        return "remote_shell"
    for verdict, needles in _THERE:
        if any(n in err for n in needles):
            return verdict
    if fetch and "Could not read from remote repository" in err:
        return reach.classify_ssh(255, err)
    return "remote_error"


def words(verdict: str) -> str:
    return VERDICTS_THERE.get(verdict) or reach.VERDICTS.get(verdict) or verdict


_THERE_FIX: dict[str, Callable[[str, str], list[str]]] = {
    "no_git_there": lambda s, p: ["Install Git for the account Rihmasto connects as on that machine, and make sure "
                                  "git is on that account's PATH", "Then test again"],
    "not_found_there": lambda s, p: [f"Check the folder's path on that machine ({p or 'as written'}); a path that "
                                     "starts with ~/ is read from the account's home", "Then read again"],
    "not_git_there": lambda s, p: ["Point at the repository's own folder on that machine (the one holding .git)"],
    "not_top_there": lambda s, p: ["Give the repository's top folder (git rev-parse --show-toplevel there), not a "
                                   "folder inside it"],
    "not_trusted_there": lambda s, p: [f"On that machine, as the account Rihmasto connects as: git config --global "
                                       f"--add safe.directory {p or '<the folder>'}",
                                       "Or connect as the account that owns the folder"],
    "remote_shell": lambda s, p: ["On that machine, in an administrator PowerShell, make PowerShell the SSH server's "
                                  "shell: New-ItemProperty -Path HKLM:\\SOFTWARE\\OpenSSH -Name DefaultShell -Value "
                                  "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe -PropertyType "
                                  "String -Force", "Or connect as an account whose shell is PowerShell",
                                  "Then read again"],
    "unreadable_there": lambda s, p: ["The machine's shell changed the output (Windows PowerShell 5.1 does): make "
                                      "PowerShell 7 (pwsh.exe) the SSH server's DefaultShell, or use sh",
                                      "Then read again"],
    "too_large": lambda s, p: ["Read a smaller folder, or ask the agent there to commit and push the work"],
    "remote_error": lambda s, p: ["Run the same read by hand on that machine and read its error"],
    "not_tried": lambda s, p: ["Read now tries it again at once"],
}


def fix(verdict: str, system: str = "unknown", address: str = "", *, path: str = "") -> list[str]:
    """The steps that fix ``verdict`` on a machine running ``system``: reach's for a connection verdict."""
    own = _THERE_FIX.get(verdict)
    return own(system, path) if own else reach.fix(verdict, system, address=address)


# -- git over ssh (kernel/machine_git.py, imported when used: it builds on this module) ------------------------------

def git_env() -> dict[str, str]:
    """adopt's git environment with this module's ssh command pinned (kernel/machine_git.py)."""
    return __import__("kernel.machine_git", fromlist=["git_env"]).git_env()


def fetch(bare: Path, remote: str, *, machine: dict[str, Any], factory: Any, timeout: float = FETCH_S_TIMEOUT,
          force: bool = False) -> None:
    """``git fetch -q --prune <remote>`` in Rihmasto's own mirror from ``machine``; FetchFailed when it fails
    (kernel/machine_git.py). Like ``run_remote``, with the memo: a machine ``down`` is not tried again unless
    ``force`` (FetchFailed ``not_tried``), and every try is ``mark``-ed."""
    name = str(machine.get("name") or "")
    skipped = _not_tried(factory, name, force)
    if skipped:
        raise FetchFailed("not_tried", skipped)
    try:
        __import__("kernel.machine_git", fromlist=["fetch"]).fetch(bare, remote, timeout=timeout, machine=machine)
    except FetchFailed as exc:
        if factory is not None and name and exc.verdict != "no_tool":
            mark(factory, name, exc.verdict not in NOT_ANSWERED, exc.verdict)
        raise
    if factory is not None and name:
        mark(factory, name, True, "ok")


def configure_remote(bare: Path, remote: str, url: str | None = None) -> None:
    """Make ``remote`` of the mirror a fetch-only ssh remote (kernel/machine_git.py)."""
    __import__("kernel.machine_git", fromlist=["configure_remote"]).configure_remote(bare, remote, url)


__all__ = ["COMMANDS", "DOWN_S", "FetchFailed", "RemoteRefused", "SEEN", "SSH_OPTS", "VERDICTS_THERE", "WHY_MAX",
           "argv", "capped_runner", "classify", "command_path", "configure_remote", "down", "fetch", "fix", "git_env",
           "git_url", "machine_for_read", "mark", "may_use", "quoted", "redact", "remote_path", "run", "run_remote",
           "run_sftp", "seen", "sftp_argv", "sftp_path", "ssh_argv", "ssh_command", "ssh_program", "words"]
