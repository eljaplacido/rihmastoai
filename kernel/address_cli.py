"""`rihmasto address`: the address others use to open this cockpit, from a terminal (FR-RMT1, CO-10, FR-TCL1), the same
as the Settings card and its routes (cockpit/reach_address_routes.py).

    rihmasto address show [--json]                   where links made now point, and why
    rihmasto address set URL [--reason R] --person P --persona X     save it (an empty URL removes it), signed
    rihmasto address test [--url URL] [--json]       fetch it once from this machine; nothing is recorded

Only https and an origin are taken: http, an inner IP or a path is refused, as the cockpit refuses it. The developer or
IT working alone sets it, IT in a team; every change is in the factory's ledger with the address before.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from kernel import cockpit_address as address
from kernel import cockpit_address_steps as walk
from kernel.people import PERSONAS

Args = argparse.Namespace


def add_parsers(sub: Any) -> None:
    a = sub.add_parser("address", help="the address others use to open this cockpit (FR-RMT1)"
                       ).add_subparsers(dest="sub", required=True)
    show = a.add_parser("show", help="where links made now point, and why")
    show.add_argument("--json", action="store_true")
    setter = a.add_parser("set", help="save the address others use (https, an origin); an empty one removes it")
    setter.add_argument("url")
    setter.add_argument("--person", required=True)
    setter.add_argument("--persona", required=True, choices=PERSONAS)
    setter.add_argument("--reason", default="")
    test = a.add_parser("test", help="fetch the address once from this machine; nothing is recorded")
    test.add_argument("--url", default=None, help="another address than the saved one")
    test.add_argument("--json", action="store_true")


def _show(f: Any, a: Args) -> dict[str, Any]:
    out = address.reachable(f, address.served_public_origin(), None, own=f"http://127.0.0.1:{address.served_port()}")
    where = ("It opens on other devices too." if out["reachable_elsewhere"]
             else "It opens only on this machine: set the address of an HTTPS front with `rihmasto address set`.")
    return out | {"history": address.history(f),
                  "said": f"Links point at {out['url']}, from {out['source_words']}. {where}"}


def _set(f: Any, a: Args) -> dict[str, Any]:
    out = address.set_address(f, a.url, person=a.person, persona=a.persona, reason=a.reason)
    return out | {"said": " ".join(out["lines"])}


def _test(f: Any, a: Args) -> dict[str, Any]:
    url = a.url or address.stored(f) or address.served_public_origin()
    if not url:
        raise ValueError("there is no address to test yet: save the HTTPS front's address first")
    out = walk.test(url)
    return out | {"said": out["says"]}


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "address show": _show, "address set": _set, "address test": _test,
}


def handlers_for(commands: dict[str, Callable[[Any, Args], dict[str, Any]]], show: Callable[[Any], Any],
                 say: Callable[..., Any] | None = None) -> dict[str, Callable[[Any, Args], int]]:
    """Each command shows its words with ``say`` (``--json``, or no ``say``: the record with ``show``); a refusal is
    one line, exit 2. Shared with kernel/team_settings_cli.py."""
    from kernel import devcli

    def make(name: str) -> Callable[[Any, Args], int]:
        def go(f: Any, a: Args) -> int:
            printer = show if getattr(a, "json", False) or say is None else (lambda res: say(res.get("said", res)))
            return devcli._run(printer, name, commands[name])(f, a)
        return go

    return {name: make(name) for name in commands}


def handlers(show: Callable[[Any], Any], say: Callable[..., Any] | None = None
             ) -> dict[str, Callable[[Any, Args], int]]:
    """Each command prints its words (``--json``: its record); a refusal is one line, exit 2."""
    return handlers_for(COMMANDS, show, say)
