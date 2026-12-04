"""The cockpit's routes for Test connection wherever a connection is typed (FR-RCH2, FR-RCH3).

- ``POST /api/connections/test`` ``{value, kind?, place?, pid?, draft?{name, agents, os}, persona, person?}``: one
  read-only test of a typed value (kernel/conn_test.py); it records nothing and never waits for another write's lock;
- ``POST /api/projects/<pid>/connections/test-all`` ``{id?}``: one saved connection of the project by its id, or every
  one (4 at a time, 30 s), each value read from the records, never from the request;
- ``GET /api/projects/<pid>/connections``: the project's typed connections and each one's last kept test;
- ``GET /api/connections/places``: where connections are typed, each with its kinds, scope and savers.

A test needs any persona the person holds (``NEEDS`` HELD, cockpit/solo_routes_areas.py) and no named person; the
persona only narrows which addresses it may test (a private address only where it is saved, by who may save it).
A named person is checked as a write's signer is; under enforced access the persona must be held. A refusal is a
400 in plain words.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import conn_places, conn_test
from kernel.conn_policy import ConnRefused
from kernel.learn import FACTORY_PID
from kernel.people import PERSONAS

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
ROUTES = [
    ("POST", r"/api/connections/test", "post_conn_test"),
    ("POST", rf"/api/projects/{PID}/connections/test-all", "post_conn_test_all"),
    ("GET", rf"/api/projects/{PID}/connections", "get_conn_list"),
    ("GET", r"/api/connections/places", "get_conn_places"),
]
UNLOCKED = {"post_conn_test", "post_conn_test_all"}     # a test records nothing: it never waits for another write
Reply = tuple[int, dict[str, Any]]
_ID = re.compile(r"[A-Za-z0-9:._|/@-]{1,200}\Z")


def _short(body: dict[str, Any], key: str, limit: int) -> str | None:
    value = body.get(key)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value


def _draft(body: dict[str, Any]) -> dict[str, Any] | None:
    d = body.get("draft")
    if not isinstance(d, dict):
        return None
    agents = d.get("agents")
    return {"name": str(d.get("name") or "")[:41].strip().lower(), "os": str(d.get("os") or "unknown")[:12],
            "agents": agents[:12] if isinstance(agents, list) else str(agents or "")[:200]}


class ConnTestRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``access``, ``identity``, ``_sign`` and ``_project``."""

    factory: Any
    access: Any
    identity: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _sign(self, person: str, persona: str, pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _tester(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:
        """(the persona the policy uses, the key of the rate limit): the person, else the identity, else local."""
        persona = body.get("persona")
        if persona not in PERSONAS:
            raise ValueError(f"persona must be one of {', '.join(PERSONAS)}")
        person = _short(body, "person", 200)
        if person:
            person, persona = self._sign(person, str(persona), pid or FACTORY_PID)
            return str(persona), "person:" + person
        if self.access.enforced:
            from cockpit.server import ApiError
            from kernel import solo as ksolo

            if persona not in ksolo.held(self.access, self.identity, pid):
                raise ApiError(403, f"refused: the {persona} persona is not yours here: test as one you hold")
        who = getattr(self.identity, "id", None)
        return str(persona), "identity:" + who if who else "local"

    def post_conn_test(self, body: dict[str, Any], **_: Any) -> Reply:
        pid = _short(body, "pid", 81)
        project = self._project(pid) if pid and pid != FACTORY_PID else None
        persona, key = self._tester(body, project.pid if project is not None else None)
        place = _short(body, "place", 40)
        if place is not None and place not in conn_places.PLACES:
            raise ValueError("place is one of " + ", ".join(conn_places.PLACES))
        kind = _short(body, "kind", 12) or "auto"
        if kind not in conn_test.KINDS:
            raise ValueError("kind is one of " + ", ".join(conn_test.KINDS))
        try:
            return 200, conn_test.test(self.factory, _short(body, "value", 2000) or "", kind=kind, place=place,
                                       project=project, persona=persona, draft=_draft(body), key=key)
        except ConnRefused as exc:
            raise ValueError(str(exc)) from None

    def post_conn_test_all(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        persona, key = self._tester(body, pid)
        only = _short(body, "id", 200)
        if only is not None and not _ID.match(only):
            raise ValueError("id is a saved connection's id, as the list gives it")
        try:
            return 200, conn_places.test_all(self.factory, project, persona=persona, key=key, only=only)
        except ConnRefused as exc:
            raise ValueError(str(exc)) from None
        except KeyError as exc:
            from cockpit.server import ApiError

            raise ApiError(404, str(exc.args[0] if exc.args else exc)) from None

    def get_conn_list(self, pid: str, **_: Any) -> Reply:
        project = self._project(pid)
        rows = conn_places.public(conn_places.project_connections(project))
        return 200, {"project": pid, "rows": rows,
                     "said": f"{len(rows)} typed connection(s) beside what Connections tests itself." if rows else
                     "No typed connection is saved for this project yet."}

    def get_conn_places(self, **_: Any) -> Reply:
        return 200, conn_places.describe(self.factory)
