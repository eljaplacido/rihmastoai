"""The slow read models measured in the background when the cockpit starts (FR-PRF1).

On a real home of sixteen projects the first open of the scorecard, the suggested fixes, Context health and Agent
operations measured every area of every project while the page waited (15 to 70 seconds). When the cockpit
starts, one background thread measures them once, in the order the pages need them, and keeps the answers
(kernel/kept_answers.py): a page opened meanwhile waits for the same measure, never starts a second one. What it
kept is written to the home's ``_cockpit/kept.json`` (cockpit/kept_snapshot.py) and read back at the next start,
so the first page after a restart is served at once, saying when it was measured, while everything is measured
again. Every answer says when it was measured. ``RIHMA_NO_WARM=1`` turns it off.

After a restart the pages are served the snapshot's answers, so measuring them again is background work and gives
way to the pages (SW-perf-1, SW-perf-2): one project at a time (``REFRESH_WORKERS``), and never starting the next
while a page is being served (``Pages``, counted by the server around each API request), so a page's request does
not share the processor with four projects' packs being built.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from typing import Any

from cockpit import kept_snapshot


WORKERS = 4      # projects measured side by side: most of the time is spent waiting on git and the disk
REFRESH_WORKERS = 1    # after a restart the pages are served the snapshot: measuring again is background work
GIVE_WAY_S = 20.0      # the longest the next project waits for the pages being served (it never starves)


class Pages:
    """How many page requests the cockpit is serving now; the background measure waits for none before it starts
    its next project. One per server, never shared between servers."""

    def __init__(self) -> None:
        self._n = 0
        self._lock = threading.Lock()
        self._idle = threading.Event()
        self._idle.set()

    @contextmanager
    def serving(self) -> Iterator[None]:
        with self._lock:
            self._n += 1
            self._idle.clear()
        try:
            yield
        finally:
            with self._lock:
                self._n -= 1
                if self._n == 0:
                    self._idle.set()

    def give_way(self, most: float = GIVE_WAY_S) -> bool:
        """Wait until no page is being served (at most ``most`` seconds); whether none is."""
        return self._idle.wait(most)


def serving(server: Any) -> Any:
    """Around one API request: counted on the server's Pages, when it has one."""
    pages = getattr(server, "pages", None)
    return pages.serving() if isinstance(pages, Pages) else nullcontext()


def _each(factory: Any, one: Callable[[Any], Any], pages: Pages | None = None, workers: int = WORKERS) -> None:
    """``one(project)`` for every project, ``workers`` side by side, each giving way to the pages first."""
    projects = [p for p in factory.projects() if not p.pid.startswith("_")]

    def gently(project: Any) -> Any:
        if pages is not None:
            pages.give_way()
        return one(project)

    with ThreadPoolExecutor(workers, thread_name_prefix="rihmasto-warm") as pool:
        list(pool.map(gently, projects))


def steps(factory: Any, fresh: bool = False, pages: Pages | None = None) -> list[tuple[str, Callable[[], Any]]]:
    """What is measured, in order: the sync alerts every page reads, the scorecard (every area on every project,
    and where each project lives), the fixes, then every project's context packs and their audit. ``fresh``
    measures what was read back from a snapshot again (meanwhile the pages are served the snapshot's answers), one
    project at a time, giving way to the pages being served (``pages``)."""
    from kernel import agent_drift, context_audit, data_stores, fixes_hub, scorecard

    def each(one: Callable[[Any], Any]) -> None:     # a first measure never waits: the pages wait for it
        _each(factory, one, pages if fresh else None, REFRESH_WORKERS if fresh else WORKERS)

    def cards() -> Any:
        each(lambda p: scorecard.recent(factory, project=p.pid, fresh=fresh))
        return scorecard.recent(factory)

    def packs() -> Any:
        each(lambda p: context_audit.audit(factory, p.pid, commands=False, fresh=fresh))
        return context_audit.audit(factory, commands=False)

    def alerts() -> Any:
        each(lambda p: agent_drift.investigate_sync(factory, p, fresh=fresh))

    order = [("sync alerts", alerts), ("scorecard", cards),
             ("suggested fixes", lambda: fixes_hub.kept(factory, fresh=fresh)), ("context health", packs),
             ("data stores", lambda: data_stores.stores(factory))]     # Connections and Data count them
    # After a restart the others are served from the snapshot meanwhile; the packs Agent operations reads are not
    # in it (their text is never written down), so they are built first.
    return [order[3], *order[:3], order[4]] if fresh else order


def run(factory: Any, say: Callable[[str], None] | None = None, fresh: bool = False,
        pages: Pages | None = None) -> dict[str, float]:
    """Measure every step once; each step's seconds (a step that fails is said and the next one runs)."""
    took: dict[str, float] = {}
    for name, step in steps(factory, fresh, pages):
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


def warm(factory: Any, say: Callable[[str], None], *, rounds: int | None = None, pages: Pages | None = None,
         loaded: int | None = None) -> None:
    """Read back the last snapshot (served at once, saying when it was measured; ``loaded``: already read back, how
    many), measure everything, write the snapshot, then write it again every ``SAVE_EVERY_S`` seconds (``rounds``
    times; forever when None)."""
    loaded = kept_snapshot.load(factory) if loaded is None else loaded
    if loaded:
        say(f"{loaded} kept read models read back; measuring them again in the background")
    run(factory, say, fresh=bool(loaded), pages=pages)
    _save(factory, say)
    n = 0
    while rounds is None or n < rounds:
        time.sleep(SAVE_EVERY_S)
        _save(factory, say)
        n += 1


def start(factory: Any, *, quiet: bool = False, pages: Pages | None = None) -> threading.Thread | None:
    """Start the background measure, unless RIHMA_NO_WARM is set; it gives way to the pages ``pages`` counts."""
    if os.environ.get("RIHMA_NO_WARM"):
        return None

    def say(text: str) -> None:
        if not quiet:
            print(text, file=sys.stderr, flush=True)

    # read back before the first page is served: a page asked meanwhile would measure what the snapshot holds
    loaded = kept_snapshot.load(factory)
    thread = threading.Thread(target=warm, args=(factory, say), kwargs={"pages": pages, "loaded": loaded},
                              name="rihmasto-warm", daemon=True)
    thread.start()
    return thread


__all__ = ["REFRESH_WORKERS", "SAVE_EVERY_S", "WORKERS", "Pages", "run", "serving", "start", "steps", "warm"]
