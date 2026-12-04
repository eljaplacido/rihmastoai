"""The cockpit's routes for Gnomon's latest release and the reach of a change for all projects (FR-TM3-AC-9, AC-10).

- ``GET /api/gnomon/latest``: the latest Gnomon release as last read (kernel/gnomon_latest.py), the Gnomon installed
  here, how they compare and the projects whose recorded runs used an older one. The releases are read again when the
  kept value is a day old or was never read (offline: not measured, tried again after an hour);
- ``POST /api/gnomon/latest/check``: Check now, reading Gnomon's releases again (``git ls-remote --tags``). It keeps the
  answer in the home and records nothing in a ledger: a public tag is no decision. Offline says not measured;
- ``POST /api/scope/reach``: which projects a change of ``surface`` for all projects would reach and which keep their
  own (kernel/scope_reach.py). A preview: it writes nothing.

Neither POST takes a person: they read, as Test connection does.
"""

from __future__ import annotations

from typing import Any

from kernel import gnomon_latest, scope_reach

ROUTES = [
    ("GET", r"/api/gnomon/latest", "get_gnomon_latest"),
    ("POST", r"/api/gnomon/latest/check", "post_gnomon_latest_check"),
    ("POST", r"/api/scope/reach", "post_scope_reach"),
]
# Gnomon's --version and git ls-remote each take seconds: neither holds the write lock.
UNLOCKED = {"get_gnomon_latest", "post_gnomon_latest_check"}
Reply = tuple[int, dict[str, Any]]


class ScopeReachRoutes:
    """Mixed into the cockpit's Api: it has ``factory``."""

    factory: Any

    def get_gnomon_latest(self, **_: object) -> Reply:
        got = gnomon_latest.latest(self.factory, refresh=True)    # a day old or never read: read again now
        return 200, gnomon_latest.standing(self.factory, got)

    def post_gnomon_latest_check(self, body: dict[str, Any], **_: object) -> Reply:
        return 200, gnomon_latest.standing(self.factory, gnomon_latest.check(self.factory))

    def post_scope_reach(self, body: dict[str, Any], **_: object) -> Reply:
        surface = body.get("surface")
        if not isinstance(surface, str) or surface not in scope_reach.SURFACES:
            raise ValueError(f"surface is one of {', '.join(scope_reach.SURFACES)}")
        value = body.get("value")
        if value is not None and (not isinstance(value, str) or len(value) > 200):
            raise ValueError("value is text of at most 200 characters (the value to preview)")
        return 200, scope_reach.reach(self.factory, surface, value)
