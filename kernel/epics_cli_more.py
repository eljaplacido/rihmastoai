"""More of `rihmasto epics` (kernel/devcli.py, FR-S2-AC-7): accept or reopen an epic, and link a project's own epic.

    rihmasto epics accept <pid> E-1 [--reason R] --person ... --persona product_owner|business_owner
    rihmasto epics reopen <pid> E-1 [--reason R] --person ... --persona product_owner|business_owner
    rihmasto epics own-link <pid> <code> [--epic E-1] --person ... --persona product_owner|business_owner

Each runs the same kernel write as its cockpit route (``post_epic_accept``, ``post_epic_reopen``,
``post_epic_own_link``, cockpit/dev_routes.py), so the ledger record is the route's: ``epic_accepted`` with the
criteria counts, ``epic_reopened``, ``epic_linked`` with the own epic's file and line. A missing criterion is refused
with why unless ``--reason`` says why it is accepted anyway (accepted with gaps); ``own-link`` without ``--epic``
brings the own epic in as a canon epic. A non-person, or a persona other than a product owner or business owner, is
refused as the routes refuse it (exit 2, one line).
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from kernel.asks_cli import _signed as _signer  # --person and --persona, as every signed command takes them

Args = argparse.Namespace
HELP = {"accept": "accept an epic when its criteria hold, or with gaps said (FR-S2-AC-6)",
        "reopen": "reopen an accepted epic, its acceptance kept in its history",
        "own-link": "link one of the project's own epics to a canon epic, or bring it in (FR-S2-AC-4)"}


def add(ep: Any) -> None:
    """Add accept, reopen and own-link to `epics`' subcommands (``ep``: its subparsers)."""
    for name in ("accept", "reopen"):
        p = ep.add_parser(name, help=HELP[name])
        p.add_argument("pid")
        p.add_argument("epic", help="the canon epic, such as E-1")
        p.add_argument("--reason", default="", help="why: needed to accept with gaps (failing or not measured)")
        _signer(p)
    p = ep.add_parser("own-link", help=HELP["own-link"])
    p.add_argument("pid")
    p.add_argument("code", help="the own epic's code, as the Board's Epics shows it")
    p.add_argument("--epic", help="the canon epic to link it to (E-1); none brings it in as a canon epic")
    _signer(p)


def _eid(text: str | None) -> str | None:
    from kernel import epics

    eid = str(text or "").strip().upper() or None
    if eid is not None and not epics.EID.match(eid):
        raise ValueError("--epic is a canon epic's id (E-1), or none to bring the own epic in")
    return eid


def _accept(f: Any, a: Args) -> dict[str, Any]:
    from kernel import epics_accept

    return epics_accept.accept(f.project(a.pid), str(a.epic).upper(), person=a.person, persona=a.persona,
                               reason=a.reason or "")


def _reopen(f: Any, a: Args) -> dict[str, Any]:
    from kernel import epics_accept

    return epics_accept.reopen(f.project(a.pid), str(a.epic).upper(), person=a.person, persona=a.persona,
                               reason=a.reason or "")


def _own_link(f: Any, a: Args) -> dict[str, Any]:
    from kernel import epics_own

    return epics_own.link_own(f.project(a.pid), a.code, _eid(a.epic), person=a.person, persona=a.persona)


HANDLERS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "epics accept": _accept, "epics reopen": _reopen, "epics own-link": _own_link}

__all__ = ["HANDLERS", "add"]
