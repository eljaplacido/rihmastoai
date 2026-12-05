"""Rihma asks first: hear from a project's users (FR-SIG1-AC-12).

A project whose users or testers should be heard (its kind, or what it runs: kernel/signal_found.py ``applies``),
that hears from none of them yet, and where Rihma found a place they talk that can be collected, gets one Start here
step: "Hear from its users", naming what was found and carrying Rihma's fix that collects it every morning
(kernel/signal_scorecard.py ``signals.collect.<kind>``, for this project only), so one confirmation does it.

The step stops by itself once the project hears from its users, or once a person said each such find is not where
its users talk (Not here, kernel/signal_find_dismiss.py). Reading only.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

VOICE_FAMILIES = ("people", "testers")


def _voice_finds(det: dict[str, Any]) -> list[dict[str, Any]]:
    return [f for f in det["finds"] if f["family"] in VOICE_FAMILIES and f["state"] == "found"
            and f["how"] == "connectable"]


def listen_step(project: Any, step: Callable[..., dict[str, Any]]) -> dict[str, Any] | None:
    """The step, or None when the project needs none (see the module's docstring)."""
    from kernel import signal_found as sf
    from kernel import signal_scorecard as sc
    from kernel.signal_view import _hears

    if project.pid.startswith("_") or project.meta.get("archived"):
        return None
    try:
        det = sf.detect(project.factory, project)
    except (OSError, ValueError, KeyError):
        return None
    if not any(det["applies"].get(f) for f in VOICE_FAMILIES) or _hears(det):
        return None
    finds = sorted(_voice_finds(det), key=lambda f: -(f.get("count") or 0))
    if not finds:
        return None
    first = finds[0]
    fix = next((x for x in sc.provide(project.factory, project) if x.id == f"signals.collect.{first['adapter']}"),
               None)
    said = f" ({first['said']})" if first.get("said") else ""
    why = f"Rihma found {first['label']}{said}; collect it, and it is read every morning"
    if fix is None:
        return step("listen", "Hear from its users", why, f"#/square?project={project.pid}", "signal_collect")
    one = fix.only([project.pid]).as_dict()
    return step("listen", "Hear from its users", why, f"#/square?project={project.pid}", "fixes_apply", fix=one,
                covers=one["id"])


__all__ = ["listen_step"]
