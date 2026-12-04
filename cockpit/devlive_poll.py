"""The background read of development on machines whose reading is on (FR-DEV3).

Every ``POLL_S`` seconds, each registered ssh machine a person turned reading on for, whose last pull is older than
``POLL_S``, is read once (kernel/devlive_remote.py ``pull``), one machine at a time, after giving way to the pages
being served (cockpit/warm.py). A machine that did not answer a moment ago is not tried again (machine_ssh's memo).
A read records nothing. ``RIHMA_NO_DEVPULL=1`` turns it off; with no machine read, nothing runs.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from typing import Any

POLL_S = 300
FIRST_S = 30


def due(factory: Any, now: float | None = None) -> list[str]:
    """The machines to read now: ssh, reading on, last pull older than ``POLL_S``."""
    from kernel import devlive_reading, devlive_remote, machines

    ts = time.time() if now is None else now
    out = []
    for name, row in sorted(devlive_reading.every(factory).items()):
        m = machines.get(factory, name)
        last = devlive_remote.last_pull(factory, name) or {}
        if row.get("on") and m is not None and m.get("reach") == "ssh" and ts - float(last.get("epoch") or 0) >= POLL_S:
            out.append(name)
    return out


def once(factory: Any, pages: Any = None) -> list[dict[str, Any]]:
    """One round: each machine due, one at a time, giving way to pages first."""
    from kernel import devlive_remote

    done = []
    for name in due(factory):
        if pages is not None:
            pages.give_way()
        try:
            done.append(devlive_remote.pull(factory, name))
        except (OSError, ValueError, RuntimeError) as exc:   # one machine's failure never stops the round
            sys.stderr.write(f"devlive: {name}: {type(exc).__name__}\n")
    return done


def start(factory: Any, pages: Any = None) -> threading.Thread | None:
    """The background reader, unless ``RIHMA_NO_DEVPULL`` is set."""
    if os.environ.get("RIHMA_NO_DEVPULL"):
        return None

    def loop() -> None:
        time.sleep(FIRST_S)
        while True:
            once(factory, pages)
            time.sleep(POLL_S)

    thread = threading.Thread(target=loop, name="devlive-poll", daemon=True)
    thread.start()
    return thread


__all__ = ["POLL_S", "due", "once", "start"]
