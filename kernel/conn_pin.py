"""Test connection connects to the address it judged, never to a second answer of the name (FR-RCH2, DNS rebinding).

kernel/conn_test.py's ``_gate`` resolves a host once and judges every address it answers with (kernel/conn_policy.py
``judge``: metadata never, private only for who may save there). Letting the request look the name up again would
undo that judgement: a name that answers with a public address first and a metadata or private one a moment later
would get the GET. So:

- ``opener(ip)``: one GET (redirects not followed) whose connection goes to ``ip``, while TLS and the Host header still
  name the host (its certificate is verified for that name), and with no proxy from the environment (a proxy would
  resolve the name itself);
- ``git_pin(url, ip)``: git's own options for a repository address over http(s): ``http.curloptResolve`` pins the
  host to ``ip`` and ``http.proxy=`` turns any proxy off; a ``git://`` address is rewritten to the address itself
  (no TLS names it). An ssh address is judged as ``ssh -G`` gives it and needs neither.
"""

from __future__ import annotations

import http.client
import socket
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

PROXY_ENV = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")


def _connection(cls: Any, ip: str) -> Callable[..., Any]:
    """An http.client connection class whose socket goes to ``ip`` (the request still names the host)."""
    def make(*args: Any, **kwargs: Any) -> Any:
        conn = cls(*args, **kwargs)

        def connect(where: tuple[str, int], *rest: Any, **kw: Any) -> socket.socket:
            return socket.create_connection((ip, where[1]), *rest, **kw)
        conn._create_connection = connect
        return conn
    return make


class _PinnedHTTP(urllib.request.HTTPHandler):
    ip = ""

    def http_open(self, req: Any) -> Any:
        return self.do_open(_connection(http.client.HTTPConnection, self.ip), req)


class _PinnedHTTPS(urllib.request.HTTPSHandler):
    ip = ""

    def https_open(self, req: Any) -> Any:
        return self.do_open(_connection(http.client.HTTPSConnection, self.ip), req,
                            context=self._context)   # type: ignore[attr-defined]


def opener(ip: str, seam: Callable[[str, float], int] | None = None) -> Callable[[str, float], int]:
    """reach.Opener's shape (url, timeout -> HTTP status; HTTPError for 3xx-5xx), connecting to ``ip`` only; a test's
    ``seam`` when it gives one."""
    from kernel import reach

    if seam is not None:
        return seam
    plain, tls = _PinnedHTTP(), _PinnedHTTPS()
    plain.ip = tls.ip = ip

    def open_(url: str, timeout: float) -> int:
        built = urllib.request.build_opener(urllib.request.ProxyHandler({}), reach._NoRedirect(), plain, tls)
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "rihmasto-reach"})
        with built.open(req, timeout=timeout) as res:   # noqa: S310 - an address the policy judged, at that address
            return int(res.status)
    return open_


def git_pin(url: str, ip: str | None) -> tuple[list[str], str]:
    """(git ``-c`` options, the url to give git) so git connects to ``ip`` only; ``([], url)`` with no ``ip``."""
    if not ip:
        return [], url
    parts = urllib.parse.urlsplit(url)
    shown = f"[{ip}]" if ":" in ip else ip
    scheme = parts.scheme.lower()
    if scheme in ("http", "https"):
        port = parts.port or (443 if scheme == "https" else 80)
        return ["-c", f"http.curloptResolve={parts.hostname}:{port}:{shown}", "-c", "http.proxy="], url
    if scheme == "git":
        netloc = shown + (f":{parts.port}" if parts.port else "")
        return [], urllib.parse.urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))
    return [], url


__all__ = ["PROXY_ENV", "git_pin", "opener"]
