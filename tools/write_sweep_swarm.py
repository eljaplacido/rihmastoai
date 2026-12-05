"""The write sweep's resolvers for the swarm's attention queue (tools/write_sweep.py, FR-SWP1; FR-SWV1-AC-5): a standing
rule kept on a project, that rule taken away again, and a snooze of what the project's Swarm says needs a person. Each
reads the record its operation acts on the way the Swarm reads it, and returns the project and the arguments; with
none it raises NotPressed("nothing").
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_args import NotPressed, main_project

Found = tuple[Any, dict[str, Any]]


def _main(f: Any) -> Any:
    p = main_project(f)
    if p is None:
        raise NotPressed("nothing", "a project to keep a swarm rule on")
    return p


def rule_new(f: Any) -> Found:
    """A project rule that quiets failing runs for a week (the Swarm's Needs you, Quiet this kind)."""
    return _main(f), {"kind": "failing", "match": "any", "scope": "project", "days": 7}


def rule_kept(f: Any) -> Found:
    """The newest project rule a person kept (the Swarm's rules list, Undo)."""
    from kernel import swarm_attention

    for p in [main_project(f), *f.projects()]:
        if p is None or p.pid.startswith("_") or p.meta.get("archived"):
            continue
        kept = swarm_attention.rules(f, p)["project"]
        if kept:
            return p, {"rule": kept[-1]["id"]}
    raise NotPressed("nothing", "a swarm rule kept on a project")


def snooze_needs(f: Any) -> Found:
    """Snooze what the Swarm says needs a person for a day; with nothing stuck, its first lane (a snooze is
    harmless)."""
    from kernel import swarm_plus

    p = _main(f)
    v = swarm_plus.view(p, "24h")
    items = [str(s.get("item") or s.get("lane")) for s in v["stuck"]][:5] or [str(r["key"]) for r in v["lanes"][:1]]
    if not items:
        raise NotPressed("nothing", "an item on a project's Swarm")
    return p, {"action": "snooze", "items": items, "hours": 24}


SWARM: dict[str, Callable[[Any], Found]] = {
    "set_swarm_rule": rule_new, "remove_swarm_rule": rule_kept, "swarm_batch": snooze_needs,
}
