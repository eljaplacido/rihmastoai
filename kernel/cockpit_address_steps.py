"""Open the cockpit from another device, step by step from the real state (FR-RMT1): the walkthrough the Settings card
(cockpit/static/remote_access.js) and Ask Rihma (kernel/remote_access_chat.py) both give, and the Test that fetches
the address through the server.

The steps, each with its state (``done``, ``todo``, ``restart`` or ``fallback``):

a. **this machine**: always done;
b. **your own devices**: an HTTPS front to 127.0.0.1:<port> (``tailscale serve``, or any HTTPS reverse proxy), the
   cockpit restarted with ``--public-origin https://<name>``, the address saved, then Test;
c. **a teammate**: team access through IT's sign-in proxy (docs/guides/access.md);
d. **an SSH tunnel**, the fallback, with its warning.

Nothing here writes. The Test records nothing either: it says whether the address answers, and whether it is this
cockpit or a front that this cockpit refuses until it is restarted behind it.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from kernel import cockpit_address as address
from kernel.store import Factory

TEST_TIMEOUT = 5
MARK = b"<title>Rihmasto cockpit</title>"
REFUSED_MARK = b"open the cockpit at"
Step = dict[str, Any]


def _here(port: int) -> Step:
    return {"id": "here", "title": "On this machine", "state": "done",
            "says": f"Open http://127.0.0.1:{port}/ in a browser here: it works now."}


def _devices(factory: Factory, public_origin: str | None, port: int) -> Step:
    home = address.stored(factory)
    serve = f"tailscale serve --bg http://127.0.0.1:{port}"
    start = "python -m cockpit.server --public-origin " + (home or public_origin or "https://<name>")
    if public_origin and (home in (None, public_origin)):
        return {"id": "devices", "title": "Your own devices", "state": "done",
                "says": f"Your devices open {public_origin}: the cockpit runs behind that HTTPS front."
                        + ("" if home else " Save it below as the address others use, so links made on any machine "
                                           "point there.")}
    if home:
        return {"id": "devices", "title": "Your own devices", "state": "restart", "commands": [start],
                "says": f"Links point at {home}, but the cockpit was not started behind it, so it refuses requests "
                        "that come through it. Restart the cockpit with that address, then press Test."}
    return {"id": "devices", "title": "Your own devices", "state": "todo", "commands": [serve, start],
            "says": f"Put an HTTPS front before the cockpit: on a tailnet, '{serve}' (or any HTTPS reverse proxy to "
                    f"127.0.0.1:{port}). Restart the cockpit with --public-origin and the front's https:// address, "
                    "save that address below, and press Test."}


def _teammate(factory: Factory) -> Step:
    from kernel import access as kaccess

    acc = kaccess.load(factory)
    proxy = getattr(acc, "proxy", None)
    if acc.enforced and proxy is not None:
        return {"id": "teammate", "title": "A teammate", "state": "done",
                "says": f"Teammates sign in at {proxy.origin} through IT's sign-in proxy, as themselves."}
    return {"id": "teammate", "title": "A teammate", "state": "todo", "route": "#/settings", "control": "people_access",
            "guide": "docs/guides/access.md",
            "says": "A teammate signs in as themselves: switch to team access (Settings > People and access) and "
                    "ask IT for the organisation's sign-in proxy before the cockpit (docs/guides/access.md). A shared "
                    "link without it would act as you."}


def _tunnel(port: int) -> Step:
    return {"id": "tunnel", "title": "An SSH tunnel (the fallback)", "state": "fallback",
            "commands": [f"ssh -L {port}:127.0.0.1:{port} <this host>"],
            "says": f"From a computer with SSH to this one: open the tunnel on the same port {port}, then the sign-in "
                    "link. Careful: whoever holds the tunnel acts as you, and links made through it point at that "
                    "computer's own 127.0.0.1, so they open nowhere else."}


def steps(factory: Factory, public_origin: str | None = None, request_origin: str | None = None,
          port: int | None = None) -> dict[str, Any]:
    """Where links point now (and why), and each step from the real state, the next one to do first."""
    port = int(port or address.served_port())
    now = address.reachable(factory, public_origin, request_origin)
    rows = [_here(port), _devices(factory, public_origin, port), _teammate(factory), _tunnel(port)]
    todo = next((r for r in rows if r["state"] in ("todo", "restart")), None)
    return {**now, "port": port, "stored": address.stored(factory), "public_origin": public_origin,
            "steps": rows, "next": todo["id"] if todo else None, "editors": list(address.editors(factory)),
            "history": address.history(factory)}


Opener = Callable[..., Any]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """The Test follows no redirect: a front that sends it elsewhere is said as such, and nothing else is fetched."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def _send(req: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.build_opener(NoRedirect).open(req, timeout=timeout)


def test(url: str, *, opener: Opener | None = None, timeout: float = TEST_TIMEOUT) -> dict[str, Any]:
    """Fetch ``<url>/`` once from this server and say what answered. It records nothing, and follows no redirect."""
    base = address.check_address(url)
    req = urllib.request.Request(base + "/", headers={"User-Agent": "rihmasto-address-test"}, method="GET")
    send = opener or _send
    try:
        with send(req, timeout=timeout) as res:
            status, body = res.status, res.read(200_000)
    except urllib.error.HTTPError as exc:
        with exc:
            status, body = exc.code, exc.read(20_000)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        return {"url": base, "ok": False, "status": None, "is_cockpit": False,
                "says": f"{base} does not answer from this machine ({str(reason)[:160]}). Is the HTTPS front running, "
                        "and is its name right?"}
    if status == 200 and MARK in body:
        return {"url": base, "ok": True, "status": status, "is_cockpit": True,
                "says": f"{base} opens this cockpit. Open it on your phone or another computer, then sign in."}
    if status == 403 and REFUSED_MARK in body:
        return {"url": base, "ok": False, "status": status, "is_cockpit": True,
                "says": f"{base} reaches this cockpit, which refuses the address: restart it with --public-origin "
                        f"{base}."}
    moved = " (a redirect, which the Test does not follow)" if 300 <= int(status or 0) < 400 else ""
    return {"url": base, "ok": False, "status": status, "is_cockpit": False,
            "says": f"{base} answered {status}{moved}, but not as this cockpit: check that the front forwards to "
                    f"127.0.0.1:{address.served_port()}."}
