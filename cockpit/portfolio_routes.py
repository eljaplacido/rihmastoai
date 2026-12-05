"""The cockpit's route for the portfolio matrix (kernel/portfolio.py, FR-PFL1).

- ``GET /api/portfolio?persona=``: every project the person may see, one row each, worst first: its 14 days of
  activity, the age of its last scan and whether it is stale, its open work and its status per area, with the
  projects the scan fix would scan. Kept a minute per home, persona and person; ``fresh=1`` reads it now. Reading
  writes nothing. Scanning the stale ones is POST /api/fixes/apply (``status.scan``), signed once.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from kernel import portfolio
from kernel.people import PERSONAS

ROUTES = [
    ("GET", r"/api/portfolio", "get_portfolio"),
]
Reply = tuple[int, dict[str, Any]]
KEEP_S = 60.0
_KEPT: dict[tuple[str, str, str], tuple[float, tuple[Any, ...], dict[str, Any]]] = {}
_LOCK = threading.Lock()


class PortfolioRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``access`` and ``identity``."""

    factory: Any
    access: Any
    identity: Any

    def _portfolio_visible(self) -> Callable[[str], bool] | None:
        """With access enforced, the projects the verified identity holds a persona on; else every project."""
        if not getattr(self.access, "enforced", False) or self.identity is None:
            return None
        from kernel import access as kaccess

        return lambda pid: bool(kaccess.personas(self.access, self.identity, pid))

    def get_portfolio(self, query: dict[str, Any] | None = None, **_: object) -> Reply:
        q = query or {}
        persona = str(q["persona"]) if q.get("persona") in PERSONAS else None
        who = str(getattr(self.identity, "id", "") or "") if getattr(self.access, "enforced", False) else ""
        key = (str(self.factory.home), persona or "", who)
        fresh = str(q.get("fresh") or "") in ("1", "true")
        mark = portfolio.mark(self.factory)     # a scan, a signed record or a new day reads it again at once
        with _LOCK:
            kept = _KEPT.get(key)
        if kept and not fresh and kept[1] == mark and time.monotonic() - kept[0] < KEEP_S:
            return 200, kept[2]
        doc = portfolio.rows(self.factory, persona, self._portfolio_visible())
        with _LOCK:
            if len(_KEPT) > 64:
                _KEPT.clear()
            _KEPT[key] = (time.monotonic(), mark, doc)
        return 200, doc


__all__ = ["PortfolioRoutes", "ROUTES"]
