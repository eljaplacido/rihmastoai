"""The address others use to open the cockpit (FR-RMT1): one setting per home, and the one answer every made link
reads, so an observer link, an outside reviewer's link or a notice made on the host opens on a phone too.

The cockpit listens on 127.0.0.1 only. Reaching it from another device takes an HTTPS front that forwards to it (your
own devices: ``tailscale serve`` or any reverse proxy; a teammate: team access through IT's proxy) or, as the fallback,
an SSH tunnel. Until then a link made on the host points at ``http://127.0.0.1:<port>``, which opens only on the host.

``reachable`` says where links point now, and why, in this order:

1. the cockpit's ``--public-origin`` (the HTTPS front it was started behind);
2. the home's **address others use** (``set_address``: https, an origin only, so no token or path can be in it);
3. the relay's cockpit address when IT changed it from the default (``rihmasto relay cockpit``);
4. People in the loop's ``link_base`` (where outside reviewers' links point);
5. the address the person reached the cockpit at (the request's origin), else the cockpit's own.

``reachable_elsewhere`` is False for a loopback address: the reply that made a link then says it opens only on this
machine and names the walkthrough (Settings > Open from another device). The address is set by the developer or IT
working alone, by IT in a team; signed, and in the factory's ledger with the address before. Nothing here is a secret.
An IP literal that is private, link-local or reserved is refused: a front is reached by its name, and the address's
Test (kernel/cockpit_address_steps.py) must not become a probe of the host's own network.
"""

from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from kernel.canon import DecisionRefused
from kernel.people import is_person
from kernel.store import Factory, read_json, write_json

SCHEMA = "rihmasto.cockpit_address/1"
SET_KIND = "cockpit_address_set"
SOLO_EDITORS, TEAM_EDITORS = ("developer", "it"), ("it",)
DEFAULT_PORT = 8787
WALKTHROUGH = {"route": "#/settings", "control": "reach_address"}
SOURCE_WORDS = {"public_origin": "the HTTPS front the cockpit was started behind (--public-origin)",
                "home": "the address others use, set in Settings > Open from another device",
                "relay": "the relay's cockpit address, set by IT",
                "link_base": "where outside reviewers' links point, set by IT in People in the loop",
                "request": "the address you opened the cockpit at"}
LOCAL_SAYS = ("This link opens only on this machine: it points at {url}. To open it on a phone or another computer, "
              "put an HTTPS front before the cockpit and save its address in Settings > Open from another device.")
_SERVED: dict[str, Any] = {"public_origin": None, "port": None}


# -- the address -------------------------------------------------------------------------------------------------

def _file(factory: Factory) -> Path:
    return factory.home / "_cockpit" / "address.json"


def check_address(url: Any) -> str:
    """An address others use: https, a host, an origin only (no user, path, query or fragment: never a token)."""
    text = str(url or "").strip()
    parts = urlsplit(text)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or "@" in parts.netloc:
        raise ValueError("the address others use is an https:// address with a host (no user name): the sign-in "
                         "link and the session must never cross a network in clear")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("the address others use is an origin only (https://name, no path, query or fragment)")
    if not _plain(text, parts):
        raise ValueError("the address has a port that is a number and no space or control character")
    if local_only(text):
        raise ValueError("that address is this machine's own: others cannot open it")
    if _inner_ip(parts.hostname):
        raise ValueError("that address is a private, link-local or reserved IP: give the HTTPS front's name (its "
                         "certificate names a host)")
    return f"https://{parts.netloc.lower()}"


def _inner_ip(host: str) -> bool:
    """An IP literal no front is addressed by: private, link-local, loopback, unspecified, multicast or reserved (a
    shared-space address, as a tailnet gives, is none of these)."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    mapped = getattr(ip, "ipv4_mapped", None)
    ip = mapped or ip
    return any((ip.is_private, ip.is_link_local, ip.is_loopback, ip.is_unspecified, ip.is_multicast, ip.is_reserved))


def _plain(text: str, parts: Any) -> bool:
    """A port that is a number, and no space or control character anywhere."""
    try:
        port_ok = parts.port is None or parts.port > 0
    except ValueError:
        return False
    return port_ok and not any(ch.isspace() or not ch.isprintable() for ch in text)


def local_only(url: str) -> bool:
    """Whether an address opens only on this machine (127.x, localhost, ::1, or none)."""
    host = (urlsplit(str(url or "")).hostname or "").lower()
    return host in ("localhost", "::1", "0.0.0.0", "") or host.startswith("127.") or host.endswith(".localhost")


def stored(factory: Factory) -> str | None:
    doc = read_json(_file(factory), None)
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return None
    try:
        return check_address(doc.get("url"))
    except ValueError:
        return None


def served(public_origin: str | None, port: int | None) -> None:
    """The running cockpit's front and port (cockpit/server.py main), for the answers that have no request."""
    _SERVED.update(public_origin=public_origin, port=port)


def served_public_origin() -> str | None:
    return _SERVED.get("public_origin")


def served_port() -> int:
    return int(_SERVED.get("port") or DEFAULT_PORT)


def _relay(factory: Factory) -> str | None:
    from kernel import relay
    from kernel.events import DEFAULT_COCKPIT

    url = str(relay.config(factory).get("cockpit") or "").rstrip("/")
    return url if url and url != DEFAULT_COCKPIT else None


def _link_base(factory: Factory) -> str | None:
    from kernel import hitl

    return ((hitl.settings(factory).get("channels") or {}).get("link_base") or "").rstrip("/") or None


def reachable(factory: Factory, server_public_origin: str | None = None, request_origin: str | None = None,
              *, own: str | None = None) -> dict[str, Any]:
    """Where links made now point: ``{url, source, source_words, reachable_elsewhere, walkthrough}``."""
    from kernel.events import DEFAULT_COCKPIT

    order = (("public_origin", server_public_origin), ("home", stored(factory)), ("relay", _relay(factory)),
             ("link_base", _link_base(factory)), ("request", request_origin or own or DEFAULT_COCKPIT))
    source, url = next((s, str(u).rstrip("/")) for s, u in order if u)
    elsewhere = not local_only(url)
    return {"url": url, "source": source, "source_words": SOURCE_WORDS[source], "reachable_elsewhere": elsewhere,
            "walkthrough": WALKTHROUGH}


def local_note(url: str) -> dict[str, Any]:
    """What a reply that made a link adds when the link opens only on this machine, else nothing."""
    if not local_only(url):
        return {}
    return {"reach": {"local_only": True, "says": LOCAL_SAYS.format(url=url.rstrip("/")), **WALKTHROUGH}}


# -- changing it -------------------------------------------------------------------------------------------------

def editors(factory: Factory) -> tuple[str, ...]:
    from kernel import teams

    return SOLO_EDITORS if teams.is_solo(factory) else TEAM_EDITORS


def check_who(factory: Factory, person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: the address is set by a named person")
    allowed = editors(factory)
    if persona not in allowed:
        who = "the developer or IT" if len(allowed) > 1 else "IT"
        raise DecisionRefused(f"a {persona or 'person with no role'} may not set the address others use; {who} does")


def set_address(factory: Factory, url: Any, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """Save the address others use (an empty one removes it), signed, in the factory's ledger with the one before."""
    from kernel.learn import factory_project

    check_who(factory, person, persona)
    after = check_address(url) if str(url or "").strip() else None
    before = stored(factory)
    if after == before:
        return {"url": after, "saved": False, "lines": ["Nothing changes."]}
    if after is None:
        _file(factory).unlink(missing_ok=True)
    else:
        write_json(_file(factory), {"schema": SCHEMA, "url": after, "set_by": person, "persona": persona,
                                    "at": factory.clock.stamp()})
    factory_project(factory).log(SET_KIND, {"before": before, "after": after, "by": person, "persona": persona,
                                            "reason": " ".join(str(reason or "").split())[:300]})
    said = f"Links now point at {after}." if after else "The address others use is removed."
    return {"url": after, "saved": True, "lines": [said]}


def history(factory: Factory, limit: int = 10) -> list[dict[str, Any]]:
    from kernel.learn import factory_project

    own = factory_project(factory, create=False)
    rows = [{"at": r["event"].get("at"), **(r["event"].get("payload") or {})}
            for r in own.ledger().of_kind(SET_KIND)] if own is not None else []
    return rows[-limit:][::-1]
