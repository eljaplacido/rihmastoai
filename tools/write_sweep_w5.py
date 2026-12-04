"""The write sweep's resolvers for wave 5 (tools/write_sweep.py, FR-SWP1): data/review/budgets (FR-DAT2) and the first
notification channel (FR-NOT1).

Each reads what its operation acts on the way its own view reads it, and returns the project and the arguments; with
none it raises NotPressed("nothing"). Testing a channel sends a notice to its receiver, so it is not pressed
(tools/write_sweep_args.py NOT_HERE: outside).
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_args import NotPressed, _projects

Found = tuple[Any, dict[str, Any]]


def cleanup_to_propose(f: Any) -> Found:
    """A clean-up proposed for the home (Rihmasto's own), when something can go safely in the copy."""
    from kernel import data_stores

    if not data_stores.candidates(f):
        raise NotPressed("nothing", "nothing in the copy can go safely: no clean-up to propose")
    return None, {}


def folder_map_to_reread(f: Any) -> Found:
    """A project whose folder map was read, its code on this computer (an adopted copy or its folder)."""
    from kernel.data_reread import where_from

    for p in _projects(f):
        if not p.path("material.json").exists():
            continue
        try:
            where_from(p)
        except ValueError:
            continue
        return p, {}
    raise NotPressed("nothing", "a project whose folder map was read, with its code on this computer")


def budget_to_set(f: Any) -> Found:
    """The job logs' budget, platform-wide: 500 MB."""
    return None, {"store": "jobs", "bytes": 500 * 1024 * 1024}


def channel_new(f: Any) -> Found:
    return None, {"sink": "teams", "url_env": "TEAMS_URL"}


def fallbacks(f: Any) -> Found:
    from kernel import notify_setup, relay

    rows = notify_setup.fallbacks(f)
    if not rows or not relay.subscriptions(f):
        raise NotPressed("nothing", "an automation that logs a square signal for want of a channel, and a channel")
    return None, {"automations": [r["id"] for r in rows]}


W5: dict[str, Callable[[Any], Found]] = {
    "propose_cleanup": cleanup_to_propose,
    "reread_material": folder_map_to_reread,
    "set_store_budget": budget_to_set,
    "add_channel": channel_new,
    "switch_to_channel": fallbacks,
}
