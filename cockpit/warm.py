"""The slow read models measured in the background when the cockpit starts (FR-PRF1).

On a real home of sixteen projects the first open of the scorecard, the suggested fixes, Context health and Agent
operations measured every area of every project while the page waited (15 to 70 seconds). When the cockpit
starts, one background thread measures them once, in the order the pages need them, and keeps the answers
(kernel/kept_answers.py): a page opened meanwhile waits for the same measure, never starts a second one. What it
kept is written to the home's ``_cockpit/kept.json`` (cockpit/kept_snapshot.py) and read back at the next start,
so the first page after a restart is served at once, saying when it was measured, while everything is measured
again. Every answer says when it was measured. ``RIHMA_NO_WARM=1`` turns it off.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from cockpit import kept_snapshot


WORKERS = 4      # projects measured side by side: most of the time is spent waiting on git and the disk


def _each(factory: Any, one: Callable[[Any], Any]) -> None:
    """``one(project)`` for every project, a few side by side."""
    projects = [p for p in factory.projects() if not p.pid.startswith("_")]
    with ThreadPoolExecutor(WORKERS, thread_name_prefix="rihmasto-warm") as pool:
        list(pool.map(one, projects))


def steps(factory: Any, fresh: bool = False) -> list[tuple[str, Callable[[], Any]]]:
    """What is measured, in order: the sync alerts every page reads, the scorecard (every area on every project,
    and where each project lives), the fixes, then every project's context packs and their audit. ``fresh``
    measures what was read back from a snapshot again (meanwhile the pages are served the snapshot's answers)."""
    from kernel import agent_drift, context_audit, fixes_hub, scorecard

    def cards() -> Any:
        _each(factory, lambda p: scorecard.recent(factory, project=p.pid, fresh=fresh))
        return scorecard.recent(factory)

    def packs() -> Any:
        _each(factory, lambda p: context_audit.audit(factory, p.pid, commands=False, fresh=fresh))
        return context_audit.audit(factory, commands=False)

    def alerts() -> Any:
        _each(factory, lambda p: agent_drift.investigate_sync(factory, p, fresh=fresh))

    order = [("sync alerts", alerts), ("scorecard", cards),
             ("suggested fixes", lambda: fixes_hub.kept(factory, fresh=fresh)), ("context health", packs)]
    # After a restart the others are served from the snapshot meanwhile; the packs Agent operations reads are not
    # in it (their text is never written down), so they are built first.
    return order[-1:] + order[:-1] if fresh else order


def run(factory: Any, say: Callable[[str], None] | None = None, fresh: bool = False) -> dict[str, float]:
    """Measure every step once; each step's seconds (a step that fails is said and the next one runs)."""
    took: dict[str, float] = {}
    for name, step in steps(factory, fresh):
        started = time.monotonic()
        try:
            step()
        except Exception as exc:   # noqa: BLE001 - a page measures it again when opened; nothing is lost
            if say:
                say(f"warming {name} failed ({type(exc).__name__}); its page measures it when opened")
        took[name] = round(time.monotonic() - started, 1)
    if say:
        say("read models ready: " + ", ".join(f"{k} {v} s" for k, v in took.items()))
    return took


SAVE_EVERY_S = 600


def _save(factory: Any, say: Callable[[str], None]) -> None:
    try:
        kept_snapshot.save(factory)
    except OSError as exc:      # a full disk or a locked file: the answers stay kept in memory
        say(f"the kept read models could not be written ({exc})")


def warm(factory: Any, say: Callable[[str], None], *, rounds: int | None = None) -> None:
    """Read back the last snapshot (served at once, saying when it was measured), measure everything, write the
    snapshot, then write it again every ``SAVE_EVERY_S`` seconds (``rounds`` times; forever when None)."""
    loaded = kept_snapshot.load(factory)
    if loaded:
        say(f"{loaded} kept read models read back; measuring them again in the background")
    run(factory, say, fresh=bool(loaded))
    _save(factory, say)
    n = 0
    while rounds is None or n < rounds:
        time.sleep(SAVE_EVERY_S)
        _save(factory, say)
        n += 1


def start(factory: Any, *, quiet: bool = False) -> threading.Thread | None:
    """Start the background measure, unless RIHMA_NO_WARM is set."""
    if os.environ.get("RIHMA_NO_WARM"):
        return None

    def say(text: str) -> None:
        if not quiet:
            print(text, file=sys.stderr, flush=True)

    thread = threading.Thread(target=warm, args=(factory, say), name="rihmasto-warm", daemon=True)
    thread.start()
    return thread


__all__ = ["SAVE_EVERY_S", "run", "start", "steps", "warm"]
