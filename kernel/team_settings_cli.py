"""`rihmasto teams settings*`: a team's own settings from a terminal (FR-TM8, CO-10, FR-TCL1), the same as the cockpit's
Team settings card and its routes (cockpit/team_settings_routes.py).

    rihmasto teams settings TEAM [--json]                  each value with its scope (the team, all teams, the shipped
                                                           default) and the team's projects that override it
    rihmasto teams settings-preview TEAM --file F.json --persona it      the lines a change would say; nothing recorded
    rihmasto teams settings-set TEAM --file F.json [--reason R] --person P --persona it
    rihmasto teams settings-undo TEAM --person P --persona it              the earlier settings back exactly

The file holds the route's body: ``enforcement`` (levels, reviewers, preset), ``models`` (role to ``model@endpoint`` or
``inherit``) and ``roads`` (environment to road or ``inherit``). In a team only IT sets them; a home of one person with
one team has no team layer (its settings are set for all its projects). A loosened level needs ``--reason``. Every
write is signed and in the factory's ledger, as the cockpit's is. kernel/teams_cli.py attaches these to `teams`.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel import team_settings as ts
from kernel import team_settings_view as view
from kernel.people import PERSONAS

Args = argparse.Namespace


def add_to(t: Any) -> None:
    """Add the settings commands to `rihmasto teams`'s subcommands (``t``)."""
    show = t.add_parser("settings", help="a team's own settings, each with where it comes from (FR-TM8)")
    show.add_argument("team")
    show.add_argument("--json", action="store_true")
    prev = t.add_parser("settings-preview", help="what a change of a team's settings would do; nothing recorded")
    prev.add_argument("team")
    prev.add_argument("--file", required=True, help="the change as JSON: enforcement, models, roads")
    prev.add_argument("--persona", required=True, choices=PERSONAS)
    setter = t.add_parser("settings-set", help="change a team's settings (IT), signed; --reason when loosening")
    setter.add_argument("team")
    setter.add_argument("--file", required=True, help="the change as JSON: enforcement, models, roads")
    signed_args(setter)
    undo = t.add_parser("settings-undo", help="put the team's settings back as before its last change")
    undo.add_argument("team")
    signed_args(undo)


def signed_args(p: argparse.ArgumentParser) -> None:
    """The person, persona and reason every signed command takes."""
    p.add_argument("--person", required=True)
    p.add_argument("--persona", required=True, choices=PERSONAS)
    p.add_argument("--reason", default="")


def _body(path: str) -> dict[str, Any]:
    """The change in the file, shaped as the route takes it (each part an object)."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read {path}: {exc}") from None
    if not isinstance(doc, dict):
        raise ValueError("the file holds an object: enforcement, models and roads")
    for key in ts.PARTS:
        if doc.get(key) is not None and not isinstance(doc[key], dict):
            raise ValueError(f"{key} is an object")
    return {key: doc.get(key) for key in ts.PARTS}


def said(d: dict[str, Any]) -> str:
    """The settings card in lines: each cell, model and road with where it comes from, then who overrides it."""
    if d.get("solo"):
        return f"{d['team']['name']}: {d['solo_says']}"
    lines = [f"{d['team']['name']} ({d['team']['id']}): its projects read these settings."]
    lines += [f"  {c['env']}/{c['family']}: {c['level']} ({c['from']})" for c in d.get("cells") or []]
    lines += [f"  model for {m['role']}: {m.get('model') or 'not set'} ({m['from']})" for m in d.get("models") or []]
    lines += [f"  road for {r['env']}: {r.get('road') or 'not set'} ({r['from']})" for r in d.get("roads") or []]
    over = d.get("overriding") or []
    lines += [f"  {o['project']} {o['from']}: {', '.join(o['cells']) or 'its own road or reviewers'}" for o in over]
    if not over:
        lines.append("  No project of the team overrides it.")
    return "\n".join(lines)


def _show(f: Any, a: Args) -> dict[str, Any]:
    d = view.describe(f, a.team)
    return d | {"said": said(d)}


def _preview(f: Any, a: Args) -> dict[str, Any]:
    out = ts.preview(f, a.team, persona=a.persona, **_body(a.file))
    return out | {"said": "\n".join(out["lines"]) + ("\nLoosening a level needs --reason." if out["needs_reason"]
                                                      else "")}


def _set(f: Any, a: Args) -> dict[str, Any]:
    out = ts.set(f, a.team, person=a.person, persona=a.persona, reason=a.reason, **_body(a.file))
    return out | {"said": "\n".join(out["lines"])}


def _undo(f: Any, a: Args) -> dict[str, Any]:
    out = ts.undo(f, a.team, person=a.person, persona=a.persona)
    return out | {"said": "\n".join(out["lines"])}


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "teams settings": _show, "teams settings-preview": _preview, "teams settings-set": _set,
    "teams settings-undo": _undo,
}


def handlers(show: Callable[[Any], Any], say: Callable[..., Any] | None = None
             ) -> dict[str, Callable[[Any, Args], int]]:
    """Each command shows its words with ``say`` (``--json``, or no ``say``: the record with ``show``); a refusal is
    one line, exit 2 (kernel/address_cli.py's handlers_for)."""
    from kernel.address_cli import handlers_for

    return handlers_for(COMMANDS, show, say)
