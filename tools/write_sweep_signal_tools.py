"""The write sweep's resolvers for signals collected by themselves (tools/write_sweep.py, FR-SWP1; FR-SIG1-AC-11,
AC-12, AC-15, AC-16): a webhook source collected on the main project, a find said not to be where users talk, the
source bound to a second project, the main project's Telegram feedback chat and a doorbell for its website form, and
the webhook source removed. Each reads the record its operation acts on; with none it raises NotPressed("nothing").
A secret is named by its variable only, never set.
"""

from __future__ import annotations

import os
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_areas import _main
from write_sweep_args import NotPressed, _projects

Found = tuple[Any, dict[str, Any]]
HOOK = "sweep-tracker"


def _active(f: Any, hook: str | None = None) -> dict[str, Any]:
    from kernel import hooks

    rows = [s for s in hooks.sources(f) if s.get("state") == "active" and (hook is None or s["id"] == hook)]
    if not rows:
        raise NotPressed("nothing", "a webhook source")
    return rows[0]


def hook_source_new(f: Any) -> Found:
    p = _main(f)
    return None, {"id": HOOK, "scheme": "standard", "secret_env": "SWEEP_TRACKER_SECRET", "becomes": "project_signal",
                  "bind": [p.pid]}


def hook_source_bound(f: Any) -> Found:
    src = _active(f, HOOK)
    others = [p.pid for p in _projects(f) if p.pid not in (src.get("projects") or [])]
    if not others:
        raise NotPressed("nothing", "a second project to bind the webhook source to")
    return None, {"hook": src["id"], "projects": [*(src.get("projects") or []), others[0]]}


def hook_source_gone(f: Any) -> Found:
    return None, {"hook": _active(f, HOOK)["id"]}


def feedback_chat(f: Any) -> Found:
    return _main(f), {"chat_id": "-1009876543210"}


def doorbell(f: Any) -> Found:
    p = _main(f)
    return p, {"id": f"{p.pid[:28]}-form", "scheme": "standard", "secret_env": "SWEEP_FORM_SECRET"}


def find_not_here(f: Any) -> Found:
    from kernel import signal_found as sf
    from kernel import signal_view

    for p in signal_view.products(f):
        found = [x for x in sf.detect(f, p)["finds"] if x["state"] == "found"]
        if found:
            return p, {"source": found[0]["key"], "reason": "not where its users talk, said by the write sweep"}
    raise NotPressed("nothing", "a place found where users may talk, not collected")


SIGNAL_TOOLS = {"add_hook_source": hook_source_new, "bind_hook_source": hook_source_bound,
                "dismiss_signal_find": find_not_here, "remove_hook_source": hook_source_gone,
                "set_feedback_chat": feedback_chat, "add_signal_doorbell": doorbell}

__all__ = ["SIGNAL_TOOLS"]
