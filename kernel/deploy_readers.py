"""How a followed deployment is read (FR-DPL1): the reader catalogue, the HTTP probe and the version endpoint.

Every reader returns one shape, a **Reading**::

    {"kind", "state": "read" | "not_read", "why", "commit", "version", "at",
     "deploy": "success" | "failure" | "in_progress" | "unknown", "failures": [{at, what, url}],
     "logs": {errors, window, lines} | None, "link", "reach", "fix": [steps]}

``READERS`` is the one catalogue: ``version_url`` here, the four GitHub readers in kernel/deploy_gh.py (through the
person's own gh sign-in, kernel/gh_run.py) and ``ssh`` in kernel/deploy_ssh.py (fixed read-only templates on a
registered machine, kernel/machine_ssh.py). Adding a reader is one entry.

The rules every reader keeps: no shell, every value validated by a strict rule that cannot start with ``-``, no
credential stored or passed, bounded output, a timeout, and **no exception text in a result**: a reader says what went
wrong from parsed parts (a verdict, a status), never from an error's text that can carry an address.

``up(spec)`` is the HTTP probe of the deployment's address, built like kernel/checks/probe.py: status, latency and
TLS expiry, classified by ``reach.test_https``. Its redirects are followed at most 5 times and only to an address that
passes the same public/private rule as the one saved. Offline is never "down": a name that does not resolve is not
measured here, and the check decides with what else answered (kernel/checks/deployment.py).

The public/private rule holds twice: on the address's text (an IP, a local name, a number written short such as
``127.1``) when it is saved, and on what its name **resolves to** when it is read. A deployment not marked private is
read only when every address of its name is a global one, and the connection goes to an address that was checked, so
a name that leads to a loopback, private, link-local or metadata address is never reached (``_guarded``).
"""

from __future__ import annotations

import functools
import http.client
import ipaddress
import json
import re
import shutil
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from kernel import machines, reach

HTTP_S = 10                # one HTTP read
MAX_BODY = 64 * 1024       # bytes of a version endpoint read
TLS_DAYS = 14              # a certificate that ends sooner fails the probe, as the probe check's rule
MAX_REDIRECTS = 5
PRIVATE_SUFFIX = (".local", ".internal", ".lan", ".home.arpa", ".localhost")
KEY_PATH = re.compile(r"[A-Za-z0-9_]{1,40}(?:\.[A-Za-z0-9_]{1,40}){0,5}\Z")
HEX40 = re.compile(r"\b[0-9a-f]{40}\b")
HEX_SHORT = re.compile(r"\b[0-9a-f]{7,12}\b")
COMMIT = re.compile(r"[0-9a-f]{7,40}\Z")
SEMVER = re.compile(r"\bv?\d+\.\d+(?:\.\d+)?(?:[-+][0-9A-Za-z.-]{1,40})?\b")
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}\Z")
DEFAULT_KEYS = ("commit", "sha", "git_sha", "gitCommit", "revision", "build.commit")
SECRETISH = ("token", "secret", "password", "passwd", "key", "credential", "auth")
NO_CREDENTIALS = "Rihmasto keeps no credentials: the reader uses your own gh sign-in or SSH config"
DEPLOY = ("success", "failure", "in_progress", "unknown")
NUMERIC_LABEL = re.compile(r"(?:0x[0-9a-f]*|[0-9]+)\Z")
PRIVATE_NAME = ("its name leads to a private, loopback or link-local address, read only from its own network: mark the "
                "deployment private to follow it")


class DeploymentRefused(ValueError):
    """A followed deployment, or one of its settings, the rules refuse: the words say what to give instead."""


@dataclass(frozen=True)
class Reader:
    """One way to read which version runs: its settings (name -> (rule, words)), the tool it needs, and ``read``."""

    kind: str
    label: str
    fields: dict[str, tuple[str, str]]
    required: tuple[str, ...]
    needs: str | None
    read: Callable[[Any, dict[str, Any], dict[str, Any]], dict[str, Any]]


READERS: dict[str, Reader] = {}


def reading(kind: str, **found: Any) -> dict[str, Any]:
    """A reading that read: the commit, version, time, deploy state, failures, logs and link it found."""
    out: dict[str, Any] = {"kind": kind, "state": "read", "why": None, "commit": None, "version": None, "at": None,
           "deploy": "unknown", "failures": [], "logs": None, "link": None, "reach": None, "fix": []}
    out.update({k: v for k, v in found.items() if v is not None})
    out["commit"] = _commit(out["commit"])      # only 7 to 40 hex is a commit: no other text reaches git or the ledger
    out["failures"] = list(out["failures"])[:5]
    return out


def not_read(kind: str, why: str, *, verdict: str | None = None, fix: list[str] | None = None,
             **more: Any) -> dict[str, Any]:
    """A reading that could not be taken: never a failure, with the reason and its fix steps."""
    return reading(kind, **more) | {"state": "not_read", "why": str(why)[:300], "reach": verdict,
                                    "fix": list(fix or [])}


# -- addresses ----------------------------------------------------------------------------------------------------

def is_private_host(host: str) -> bool:
    """Loopback, private or link-local addresses, single-label names and local suffixes: reachable only from a
    private network, so followed only with ``private: true``."""
    host = (host or "").strip().lower().rstrip(".").strip("[]")
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        pass
    if not host or "." not in host or host == "localhost" or host.endswith(PRIVATE_SUFFIX):
        return True
    if all(NUMERIC_LABEL.match(label) for label in host.split(".")):
        return True        # an IPv4 address written short, octal or hex (127.1, 0177.0.0.1): never taken as public
    try:
        reach._check_ad_hoc_https("https://" + host + "/")
    except machines.MachineRefused:
        return True
    return False


def checked_url(url: Any, private: bool, what: str = "the address") -> str:
    """An http or https address with a host, no user or password and no query string; a private one only when the
    deployment is marked private. DeploymentRefused otherwise."""
    text = str(url or "").strip()
    if not text:
        raise DeploymentRefused(f"give {what}, such as https://www.example.org/")
    if len(text) > 500 or any(ord(c) < 33 for c in text):
        raise DeploymentRefused(f"{what} is one address of at most 500 characters, without spaces")
    parts = urllib.parse.urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise DeploymentRefused(f"{what} starts with https:// (or http://) and names a host")
    if parts.username or parts.password or "@" in parts.netloc:
        raise DeploymentRefused(f"{what} carries no user or password: give it without them")
    if parts.query or parts.fragment:
        raise DeploymentRefused(f"a query string can carry a key: give {what} without one")
    if is_private_host(parts.hostname) and not private:
        raise DeploymentRefused(f"{what} is a private or local one, read only from its own network: mark the "
                                "deployment private to follow it")
    return text


def host_of(url: str | None) -> str:
    return (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()


# -- the HTTP probe -----------------------------------------------------------------------------------------------

class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Follows at most MAX_REDIRECTS, and only to an http(s) address that keeps the saved address's rule."""

    def __init__(self, private: bool) -> None:
        super().__init__()
        self.private, self.count, self.refused = private, 0, False

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        self.count += 1
        try:
            checked_url(newurl, self.private)
        except DeploymentRefused:
            self.refused = True
            return None
        if self.count > MAX_REDIRECTS:
            self.refused = True
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class AddressRefused(OSError):
    """A name that resolves to a private, loopback or link-local address, read for a deployment not marked private."""


def _guarded(guard: dict[str, Any]) -> Callable[..., socket.socket]:
    """``socket.create_connection`` that resolves the name first and, unless ``guard["private"]``, refuses it when any
    of its addresses is not global; then connects to a checked address (never resolving the name again)."""
    def connect(address: tuple[str, int], timeout: Any = HTTP_S, source_address: Any = None, **_: Any) -> socket.socket:
        found = socket.getaddrinfo(address[0], address[1], type=socket.SOCK_STREAM)
        ips = [str(info[4][0]).split("%", 1)[0] for info in found]
        if not guard.get("private") and (not ips or not all(ipaddress.ip_address(ip).is_global for ip in ips)):
            guard["refused"] = True
            raise AddressRefused(PRIVATE_NAME)
        last: OSError = OSError("no address to connect to")
        for ip in ips:
            try:
                return socket.create_connection((ip, address[1]), timeout, source_address)
            except OSError as exc:
                last = exc
        raise last
    return connect


def _opened(cls: Any, guard: dict[str, Any], host: str, **kw: Any) -> Any:
    """An HTTP(S) connection whose socket comes from ``_guarded`` (an https one still checks the name's certificate)."""
    conn = cls(host, **kw)
    conn._create_connection = _guarded(guard)
    return conn


class _GuardedHTTP(urllib.request.HTTPHandler):
    guard: dict[str, Any]

    def http_open(self, req: Any) -> Any:
        return self.do_open(functools.partial(_opened, http.client.HTTPConnection, self.guard), req)


class _GuardedHTTPS(urllib.request.HTTPSHandler):
    guard: dict[str, Any]

    def https_open(self, req: Any) -> Any:
        return self.do_open(functools.partial(_opened, http.client.HTTPSConnection, self.guard), req,
                            context=self._context)      # type: ignore[attr-defined]


def _fetch(url: str, timeout: float, handler: urllib.request.BaseHandler,
           accept: str = "*/*", guard: dict[str, Any] | None = None) -> tuple[int, float, bytes]:
    """One GET without proxies: (status, milliseconds, at most MAX_BODY bytes). An HTTP error is its status. Every
    connection, redirects too, goes through ``_guarded`` (``guard``: private allowed, and whether it refused)."""
    plain, tls = _GuardedHTTP(), _GuardedHTTPS()
    plain.guard = tls.guard = guard if guard is not None else {"private": False}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), handler, plain, tls)
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "rihmasto-deployments", "Accept": accept})
    started = time.monotonic()
    try:
        with opener.open(req, timeout=timeout) as res:   # noqa: S310 - an address a person followed
            body = res.read(MAX_BODY)
            status = int(res.status)
    except urllib.error.HTTPError as exc:
        status, body = int(exc.code), b""
        exc.close()
    return status, (time.monotonic() - started) * 1000, body


def _tls_days(url: str, private: bool) -> float | None:
    """Days left on the certificate, read through the same guard as the GET (``_guarded``): a name that now answers
    with a private or link-local address is not connected to (None: not measured)."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return None
    from kernel.checks.probe import tls_days_left

    try:
        return tls_days_left(parts.hostname, parts.port or 443, timeout=HTTP_S, connect=_guarded({"private": private}))
    except (OSError, ValueError):
        return None


def up(spec: dict[str, Any]) -> dict[str, Any]:
    """Whether the followed address answers as expected: ``{state: up | down | not_measured, status, ms, tls_days,
    why, reach, private}``. A connection that could not be made is classified by ``reach.test_https``; a refused,
    timed-out or untrusted connection on a public address is down (the probe's rule), a name that does not resolve is
    not measured here (the check decides with what else answered), and a private address that cannot be reached is
    not measured."""
    url, private = str(spec.get("url") or ""), bool(spec.get("private"))
    expect, max_ms = int(spec.get("expect_status") or 200), int(spec.get("max_ms") or 2000)
    seen: dict[str, Any] = {}
    handler, guard = _SafeRedirect(private), {"private": private, "refused": False}

    def timed(address: str, timeout: float) -> int:
        seen["status"], seen["ms"], _ = _fetch(address, timeout, handler, guard=guard)
        return int(seen["status"])

    verdict, status = reach.test_https(url, opener=timed, timeout=HTTP_S)
    out: dict[str, Any] = {"state": "not_measured", "status": status,
                           "ms": round(seen["ms"]) if "ms" in seen else None,
           "tls_days": None, "why": None, "reach": None, "private": private}
    if handler.refused and status is not None and 300 <= status < 400:
        return out | {"why": "it redirects to an address Rihmasto does not follow (another network, or too many "
                             "redirects)", "reach": "redirect"}
    if guard["refused"]:
        return out | {"why": PRIVATE_NAME, "reach": "private"}
    if status is None:
        out["reach"] = verdict
        said = reach.VERDICTS.get(verdict, verdict)
        if private:
            return out | {"why": f"not reachable from this machine ({said}): it is on a private network"}
        if verdict in ("refused", "timeout", "tls"):
            return out | {"state": "down", "why": f"it does not answer: {said}"}
        return out | {"why": said}
    return out | _judged(url, status, out["ms"], expect, max_ms, private)


def _judged(url: str, status: int, ms: int | None, expect: int, max_ms: int, private: bool = False
            ) -> dict[str, Any]:
    if status != expect:
        return {"state": "down", "why": f"status {status}, expected {expect}"}
    if ms is not None and ms > max_ms:
        return {"state": "down", "why": f"{ms} ms, slower than {max_ms} ms"}
    days = _tls_days(url, private)
    if days is not None and days < TLS_DAYS:
        return {"state": "down", "tls_days": int(days), "why": f"its certificate ends in {int(days)} days"}
    return {"state": "up", "tls_days": int(days) if days is not None else None, "why": None}


# -- the version endpoint -----------------------------------------------------------------------------------------

def _dig(obj: Any, path: str) -> Any:
    for part in path.split("."):
        if not isinstance(obj, dict) or part not in obj:
            return None
        obj = obj[part]
    return obj


def _commit(value: Any) -> str | None:
    text = str(value or "").strip().lower()
    return text if COMMIT.match(text) else None


def _version(value: Any) -> str | None:
    text = str(value or "").strip()
    return text if isinstance(value, (str, int, float)) and VERSION.match(text) else None


def parse_version(text: str, key: str | None = None) -> tuple[str | None, str | None]:
    """(commit, version) from a version endpoint's or file's text: by ``key`` (a dotted JSON path), else the first of
    the usual keys, else from plain text (a 40-hex, a short hex, a semantic version)."""
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, dict):
        if key:
            value = _dig(obj, key)
            return (_commit(value), None) if _commit(value) else (None, _version(value))
        commit = next((c for c in (_commit(_dig(obj, k)) for k in DEFAULT_KEYS) if c), None)
        return commit, _version(obj.get("version"))
    plain = str(text or "")[:4096]
    found = HEX40.search(plain.lower()) or HEX_SHORT.search(plain.lower())
    if found:
        return found.group(0), None
    ver = SEMVER.search(plain)
    return None, (ver.group(0) if ver else None)


def read_version_url(project: Any, reader: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    """GET the version endpoint (no redirect followed, no proxy, 64 KiB, 10 s) and parse its commit or version."""
    url = str(reader.get("url") or "")
    seen: dict[str, Any] = {}
    guard = {"private": bool((spec or {}).get("private")), "refused": False}

    def opened(address: str, timeout: float) -> int:
        seen["status"], _, seen["body"] = _fetch(address, timeout, reach._NoRedirect(),
                                                 "application/json, text/plain", guard=guard)
        return int(seen["status"])

    verdict, status = reach.test_https(url, opener=opened, timeout=HTTP_S)
    if guard["refused"]:
        return not_read("version_url", f"the version address: {PRIVATE_NAME}", verdict="private")
    if status is None:
        return not_read("version_url", f"the version address could not be read: {reach.VERDICTS.get(verdict)}",
                        verdict=verdict)
    if 300 <= status < 400:
        return not_read("version_url", "the version address redirects elsewhere and Rihmasto does not follow it: "
                                       "give the address it ends at", verdict="redirect")
    if status != 200:
        return not_read("version_url", f"the version address answered status {status}", verdict="http_error")
    commit, version = parse_version(seen.get("body", b"").decode("utf-8", "replace"), reader.get("key"))
    if not commit and not version:
        return not_read("version_url", "the version address gave no commit or version Rihmasto could read")
    return reading("version_url", commit=commit, version=version, deploy="success")


# -- validation and the catalogue ---------------------------------------------------------------------------------

def _secretish(name: str, kind: str) -> bool:
    low = name.lower()
    if kind == "version_url" and low == "key":
        return False
    return any(word in low for word in SECRETISH)


def _names_allowed(reader: dict[str, Any], kind: str, spec: Any) -> None:
    """No setting named like a credential, and none the reader does not take."""
    if any(name != "kind" and _secretish(str(name), kind) for name in reader):
        raise DeploymentRefused(NO_CREDENTIALS)
    unknown = sorted(k for k in reader if k != "kind" and k not in spec.fields)
    if unknown:
        raise DeploymentRefused(f"the {spec.label} reader takes {', '.join(spec.fields) or 'no settings'}, not "
                                f"{', '.join(unknown)}")


def _fields(reader: dict[str, Any], kind: str, spec: Any) -> dict[str, Any]:
    """The given settings, each matched by its rule (never starting with -)."""
    out: dict[str, Any] = {"kind": kind}
    for name, (rule, words) in spec.fields.items():
        value = str(reader.get(name) or "").strip()
        if not value:
            continue
        if value.startswith("-") or not re.fullmatch(rule, value):
            raise DeploymentRefused(f"the {spec.label} reader's {name}: {words}")
        out[name] = value
    return out


def validate(reader: Any, *, project: Any = None, persona: str = "", private: bool = False) -> dict[str, Any]:
    """One reader's settings checked and normalised; DeploymentRefused with what to give instead."""
    if not isinstance(reader, dict):
        raise DeploymentRefused("a reader is an object: its kind and settings")
    _load()
    kind = str(reader.get("kind") or "")
    if kind not in READERS:
        raise DeploymentRefused(f"a reader is one of {', '.join(sorted(READERS))}, not {kind!r}")
    spec = READERS[kind]
    _names_allowed(reader, kind, spec)
    if kind == "ssh":
        from kernel import deploy_ssh

        return deploy_ssh.validate(reader, project=project, persona=persona)
    out = _fields(reader, kind, spec)
    if kind == "version_url":
        out["url"] = checked_url(out.get("url"), private, "the version address")
    if spec.needs == "gh" and not out.get("repo"):
        out["repo"] = _repo_of(project)
    missing = [k for k in spec.required if not out.get(k)]
    if missing:
        raise DeploymentRefused(f"the {spec.label} reader needs {', '.join(missing)}")
    return out


def _repo_of(project: Any) -> str:
    from kernel import project_origin

    if project is None:
        raise DeploymentRefused("name the GitHub repository (owner/name)")
    found = project_origin.github_repo(project)
    if not found.get("slug"):
        raise DeploymentRefused(f"name the GitHub repository (owner/name): {found.get('why') or 'none is known'}")
    return str(found["slug"])


def catalogue() -> list[dict[str, Any]]:
    """Every reader, its settings and their words, the tool it needs and whether that tool is here (nothing runs)."""
    _load()
    return [{"kind": r.kind, "label": r.label, "needs": r.needs, "required": list(r.required),
             "fields": {k: words for k, (_, words) in r.fields.items()},
             "installed": True if r.needs is None else bool(shutil.which(r.needs))} for r in READERS.values()]


def read(project: Any, reader: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    """One reader read, never raising: an unexpected error is a reading not read, in words free of addresses."""
    _load()
    kind = str(reader.get("kind") or "")
    if kind not in READERS:
        return not_read(kind or "unknown", "this kind of reader is not known here")
    try:
        return READERS[kind].read(project, reader, spec)
    except Exception as exc:  # noqa: BLE001 - a reader's I/O fault is "not read", never a failure or a leak
        return not_read(kind, f"the reader could not read it ({type(exc).__name__})")


def _load() -> None:
    """The readers of the other modules register themselves when imported."""
    if "ssh" not in READERS or "gh_pages" not in READERS:
        __import__("kernel.deploy_gh")
        __import__("kernel.deploy_ssh")


READERS["version_url"] = Reader(
    "version_url", "Version address", {"url": (r"https?://\S{1,490}", "an http(s) address that answers the version"),
                                       "key": (KEY_PATH.pattern[:-2], "a JSON field, such as commit or build.commit")},
    ("url",), None, read_version_url)
