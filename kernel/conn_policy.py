"""What a typed connection may be, before anything is tested (FR-RCH2): argument safety, the network and saver
policy, offline, and the rate limit. kernel/conn_test.py runs a test only after these say yes.

- ``checked``: the kind of a typed value and the value to test, or ``ConnRefused``. Empty, too long, a control
  character, whitespace (a folder may hold a plain space: it is never passed to a process), a leading ``-`` (in the
  value and in any host part), a ``<transport>::``, ``file://`` and ``ext``/``fd`` for git, a user or a password in an
  address, a query or a fragment where a token would travel: each is refused before any process starts, and a
  refusal never contains the value. A network share or a device path given as a folder (two slashes or backslashes
  first, or a backslash and ``??``) is refused before anything resolves it: opening one would contact that host and
  offer this computer's Windows sign-in;
- ``judge``: every address a host resolves to is judged, an IPv6 address that carries an IPv4 one (mapped, 6to4,
  NAT64, Teredo) as that IPv4 address. Cloud metadata (the known addresses and the whole IPv4 link-local range
  169.254/16, where cloud credential endpoints live), unspecified, multicast and reserved addresses are never
  tested; loopback, private, shared (CGNAT) and IPv6 link-local ones only at a place that saves them and by a persona
  that may save there. An ssh host is judged after ``ssh -G`` (the effective HostName from the person's own ssh
  config; it opens no connection), never by looking up an alias only that config knows;
- ``lends``: a test that would use this computer's ssh keys or GitHub sign-in runs only for a saver of the place;
- ``offline``: a UDP ``connect`` (it only selects a route and sends nothing) tells "this computer has no network"
  from a real verdict;
- ``rate``: at most 12 typed tests per person per minute and 60 per process; a saved row by id once per 30 s.
"""

from __future__ import annotations

import collections
import errno
import ipaddress
import re
import socket
import threading
import urllib.parse
from collections.abc import Callable
from typing import Any

from kernel import machines, project_origin

MAX_VALUE = 2000
PER_PERSON, PER_PROCESS, WINDOW_S, ROUND_S = 12, 60, 60.0, 30.0
METADATA_NAMES = ("metadata.google.internal", "metadata.azure.internal", "metadata", "instance-data")
METADATA_IPS = tuple(ipaddress.ip_address(a) for a in (
    "169.254.169.254", "169.254.170.2", "169.254.170.23", "fd00:ec2::254", "fd00:ec2::23", "100.100.100.200"))
LINK_LOCAL_V4 = ipaddress.ip_network("169.254.0.0/16")    # cloud credential endpoints live here: never tested
NAT64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
SHARED = ipaddress.ip_network("100.64.0.0/10")
TEST_NET = "192.0.2.1"                 # TEST-NET-1: a route to it means this computer has a default route
HOST = re.compile(r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,62})?\.)*[A-Za-z0-9](?:[A-Za-z0-9-]{0,62})?\.?\Z")
HOST_PORT = re.compile(r"(?P<host>[A-Za-z0-9][A-Za-z0-9.-]{0,252}|\[[0-9A-Fa-f:.]{2,45}\]):(?P<port>\d{1,5})\Z")
_CONTROL = re.compile(r"[\x00-\x1f\x7f\x85\u2028\u2029]")      # every kind: tabs, line breaks, NUL
_SPACE = re.compile(r"\s")                                     # every kind but a folder
_FOLDER_SPACE = re.compile(r"[^\S ]")                          # a folder: any whitespace but a plain space
_SHARE = re.compile(r"[\\/](?:[\\/]|\?\?)")                   # \\host, //host, \\?\UNC, \\.\pipe, \??\: never
SPACES = "an address holds no spaces, tabs or line breaks"
GIT_SCHEMES = ("https", "http", "ssh", "git")
CREDENTIAL = "the address carries a credential: Rihmasto never takes one; remove it and test again"


class ConnRefused(ValueError):
    """Bad input or a policy refusal, in plain words; the message never echoes the typed value."""


# -- what kind of value it is, and whether it is safe to pass on -------------------------------------------------

def _url(value: str) -> urllib.parse.SplitResult:
    try:
        parts = urllib.parse.urlsplit(value)
        _ = parts.port
    except ValueError:
        raise ConnRefused("the address is not a valid address: check its host and port") from None
    return parts


def host_ok(host: str) -> bool:
    """A host name or IP literal Rihmasto passes on: letters, digits, dots and hyphens, never a leading '-'."""
    h = str(host or "").strip("[]")
    if not h or h.startswith("-"):
        return False
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        return bool(HOST.match(h))


def detect(value: str, place: str | None = None, factory: Any = None) -> str:
    """The kind of a typed value (see conn_test.KINDS): host:port is tried before the scp form, which takes it too."""
    v = str(value or "").strip()
    low = v.lower()
    if low in ("upstream", "origin"):
        return "origin"
    if low == "github":
        return "github"
    if factory is not None and machines.get(factory, low) is not None:
        return "machine"
    if project_origin.DRIVE.match(v) or v.startswith(("/", "~", "\\")):
        return "folder"
    if "://" in v:
        scheme = v.split("://", 1)[0].lower()
        takes_git = place in ("adopt.source", "watch.upstream", "sources.upstream")
        if scheme in ("http", "https") and not (low.endswith(".git") or takes_git):
            return "https"
        return "git"
    if HOST_PORT.match(v):
        return "tcp"
    if project_origin.SCP.match(v):
        return "git"
    if machines.SSH_ADDRESS.match(v):
        return "ssh"
    raise ConnRefused("this is not an address Rihmasto can test: give a folder, an https:// address, a repository "
                      "address, user@host, host:port or github")


def _common(value: Any) -> str:
    v = str(value or "").strip() if isinstance(value, str) else ""
    if not v:
        raise ConnRefused("type an address first")
    if len(v) > MAX_VALUE:
        raise ConnRefused(f"an address is at most {MAX_VALUE} characters")
    if _CONTROL.search(v):
        raise ConnRefused(SPACES)
    if v.startswith("-"):
        raise ConnRefused("an address never starts with '-' (it would read as an option)")
    if "::" in v.split("://", 1)[0]:
        raise ConnRefused("a git transport helper (<transport>::<address>) is never tested")
    return v


def _scheme(parts: urllib.parse.SplitResult, kind: str) -> str:
    scheme = parts.scheme.lower()
    if kind == "git" and scheme == "file":
        raise ConnRefused("a file:// address is a folder: give the folder itself")
    allowed = GIT_SCHEMES if kind == "git" else ("https", "http")
    if scheme not in allowed:
        raise ConnRefused(f"only {', '.join(allowed)} addresses are tested here")
    return scheme


def _check_url(v: str, kind: str) -> str:
    parts = _url(v)
    scheme = _scheme(parts, kind)
    if parts.password or (parts.username and scheme != "ssh") or ("@" in parts.netloc and scheme != "ssh"):
        raise ConnRefused(CREDENTIAL)
    if parts.query or parts.fragment:
        raise ConnRefused("the address carries a query or a fragment, where tokens travel: test it without them")
    if not host_ok(parts.hostname or ""):
        raise ConnRefused("the address has no host Rihmasto can test")
    if scheme == "ssh" and (parts.username or "").startswith("-"):
        raise ConnRefused("an ssh address's user never starts with '-'")
    return v


def _check_scp(v: str) -> str:
    m = project_origin.SCP.match(v)
    if not m:
        raise ConnRefused("a repository address is https://…, ssh://… or user@host:path")
    user = v.split("@", 1)[0] if "@" in v.split(":", 1)[0] else ""
    if user.startswith("-") or not host_ok(m.group("host")) or m.group("path").startswith("-"):
        raise ConnRefused("a repository address's user, host and path never start with '-'")
    return v


def _check_tcp(v: str) -> str:
    for one in [x.strip() for x in v.split(",") if x.strip()][:5]:
        host = host_port(one)
        if host is None or not host_ok(host[0]):
            raise ConnRefused("a host and port is host:port, or an address with a host")
    return v


def host_port(one: str) -> tuple[str, int] | None:
    """The host and port of ``host:port``, ``[v6]:port``, a bare host (port 443) or ``scheme://host[:port]``."""
    from kernel.checks import infra_targets

    text = one.strip()
    if "://" in text:
        found = infra_targets.host_port(text)
        return (found[0], found[1]) if found and 0 < found[1] < 65536 else None
    m = HOST_PORT.match(text)
    if m:
        port = int(m.group("port"))
        return (m.group("host").strip("[]"), port) if 0 < port < 65536 else None
    return (text, 443) if host_ok(text) else None


def _check_folder(v: str) -> str:
    """A folder on this computer, never a network share or a device path: resolving one would open it."""
    if _FOLDER_SPACE.search(v):
        raise ConnRefused(SPACES)
    if _SHARE.match(v):
        raise ConnRefused("a network share or a device path is not tested here: give a folder on this computer")
    return v


def _check_ssh(v: str) -> str:
    if not machines.SSH_ADDRESS.match(v) or not host_ok(v.rsplit("@", 1)[-1]):
        raise ConnRefused("an ssh address is user@host or an alias from your ssh config")
    return v


_BY_KIND: dict[str, Callable[[str], str]] = {
    "ssh": _check_ssh,
    "https": lambda v: _check_url(v, "https"),
    "git": lambda v: _check_url(v, "git") if "://" in v else _check_scp(v),
    "tcp": _check_tcp,
    "folder": _check_folder,
}


def checked(kind: str, value: Any, place: str | None = None, factory: Any = None) -> tuple[str, str]:
    """(kind, the value to test) or ConnRefused; ``auto`` detects the kind first."""
    if kind in ("origin", "github"):
        return kind, str(value or kind).strip() or kind
    v = _common(value)
    if kind == "auto":
        kind = detect(v, place, factory)
    if kind in ("origin", "github"):
        return kind, v
    if kind == "machine":
        if factory is None or machines.get(factory, v) is None:
            raise ConnRefused("there is no machine of that name: type its address to test it, or add it")
        return kind, v.lower()
    check = _BY_KIND.get(kind)
    if check is None:
        raise ConnRefused("the kind is one of auto, ssh, https, git, folder, tcp, github, machine, origin")
    if kind != "folder" and _SPACE.search(v):
        raise ConnRefused(SPACES)
    return kind, check(v)


# -- the network and who may test what ---------------------------------------------------------------------------

def _metadata_name(host: str) -> bool:
    h = host.lower().rstrip(".")
    return h in METADATA_NAMES or h.startswith("metadata.")


def embedded(ip: Any) -> Any:
    """The IPv4 address an IPv6 one carries (IPv4-mapped, 6to4, NAT64 with it in the last 32 bits, a Teredo
    client), else the address itself: a dual-stack socket or a translator reaches that IPv4 address."""
    if ip.version != 6:
        return ip
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip.sixtofour is not None:
        return ip.sixtofour
    if any(ip in net for net in NAT64):
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip.teredo[1] if ip.teredo else ip


def address_class(ip: Any) -> str:
    """``metadata`` (never: a known metadata address or IPv4 link-local), ``never`` (unspecified, multicast,
    reserved), ``private`` (loopback, private, shared, IPv6 link-local: only for savers) or ``public``. An IPv6
    address that carries an IPv4 one is judged as that IPv4 address."""
    ip = embedded(ip)
    if ip in METADATA_IPS or (ip.version == 4 and ip in LINK_LOCAL_V4):
        return "metadata"
    if ip.is_unspecified or ip.is_multicast or ip.is_reserved:
        return "never"
    if ip.is_loopback or ip.is_link_local or ip.is_private or (ip.version == 4 and ip in SHARED):
        return "private"
    return "public"


def resolve(host: str, resolver: Callable[..., Any]) -> list[str]:
    """Every address ``host`` resolves to (an IP literal is itself); socket.gaierror when it does not resolve."""
    h = host.strip("[]")
    try:
        return [str(ipaddress.ip_address(h))]
    except ValueError:
        pass
    found = resolver(h, None)
    return sorted({str(row[4][0]).split("%", 1)[0] for row in found})


def judge(host: str, *, may_private: bool, resolver: Callable[..., Any]) -> tuple[str | None, str | None]:
    """(a refusing verdict or None, the first judged address). ``dns`` when it does not resolve."""
    if _metadata_name(host):
        return "metadata", None
    try:
        found = resolve(host, resolver)
    except (socket.gaierror, UnicodeError, OSError):
        return "dns", None
    if not found:
        return "dns", None
    for addr in found:
        word = address_class(ipaddress.ip_address(addr))
        if word in ("metadata", "never"):
            return "metadata" if word == "metadata" else "not_allowed", None
        if word == "private" and not may_private:
            return "not_allowed", None
    return None, found[0]


def ssh_config(host: str, runner: Callable[[list[str], bytes | None, float], tuple[int, bytes, bytes]] | None = None
               ) -> dict[str, str]:
    """``ssh -G -- <host>``: the effective config (hostname, user, proxyjump...), with no network; {} when it fails."""
    from kernel import machine_ssh
    from kernel.remote_io import capped_runner

    program = machine_ssh.ssh_program()
    if not program and runner is None:
        return {}
    try:
        code, out, _ = (runner or capped_runner(256 * 1024))([*(program or ["ssh"]), "-G", "--", host], None, 5.0)
    except (OSError, ValueError):
        return {}
    except Exception:   # noqa: BLE001 - a timeout or a broken config reads as nothing known, never a crash
        return {}
    if code != 0:
        return {}
    rows = (line.split(None, 1) for line in out.decode("utf-8", "replace").splitlines())
    return {r[0].lower(): r[1].strip() for r in rows if len(r) == 2}


def has_route(ip: str) -> bool:
    """Whether this computer has a route to ``ip`` (a UDP connect selects a route and sends no packet)."""
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as s:
            s.connect((ip, 9))
    except OSError as exc:
        return exc.errno not in (errno.ENETUNREACH, errno.EHOSTUNREACH, getattr(errno, "WSAENETUNREACH", -1))
    return True


def offline(ip: str | None, route: Callable[[str], bool]) -> bool:
    """No route to ``ip`` and none to TEST-NET-1 either: this computer has no network, so nothing is measured."""
    if ip is not None and route(ip):
        return False
    return not route(TEST_NET)


# -- the rate limit ----------------------------------------------------------------------------------------------

_LOCK = threading.Lock()
_TRIES: dict[str, collections.deque[float]] = collections.defaultdict(collections.deque)
_ROUNDS: dict[str, float] = {}


def _wait(times: collections.deque[float], now: float, limit: int) -> int:
    while times and now - times[0] >= WINDOW_S:
        times.popleft()
    return int(WINDOW_S - (now - times[0])) + 1 if len(times) >= limit else 0


def rate(key: str, clock: Callable[[], float]) -> None:
    """One typed test by ``key`` (a person, else an identity or an address), or ConnRefused with the wait."""
    now = clock()
    with _LOCK:
        wait = max(_wait(_TRIES["person:" + key], now, PER_PERSON), _wait(_TRIES["*"], now, PER_PROCESS))
        if wait:
            raise ConnRefused(f"{PER_PERSON} tests in a minute: wait {wait} s and test again")
        _TRIES["person:" + key].append(now)
        _TRIES["*"].append(now)


def saved_row(key: str, pid: str, row: str, clock: Callable[[], float]) -> None:
    """A saved row tested by id: not counted toward the 12, but each row at most once per ROUND_S per person."""
    now = clock()
    with _LOCK:
        mark = f"{key}|{pid}|{row}"
        last = _ROUNDS.get(mark)
        if last is not None and now - last < ROUND_S:
            raise ConnRefused(f"tested {int(now - last)} s ago: test it again in {int(ROUND_S - (now - last)) + 1} s")
        _ROUNDS[mark] = now


def forget() -> None:
    """Forget every counter (a test)."""
    with _LOCK:
        _TRIES.clear()
        _ROUNDS.clear()


__all__ = ["CREDENTIAL", "SPACES", "ConnRefused", "address_class", "checked", "detect", "embedded", "forget",
           "has_route", "host_ok", "host_port", "judge", "offline", "rate", "resolve", "saved_row", "ssh_config"]
