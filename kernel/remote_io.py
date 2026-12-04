"""Output from another machine is untrusted: read it capped, and keep no address of it (kernel/machine_ssh.py).

- ``capped_runner``: the default way kernel/machine_ssh.py runs ssh or sftp. No shell; stdin closed unless input is
  given; stdout kept up to a cap while it is read (one byte more tells "too large" from "enough"), stderr likewise; at
  the timeout every process is stopped and ``subprocess.TimeoutExpired`` raised, never a hang.
- ``redact``: ssh's or git's words with the address, its host and user, the machine's other names, the host names
  ssh prints (the HostName a person's ssh config resolves an alias to differs from the registered alias), any other
  dotted host name that is not part of a path, IP addresses, key and known_hosts paths and ssh's debug lines taken
  out, cut at ``WHY_MAX``. What is kept as a reason (a record, a view, an ask) never says where a machine is or who
  it is reached as.
"""

from __future__ import annotations

import contextlib
import ipaddress
import re
import subprocess
import threading
from collections.abc import Callable
from typing import IO, Any

MAX_ERR = 256 * 1024               # bytes of stderr read for a verdict
WHY_MAX = 300                      # a redacted reason, cut at a word

# argv, stdin, timeout -> exit code, stdout, stderr
Runner = Callable[[list[str], "bytes | None", float], tuple[int, bytes, bytes]]


def _pump(stream: IO[bytes], cap: int, into: list[bytes]) -> None:
    """Read a stream to its end, keeping at most ``cap + 1`` bytes, so the writer is never blocked."""
    kept = 0
    while True:
        chunk = stream.read(65536)
        if not chunk:
            return
        if kept <= cap:
            into.append(chunk[: cap + 1 - kept])
            kept += len(into[-1])


def _feed(stream: IO[bytes], data: bytes) -> None:
    """Write the input and close it; the other end closing its input early is no error (what it printed says why)."""
    with contextlib.suppress(OSError):
        stream.write(data)
    with contextlib.suppress(OSError):
        stream.close()


def capped_runner(max_out: int, cwd: Any = None) -> Runner:
    """A runner keeping at most ``max_out + 1`` bytes of stdout, run in ``cwd`` when given (see the module's
    docstring)."""

    def run(cmd: list[str], stdin: bytes | None, timeout: float) -> tuple[int, bytes, bytes]:
        out: list[bytes] = []
        err: list[bytes] = []
        with subprocess.Popen(cmd, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd) as proc:
            assert proc.stdout is not None and proc.stderr is not None
            threads = [threading.Thread(target=_pump, args=(proc.stdout, max_out, out), daemon=True),
                       threading.Thread(target=_pump, args=(proc.stderr, MAX_ERR, err), daemon=True)]
            if stdin is not None and proc.stdin is not None:
                threads.append(threading.Thread(target=_feed, args=(proc.stdin, stdin), daemon=True))
            for t in threads:
                t.start()
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            finally:
                for t in threads:
                    t.join(timeout=5)
        return code, b"".join(out), b"".join(err)

    return run


_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6 = re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")
_KEYS = re.compile(r"\S*(?:[/\\]\.ssh[/\\]|known_hosts|id_(?:rsa|ed25519|ecdsa|dsa))\S*")
_NOISE = re.compile(r"^\s*(?:debug\d:|OpenSSH_|Warning: Permanently added).*$", re.MULTILINE)
# where ssh names the host it resolved (with an account name before it on a refused login)
_SAID = re.compile(r"\b(connect to host|resolve hostname|Authenticated to|Connecting to|Connection to|"
                   r"Connection (?:closed|reset) by|Disconnected from|Received disconnect from)"
                   r"( (?:authenticating|invalid) user \S+)? (?!peer\b)([^\s:,;()\[\]]+)")
# a dotted host name not inside a path (a web address's host is one); its last label is letters, not a file's type
_DOTTED = re.compile(r"(?<![\w.\\-])(?<![^/]/)(?<!^/)[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
                     r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+(?![\w/\\-]|\.\w)", re.MULTILINE)
# "<account>@<host>:" (ssh's "Permission denied", an scp-form address): the account and HostName ssh config chose
_DENIED_AT = re.compile(r"(?<![\w.+-])[A-Za-z0-9._+-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?=:)")
_ACCOUNT = re.compile(r"(?<![\w.+-])[A-Za-z0-9._+-]+@(?=[A-Za-z0-9<\[])")     # any other account@host
_URL_HOST = re.compile(r"(?<=://)(?:[^@/\s]+@)?[^/\s:?#@]+")      # a web address's account and host
_FILE_TYPES = frozenset(
    "md markdown txt py pyc pyi exe json jsonl ndjson git pub js mjs cjs ts tsx jsx html htm css scss yml yaml toml "
    "lock log cfg conf ini sh bash ps1 psm1 bat cmd dll so dylib pack idx keep zip gz tgz tar xz rs go java kt c h cc "
    "cpp hpp cs rb php sql csv tsv xml lnk tmp bak orig rej diff patch png jpg jpeg gif svg ico pdf whl egg env "
    "sample bundle".split())


def _ip_like(word: str) -> bool:
    try:
        ipaddress.ip_address(word.strip("[]"))
    except ValueError:
        return False
    return True


def _drop(text: str, word: str, instead: str, *, case: bool = False, host: bool = False) -> str:
    """``text`` with ``word`` replaced; a ``host`` takes its domain suffix with it (``gpu`` in ``gpu.corp.example``)."""
    if not word or len(word) < 2:
        return text
    tail = r"(?:\.[A-Za-z0-9-]+)*" if host else ""
    return re.sub(rf"(?<![\w.<-]){re.escape(word)}{tail}(?![\w>-])", instead, text,
                  flags=0 if case else re.IGNORECASE)


def _said(match: re.Match[str], name: str) -> str:
    """ssh's own words, with the host it named (and the account it tried) taken out."""
    user = f" {match.group(2).split()[0]} user <user>" if match.group(2) else ""
    return f"{match.group(1)}{user} <{name}>"


def _dotted(match: re.Match[str]) -> str:
    """``<host>`` for a dotted name whose last label is a word, not a file's type or a version number."""
    word = match.group(0)
    last = word.rsplit(".", 1)[1]
    host = last.isalpha() and 2 <= len(last) <= 24 and last.lower() not in _FILE_TYPES
    return "<host>" if host else word


def redact(text: str, machine: dict[str, Any]) -> str:
    """``text`` with nothing in it that says where ``machine`` is (see the module's docstring)."""
    name = str(machine.get("name") or "machine")
    s = _NOISE.sub("", str(text or ""))
    address = str(machine.get("address") or "")
    user, _, host = address.rpartition("@")
    for word in (address, host, *(str(a) for a in machine.get("aliases") or [])):
        s = _drop(s, word, f"<{name}>", host=True)
    s = _SAID.sub(lambda m: _said(m, name), s)
    s = _DENIED_AT.sub("<user>@<host>", s)
    s = _ACCOUNT.sub("<user>@", s)
    s = _drop(s, user, "<user>", case=True)
    s = _KEYS.sub("<ssh file>", s)
    s = _IPV4.sub("<ip>", s)
    s = _IPV6.sub(lambda m: "<ip>" if _ip_like(m.group(0)) else m.group(0), s)
    s = _URL_HOST.sub("<host>", s)
    s = _DOTTED.sub(_dotted, s)
    s = " ".join(s.split())
    return s if len(s) <= WHY_MAX else s[:WHY_MAX].rsplit(" ", 1)[0] + " …"
