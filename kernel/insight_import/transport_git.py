"""A git repository as an insight feed (FR-INS4): a fetch-only mirror in Rihmasto's own records.

- **The address** (``checked``): ``https://…``, ``ssh://…`` or ``host:path``. Anything holding ``::`` or starting
  with ``ext:``, ``fd:`` or ``file:`` is refused before git is asked anything (``ext::sh -c …`` matches the scp
  form's pattern), and so is an address or a host starting with ``-``. An https host that is, or resolves to, a
  private or local address is refused unless it is a listed machine's.
- **The mirror**: ``_factory/insight_mirrors/<holder>-<feed>.git``, bare; its one remote ``origin`` fetch-only (its
  push address is not a transport), no tags; over ssh the ssh command pinned by kernel/machine_ssh.py.
- **The fetch**: one shallow ref, with no credential helper, no askpass, no prompt, no LFS, curl's low-speed limits,
  only the https and ssh protocols, no https redirect followed, over https the name pinned to the address that was
  checked (``http.curloptResolve``, so a name cannot answer differently when git connects), and a timeout that
  stops git and its helpers (kernel/adopt.py ``_run``). A mirror over ``record.MIRROR_MAX`` packed is removed and
  said ``too_big``.
- **The read**: ``ls-tree`` of the fetched commit under the feed's folder, then every kept file in one
  ``git cat-file --batch`` (kernel/git_batch.py), with the same name and size rules as a folder.
- **Not read now, never failed**: no ssh client, no git, or a mirror git cannot work on is ``no_tool`` with its fix.

Tests replace ``RUNNER["git"]`` (``argv, cwd, env, timeout -> (code, out, err)``).
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import stat
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kernel.insight_import import record
from kernel.insight_import.transport import NAME, FeedUnread, outward

REF = re.compile(r"[A-Za-z0-9._/-]{1,100}\Z")
SUBDIR = re.compile(r"[A-Za-z0-9 ._/-]{0,200}\Z")
SSH_URL = re.compile(r"ssh://(?:[\w.-]+@)?[A-Za-z0-9][A-Za-z0-9.-]*(?::\d{1,5})?/[A-Za-z0-9._~/-]+\Z")
TIMEOUT = 120
PROTOCOLS = ["-c", "protocol.allow=never", "-c", "protocol.https.allow=always", "-c", "protocol.ssh.allow=always",
             "-c", "http.followRedirects=false"]
RUNNER: dict[str, Callable[..., tuple[int, str, str]] | None] = {"git": None}


def checked(factory: Any, text: str) -> dict[str, Any]:
    """``{address, transport: https|ssh, machine}`` of a git feed's address; ValueError when it is not one."""
    from kernel import machines, project_origin

    address = str(text or "").strip()
    low = address.lower()
    if (not address or "::" in address or low.startswith(("ext:", "fd:", "file:", "-"))
            or any(c.isspace() for c in address) or len(address) > 300):
        raise ValueError("a git feed's address is https://…, ssh://… or host:path, nothing else")
    if low.startswith("https://"):
        if not machines.HTTPS_ADDRESS.match(address):
            raise ValueError("an https git address has no user, no query and no fragment")
        return {"address": address, "transport": "https", "machine": None, "pin": _pin(address,
                                                                                      outward(factory, address))}
    host = _ssh_host(address, low)
    if host is None or not project_origin.is_address(address):
        raise ValueError("a git feed's address is https://…, ssh://… or host:path, nothing else")
    found = machines.resolve(factory, host)
    return {"address": address, "transport": "ssh", "machine": found["name"] if found else None}


def _pin(address: str, ip: str | None) -> str | None:
    """``http.curloptResolve=<host>:<port>:<ip>``: git connects to the address that was checked, not to what the name
    answers a moment later (None for a listed machine's own host, which may be private)."""
    if not ip:
        return None
    parts = urlsplit(address)
    shown = f"[{ip}]" if ":" in ip else ip
    return f"http.curloptResolve={parts.hostname}:{parts.port or 443}:{shown}"


def _ssh_host(address: str, low: str) -> str | None:
    """The host of an ssh:// or host:path address, or None when it is neither (or a part looks like an option)."""
    from kernel import project_origin

    if low.startswith("ssh://"):
        return str(urlsplit(address).hostname or "") if SSH_URL.match(address) else None
    m = project_origin.SCP.match(address)
    if m is None or m.group("host").startswith("-") or m.group("path").startswith("-"):
        return None
    return str(m.group("host"))


def _mirror(factory: Any, holder: str, fid: str) -> Path:
    from kernel.learn import factory_project

    return factory_project(factory).path("insight_mirrors", f"{holder}-{fid}.git")


def _configure(bare: Path, url: str, transport: str) -> None:
    from kernel import machine_ssh
    from kernel.adopt import NO_PUSH
    from kernel.lanes import _git

    if not (bare / "HEAD").exists():
        bare.mkdir(parents=True, exist_ok=True)
        _git(bare, "init", "--bare", "-q")
    if transport == "ssh":
        machine_ssh.configure_remote(bare, "origin", url)
        return
    have = _git(bare, "config", "--get", "remote.origin.url", check=False)
    if have != url:
        _git(bare, "remote", "set-url" if have else "add", "origin", url)
    for key, value in (("pushurl", NO_PUSH), ("tagOpt", "--no-tags")):
        _git(bare, "config", f"remote.origin.{key}", value)


def _env(transport: str) -> dict[str, str]:
    from kernel import adopt, machine_ssh

    return machine_ssh.git_env() if transport == "ssh" else adopt._git_env()


def _verdict(transport: str, code: int, err: str) -> str:
    from kernel import machine_ssh

    if transport == "ssh":
        return machine_ssh.classify(code, err, fetch=True)
    low = err.lower()
    for verdict, needles in (("dns", ("could not resolve host",)), ("tls", ("ssl", "certificate")),
                             ("timeout", ("timed out",)), ("refused", ("connection refused",)),
                             ("http_error", ("returned error", "http ", "not found", "authentication failed"))):
        if any(n in low for n in needles):
            return verdict
    return "unknown"


def _fetch(bare: Path, ref: str, transport: str, pin: str | None = None) -> None:
    from kernel import adopt, machine_ssh, reach

    argv = ["git", *adopt.NO_CREDENTIALS, *adopt.NET_LIMITS, *PROTOCOLS, *(["-c", pin] if pin else []), "fetch",
            "--depth", "1", "--no-tags", "origin", "--", ref]
    try:
        code, _, err = (RUNNER.get("git") or adopt._run)(argv, cwd=bare, env=_env(transport), timeout=TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise FeedUnread("timeout", f"the fetch did not finish in {TIMEOUT} s", reach.fix("timeout")) from exc
    except (OSError, machine_ssh.RemoteRefused) as exc:
        raise FeedUnread("no_tool", "git or ssh could not start on this machine", reach.fix("no_tool")) from exc
    if code != 0:
        verdict = _verdict(transport, code, err)
        why = machine_ssh.redact(err, {"name": "repository", "address": ""}) or machine_ssh.words(verdict)
        raise FeedUnread(verdict, why, machine_ssh.fix(verdict))


def _remove(bare: Path) -> None:
    """Remove a mirror; git keeps its packs read-only, which Windows will not delete as they are."""
    for p in bare.rglob("*"):
        with contextlib.suppress(OSError):
            os.chmod(p, stat.S_IRWXU if p.is_dir() else (stat.S_IREAD | stat.S_IWRITE))
    shutil.rmtree(bare, ignore_errors=True)


def _packed(bare: Path) -> int:
    from kernel.lanes import _git

    out = _git(bare, "count-objects", "-v", check=False)
    kib = sum(int(v) for k, _, v in (ln.partition(": ") for ln in out.splitlines())
              if k in ("size", "size-pack") and v.strip().isdigit())
    return kib * 1024


def _tree(bare: Path, subdir: str) -> list[tuple[str, int]]:
    """``(path, size)`` of each blob of the fetched commit under ``subdir``."""
    from kernel.lanes import _git

    args = ["ls-tree", "-r", "-l", "--full-name", "FETCH_HEAD"] + (["--", subdir] if subdir else [])
    rows = []
    for line in _git(bare, *args, check=False).splitlines():
        meta, _, path = line.partition("\t")
        parts = meta.split()
        if len(parts) == 4 and parts[1] == "blob" and parts[3].isdigit():
            rows.append((path, int(parts[3])))
    return rows


def _read_tree(bare: Path, subdir: str) -> dict[str, Any]:
    from kernel.git_batch import show_many

    skipped: list[dict[str, Any]] = []
    keep: list[str] = []
    total = 0
    for path, size in _tree(bare, subdir):
        name = path.rsplit("/", 1)[-1]
        if not NAME.match(name):
            continue
        if size > record.FILE_MAX:
            skipped.append({"path": path, "why": f"larger than {record.FILE_MAX // 1024} KB"})
        elif len(keep) >= record.FILES_MAX or total + size > record.READ_MAX:
            skipped.append({"path": path, "why": "past what one read takes"})
        else:
            keep.append(path)
            total += size
    texts = show_many(bare, "FETCH_HEAD", keep, max_bytes=record.FILE_MAX)
    return {"files": [(p, texts[p]) for p in keep if p in texts], "skipped": skipped}


def read(factory: Any, feed: dict[str, Any], *, holder: str, force: bool = False) -> dict[str, Any]:
    """Fetch the feed's ref into its mirror and read its files under the feed's folder."""
    where = feed.get("where") or {}
    try:
        got = checked(factory, str(where.get("address") or ""))
    except ValueError as exc:
        raise FeedUnread("not_allowed", str(exc)[:300], ["Give the repository's https or ssh address"]) from exc
    ref, subdir = str(where.get("ref") or "HEAD"), str(where.get("path") or "").strip("/")
    if not REF.match(ref) or ref.startswith("-") or not SUBDIR.match(subdir) or subdir.startswith("-"):
        raise FeedUnread("not_allowed", "a ref is letters, digits and . _ / -, not starting with '-'",
                         ["Name a branch, or leave it out for the default"])
    bare = _mirror(factory, holder, feed["id"])
    try:
        _configure(bare, got["address"], got["transport"])
        _fetch(bare, ref, got["transport"], got.get("pin"))
        if _packed(bare) > record.MIRROR_MAX:
            _remove(bare)
            raise FeedUnread("too_big", f"the repository is larger than {record.MIRROR_MAX // (1024 * 1024)} MB "
                             "packed", ["Keep the insights in a smaller repository of their own"])
        return _read_tree(bare, subdir)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:   # no ssh, no git, a lost mirror
        raise _no_tool(exc) from exc


def _no_tool(exc: Exception) -> FeedUnread:
    """A mirror git or ssh could not work on here: not read now (``no_tool``), never a failed run."""
    from kernel import reach

    said = "git or ssh could not run on this machine"
    if isinstance(exc, ValueError) and "ssh" in str(exc):
        said = "this machine has no ssh client Rihmasto can use for git"
    return FeedUnread("no_tool", said, reach.fix("no_tool"))


__all__ = ["PROTOCOLS", "REF", "RUNNER", "checked", "read"]
