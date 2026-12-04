"""Reading a feed's files, read-only and bounded (FR-INS3, FR-INS4): a folder here, a folder on a listed machine
over sftp, an https address. A git repository is kernel/insight_import/transport_git.py.

Every reader returns ``{"files": [(relative name, text)], "skipped": [{path, why}]}`` or raises ``FeedUnread`` with a
verdict (a key of ``reach.VERDICTS``, machine_ssh's, or ``not_allowed``, ``too_big``, ``bad_answer``), a reason with no
address in it, the fix and, for a machine, the drafted ask to its agent. Rules each keeps:

- read only, nothing runs on the other side but the transport's own read, never a shell, a timeout on each call;
- a folder here only where the cockpit may read for that persona (kernel/source_guard.py), never through a link that
  leaves the folder;
- a machine of the list only, reached with the person's own ssh (kernel/machine_ssh.py builds every sftp command
  line: batch mode, no forwarding, no local command, ``--`` before the address); the remote path is checked
  (``machine_ssh.sftp_path``) and the files are fetched into a temporary folder under Rihmasto's own names
  (``f0001.md``), never a remote name and never a local path in the batch; the folder is removed afterwards;
- an https address with one GET, no redirect followed, its bearer token read from the named environment variable at
  request time and never kept; that variable is one of the feeds' own (``TOKEN_ENV``: ``RIHMA_FEED_...``), so no
  other secret of the cockpit's environment can be named, and it is sent only to the host it was saved for
  (``token_host``); a host not on the machines list that resolves to a private, loopback, link-local or
  reserved address is refused at every read (a name can point anywhere), and the connection goes to the address
  that was checked, never to a second lookup;
- at most ``record.FILES_MAX`` files, ``record.FILE_MAX`` each, ``record.READ_MAX`` in all, newest first.

Tests replace ``RUNNER["sftp"]`` (a function of the temporary folder giving machine_ssh's runner), ``OPENER["https"]``
and ``RESOLVE``.
"""

from __future__ import annotations

import http.client
import ipaddress
import os
import re
import shutil
import socket
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kernel.insight_import import record

WORDS = {"not_allowed": "Rihmasto may not read it from here", "too_big": "it holds more than Rihmasto reads at once",
         "bad_answer": "it answered with something that is not insights Rihmasto reads"}
NAME = re.compile(r"[A-Za-z0-9 ._()-]{1,120}\.(md|markdown|jsonl|ndjson|json)\Z")
EXTENSIONS = (".md", ".markdown", ".jsonl", ".ndjson", ".json")
HTTPS_S = 15
HTTPS_MAX = 2 * 1024 * 1024
LIST_S = 60
FETCH_S = 120
DEPTH = 2
_LS = re.compile(r"^(?P<mode>[-dlbcps][-rwxsStTl@+.]{9,11})\s+\d+\s+\S+\s+\S+\s+(?P<size>\d+)\s+"
                 r"(?P<when>[A-Z][a-z]{2}\s+\d{1,2}\s+(?:\d{1,2}:\d{2}|\d{4}))\s+(?P<name>.+)$")
_MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov",
                                         "Dec"), 1)}

TOKEN_ENV = re.compile(r"RIHMA_FEED_[A-Z0-9_]{1,52}\Z")   # the only variables a feed sends: a namespace of their own
TOKEN_FIX = "IT puts the feed's token in a variable named RIHMA_FEED_<NAME> and adds the feed again with that name"
RUNNER: dict[str, Callable[[Path], Any] | None] = {"sftp": None}
OPENER: dict[str, Callable[..., tuple[int, str, bytes]] | None] = {"https": None}
RESOLVE: dict[str, Callable[[str], list[str]] | None] = {"dns": None}


class FeedUnread(Exception):
    """A feed that could not be read now: its verdict, why (no address), the fix, and for a machine the ask."""

    def __init__(self, verdict: str, why: str, fix: list[str] | None = None, *, draft: dict | None = None,
                 machine: str | None = None) -> None:
        super().__init__(why)
        self.verdict, self.why, self.fix, self.draft, self.machine = verdict, why, list(fix or []), draft, machine


def words(verdict: str) -> str:
    from kernel import machine_ssh

    return WORDS.get(verdict) or machine_ssh.words(verdict)


# -- a folder on this machine -----------------------------------------------------------------------------------

def _walk(top: Path) -> list[Path]:
    """The files under ``top`` at most ``DEPTH`` levels deep, never through a link out of it."""
    out: list[Path] = []
    for depth_root, dirs, names in os.walk(top, followlinks=False):
        level = len(Path(depth_root).relative_to(top).parts)
        if level >= DEPTH:
            dirs[:] = []
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        out += [Path(depth_root) / n for n in names if not n.startswith(".")]
    return out


def _inside(path: Path, top: Path) -> bool:
    try:
        path.resolve().relative_to(top)
    except (ValueError, OSError):
        return False
    return True


def _chosen(rows: list[tuple[str, int, float]]) -> tuple[list[str], list[dict[str, Any]]]:
    """(the names to read, newest first within the limits; the skipped with why) of ``(name, size, when)`` rows."""
    keep: list[str] = []
    skipped: list[dict[str, Any]] = []
    total = 0
    for name, size, _ in sorted(rows, key=lambda r: -r[2]):
        if size > record.FILE_MAX:
            skipped.append({"path": name, "why": f"larger than {record.FILE_MAX // 1024} KB"})
        elif len(keep) >= record.FILES_MAX or total + size > record.READ_MAX:
            skipped.append({"path": name, "why": "past what one read takes (newest first)"})
        else:
            keep.append(name)
            total += size
    return keep, skipped


def local_folder(factory: Any, feed: dict[str, Any], persona: str) -> dict[str, Any]:
    from kernel import source_guard

    where = str((feed.get("where") or {}).get("path") or "")
    try:
        top = source_guard.check_folder(where, persona, factory.home)
    except PermissionError as exc:
        offer = source_guard.offer(where, enforced=False, home=factory.home) if where else None
        fix = [f"Allow {offer['root']} in Settings, Folders the cockpit may read"] if offer else []
        raise FeedUnread("not_allowed", str(exc)[:300], fix or ["Point the feed at a folder under your home"]) from exc
    except (ValueError, OSError) as exc:
        raise FeedUnread("not_found", "the folder is not there on this machine",
                         ["Check the folder's path, or stop this feed"]) from exc
    rows, skipped = [], []
    for path in _walk(top):
        rel = path.relative_to(top).as_posix()
        if path.is_symlink() or not _inside(path, top):
            skipped.append({"path": rel, "why": "a link that leads out of the folder"})
            continue
        if not path.name.lower().endswith(EXTENSIONS):
            skipped.append({"path": rel, "why": "not Markdown, JSON Lines or JSON"})
            continue
        try:
            st = path.stat()
        except OSError:
            skipped.append({"path": rel, "why": "it could not be read now"})
            continue
        rows.append((rel, st.st_size, st.st_mtime))
    keep, more = _chosen(rows)
    return {"files": _texts(top, keep, skipped), "skipped": skipped + more}


def _texts(top: Path, keep: list[str], skipped: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """The kept files' texts; one that vanished or cannot be read meanwhile is skipped with why, never a crash."""
    out = []
    for rel in keep:
        try:
            out.append((rel, (top / rel).read_text(encoding="utf-8", errors="replace")))
        except OSError:
            skipped.append({"path": rel, "why": "it could not be read now"})
    return out


# -- a folder on a listed machine, over sftp ----------------------------------------------------------------------

def _listing(text: str) -> list[tuple[str, int, float, str]]:
    """``(name, size, when, mode)`` of each line of sftp's ``ls -ln``; its echoed commands and the rest ignored."""
    rows = []
    for line in text.splitlines():
        m = _LS.match(line.strip())
        if not m:
            continue
        mon, day, last = m.group("when").split()
        clock = [int(x) for x in last.split(":")] if ":" in last else [0, 0]
        base = 99_990_000 if ":" in last else int(last) * 10_000     # a time means this year: newer than any year
        when = base + _MONTHS.get(mon, 0) * 100 + int(day) + (clock[0] * 60 + clock[1]) / 10_000
        name = m.group("name").rsplit("/", 1)[-1]
        rows.append((name, int(m.group("size")), float(when), m.group("mode")))
    return rows


def _machine_unread(m: dict[str, Any], got: dict[str, Any]) -> FeedUnread:
    from kernel import machine_ssh, reach

    verdict, system = got["verdict"], m.get("os") or "unknown"
    fix = machine_ssh.fix(verdict, system, m["name"])
    draft = None
    if verdict in reach.VERDICTS:
        draft = reach.draft_ask(m, {"fix": fix, "verdict": verdict, "tested_from": reach.this_machine()})
    return FeedUnread(verdict, got.get("why") or words(verdict), fix, draft=draft, machine=m["name"])


def _sftp(m: dict[str, Any], lines: list[Any], factory: Any, tmp: Path, force: bool, timeout: float
          ) -> dict[str, Any]:
    from kernel import machine_ssh

    seam = RUNNER.get("sftp")
    return machine_ssh.run_sftp(m, lines, factory=factory, force=force, runner=seam(tmp) if seam else None,
                                timeout=timeout, cwd=tmp)


def _where_on(factory: Any, feed: dict[str, Any]) -> tuple[dict[str, Any], str]:
    from kernel import machine_ssh

    where = feed.get("where") or {}
    try:
        return (machine_ssh.machine_for_read(factory, str(where.get("machine") or "")),
                machine_ssh.sftp_path(str(where.get("path") or "")))
    except machine_ssh.RemoteRefused as exc:
        raise FeedUnread("not_allowed", str(exc)[:300], ["Name a machine of the list and a plain folder path"]) from exc


def machine_folder(factory: Any, feed: dict[str, Any], *, force: bool = False) -> dict[str, Any]:
    """List the folder with one sftp batch, then fetch the chosen files with a second one."""
    m, path = _where_on(factory, feed)
    tmp = Path(tempfile.mkdtemp(prefix="insights-", dir=_scratch(factory)))
    try:
        got = _sftp(m, [("ls", path)], factory, tmp, force, LIST_S)
        if not got["ok"]:
            raise _machine_unread(m, got)
        rows = _listing(got["out"].decode("utf-8", "replace"))
        good = [(n, s, w) for n, s, w, mode in rows if mode.startswith("-") and NAME.match(n)]
        skipped = [{"path": n[:120], "why": "not a file name Rihmasto reads"} for n, _, _, mode in rows
                   if mode.startswith("-") and not NAME.match(n)]
        keep, more = _chosen(good)
        if not keep:
            return {"files": [], "skipped": skipped + more}
        local = {f"f{i:04d}{Path(n).suffix.lower()}": n for i, n in enumerate(keep, 1)}
        got = _sftp(m, [("get", f"{path.rstrip('/')}/{n}", ln) for ln, n in local.items()], factory, tmp, force,
                    FETCH_S)
        if not got["ok"]:
            raise _machine_unread(m, got)
        return {"files": _fetched(tmp, local, skipped), "skipped": skipped + more}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _fetched(tmp: Path, local: dict[str, str], skipped: list[dict[str, Any]]) -> list[tuple[str, str]]:
    out = []
    for ln, name in local.items():
        path = tmp / ln
        if not path.is_file():
            skipped.append({"path": name, "why": "it was not fetched"})
        elif path.stat().st_size > record.FILE_MAX:
            skipped.append({"path": name, "why": f"larger than {record.FILE_MAX // 1024} KB when fetched"})
        else:
            out.append((name, path.read_text(encoding="utf-8", errors="replace")))
    return out


def _scratch(factory: Any) -> str:
    where = Path(factory.home) / "tmp"
    where.mkdir(parents=True, exist_ok=True)
    return str(where)


# -- an https address -------------------------------------------------------------------------------------------

def listed_host(factory: Any, host: str) -> bool:
    """Whether ``host`` is one of the machines list's own addresses (a private address may be read there)."""
    from kernel import machines

    host = host.lower().strip("[]")
    for m in machines.listed(factory):
        address = str(m.get("address") or "")
        named = urlsplit(address).hostname if "://" in address else address.rpartition("@")[2]
        if host and host == str(named or "").lower():
            return True
    return False


def _resolve(host: str) -> list[str]:
    seam = RESOLVE.get("dns")
    if seam:
        return seam(host)
    return [str(a[4][0]) for a in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)]


def _inward(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return True
    return ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_unspecified


def outward(factory: Any, url: str) -> str | None:
    """The checked address to connect to (None for a host of the machines list); FeedUnread ``not_allowed`` when
    ``url``'s host is, or resolves to, a private, loopback, link-local or reserved address. The caller connects to
    the address returned, so a name that answers differently a moment later (DNS rebinding) is never followed."""
    from kernel import reach

    host = (urlsplit(url).hostname or "").lower()
    if listed_host(factory, host):
        return None
    try:
        reach._check_ad_hoc_https(url)
        answers = _resolve(host)
    except (ValueError, OSError) as exc:
        if isinstance(exc, OSError):
            raise FeedUnread("dns", reach.VERDICTS["dns"], reach.fix("dns")) from exc
        raise FeedUnread("not_allowed", str(exc)[:300], ["Add the machine to the list in Settings if it is yours"]) \
            from exc
    if not answers or any(_inward(a) for a in answers):
        raise FeedUnread("not_allowed", "its name leads to a private or local address, which Rihmasto does not read "
                         "from a feed", ["Add the machine to the list in Settings if it is yours"])
    return answers[0]


class _Pinned(urllib.request.HTTPSHandler):
    """https to the address that was checked: TLS and the Host header still name the host (its certificate is
    verified for that name); only the connection's address is fixed. Through a proxy, the proxy is connected to."""

    def __init__(self, host: str, address: str) -> None:
        super().__init__()
        self.host, self.address = host, address

    def https_open(self, req: Any) -> Any:
        host, address = self.host, self.address

        def connection(*args: Any, **kwargs: Any) -> http.client.HTTPSConnection:
            conn = http.client.HTTPSConnection(*args, **kwargs)

            def connect_to(where: tuple[str, int], *rest: Any, **kw: Any) -> socket.socket:
                there = address if str(where[0]).lower().strip("[]") == host else where[0]
                return socket.create_connection((there, where[1]), *rest, **kw)

            conn._create_connection = connect_to          # type: ignore[attr-defined]
            return conn

        return self.do_open(connection, req, context=self._context)   # type: ignore[attr-defined]


def _open(url: str, headers: dict[str, str], timeout: float, address: str | None = None
          ) -> tuple[int, str, bytes]:
    from kernel import reach

    req = urllib.request.Request(url, method="GET", headers=headers)
    pinned = [_Pinned((urlsplit(url).hostname or "").lower(), address)] if address else []
    opener = urllib.request.build_opener(reach._NoRedirect(), *pinned)
    with opener.open(req, timeout=timeout) as res:   # noqa: S310 - an address IT added, checked above
        return int(res.status), str(res.headers.get("Content-Type") or ""), res.read(HTTPS_MAX + 1)


def _failed(url: str, exc: Exception) -> FeedUnread:
    """reach's verdict of an https failure (its own classification), with the fix."""
    from kernel import reach

    if not isinstance(exc, OSError):       # urllib's own errors are OSErrors; anything else is said plainly
        return FeedUnread("unknown", f"the address did not answer as expected ({type(exc).__name__})",
                          reach.fix("unknown"))

    def raising(u: str, t: float) -> int:
        raise exc

    verdict, status = reach.test_https(url, opener=raising)
    said = reach.VERDICTS.get(verdict, verdict) + (f" (HTTP {status})" if status else "")
    return FeedUnread(verdict, said, reach.fix(verdict))


def _named_pair(ctype: str, text: str) -> tuple[str, str]:
    kind = ctype.split(";")[0].strip().lower()
    if kind in ("application/x-ndjson", "application/jsonl", "application/x-jsonlines"):
        return "pull.jsonl", text
    if kind == "text/markdown":
        return "pull.md", text
    head = text.lstrip()[:1]
    if head == "[" or (kind == "application/json" and head == "{" and "\n{" not in text.strip()):
        return "pull.json", text
    if head == "{":
        return "pull.jsonl", text
    if text.lstrip().startswith("---") or kind.startswith("text/"):
        return "pull.md", text
    raise FeedUnread("bad_answer", WORDS["bad_answer"], ["Serve JSON, JSON Lines or Markdown at that address"])


def https_pull(factory: Any, feed: dict[str, Any]) -> dict[str, Any]:
    """One GET of the feed's address (no redirect followed), at most 2 MB."""
    where = feed.get("where") or {}
    url = str(where.get("url") or "")
    headers = {"User-Agent": "rihmasto-insights", "Accept": "application/json, application/x-ndjson, text/markdown"}
    env = str(where.get("token_env") or "")
    if env:
        if not TOKEN_ENV.match(env) or where.get("token_host") != (urlsplit(url).hostname or "").lower():
            raise FeedUnread("not_allowed", f"{env} is not sent: a feed sends only a RIHMA_FEED_ variable, and only "
                             "to the host it was added for", [TOKEN_FIX])
        value = os.environ.get(env)
        if not value:
            raise FeedUnread("not_allowed", f"{env} is not set in the server's environment",
                             [f"IT sets {env} in the server's environment, then Read now"])
        headers["Authorization"] = "Bearer " + value
    address = outward(factory, url)
    seam = OPENER.get("https")
    try:
        status, ctype, body = seam(url, headers, HTTPS_S) if seam else _open(url, headers, HTTPS_S, address)
    except Exception as exc:  # noqa: BLE001 - every failure of the request is a verdict, never a crash
        raise _failed(url, exc) from None
    if status >= 300:      # a redirect is an answer too: it is never followed
        from kernel import reach

        raise FeedUnread("http_error", f"{reach.VERDICTS['http_error']} (HTTP {status})", reach.fix("http_error"))
    if len(body) > HTTPS_MAX:
        raise FeedUnread("too_big", f"the answer is larger than {HTTPS_MAX // (1024 * 1024)} MB",
                         ["Serve fewer insights at that address, or split them"])
    return {"files": [_named_pair(ctype, body.decode("utf-8", "replace"))], "skipped": []}


def git_repo(factory: Any, feed: dict[str, Any], *, holder: str, force: bool = False) -> dict[str, Any]:
    from kernel.insight_import import transport_git

    return transport_git.read(factory, feed, holder=holder, force=force)


__all__ = ["FeedUnread", "NAME", "OPENER", "RESOLVE", "RUNNER", "TOKEN_ENV", "TOKEN_FIX", "WORDS", "git_repo",
           "https_pull", "listed_host", "local_folder", "machine_folder", "outward", "words"]
