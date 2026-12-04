"""The cockpit's routes for the address others use to open it (kernel/cockpit_address.py, FR-RMT1).

- ``GET /api/reach/address``: where links made now point and why, and the walkthrough's steps from the real state
  (kernel/cockpit_address_steps.py);
- ``POST /api/reach/address``: save (or, with an empty ``url``, remove) the address others use; https and an origin
  only; signed by the developer or IT working alone, IT in a team; in the factory's ledger;
- ``POST /api/reach/address/test``: fetch ``<address>/`` once from this server and say what answered, following no
  redirect; it records nothing, and holds no write lock while it waits. Anyone may test the saved address; another
  one is tested only by those who may save it (the developer or IT working alone, IT in a team), so the Test is no
  probe of the host's network for every member.
"""

from __future__ import annotations

from typing import Any

from kernel import cockpit_address as address
from kernel import cockpit_address_steps as walk
from kernel.learn import FACTORY_PID

ROUTES = [
    ("GET", r"/api/reach/address", "get_reach_address"),
    ("POST", r"/api/reach/address", "post_reach_address"),
    ("POST", r"/api/reach/address/test", "post_reach_address_test"),
]
UNLOCKED = {"post_reach_address_test"}      # one outbound request, nothing recorded
Reply = tuple[int, dict[str, Any]]


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value.strip()


class ReachAddressRoutes:
    """Mixed into the cockpit's Api: it has ``server``, ``factory``, ``_who`` and ``request_origin``."""

    factory: Any
    server: Any
    request_origin: str

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_reach_address(self, **_: Any) -> Reply:
        return 200, walk.steps(self.factory, getattr(self.server, "public_origin", None),
                               getattr(self, "request_origin", "") or None, self.server.port)

    def post_reach_address(self, body: dict[str, Any], **_: Any) -> Reply:
        person, persona = self._who(body, FACTORY_PID)
        out = address.set_address(self.factory, _text(body, "url", 300), person=person, persona=persona,
                                  reason=_text(body, "reason", 300))
        return 200, {**out, **walk.steps(self.factory, getattr(self.server, "public_origin", None),
                                         getattr(self, "request_origin", "") or None, self.server.port)}

    def post_reach_address_test(self, body: dict[str, Any], **_: Any) -> Reply:
        saved = address.stored(self.factory) or getattr(self.server, "public_origin", None)
        url = _text(body, "url", 300) or saved
        if not url:
            raise ValueError("there is no address to test yet: save the HTTPS front's address first")
        if url.rstrip("/").lower() != str(saved or "").rstrip("/").lower():   # another address: only who may save one
            person, persona = self._who(body, FACTORY_PID)
            address.check_who(self.factory, person, persona)
        return 200, walk.test(url, opener=getattr(self.server, "address_opener", None))   # a test's stand-in
