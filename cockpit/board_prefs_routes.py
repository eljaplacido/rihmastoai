"""The Board's lane choices, kept per person on the server (FR-OBD1-AC-4), mixed into the status routes.

- ``GET /api/board/prefs?scope=<pid>&person=``: the person's choices on one project's Board (group, folded lanes,
  "+N more" per cell, open Done cells, compact, old plans shown), or the defaults; with no scope, the projects the
  person kept choices for;
- ``PUT /api/board/prefs`` ``{scope, person, persona, prefs | reset}``: the given choices merged into the person's
  (``reset`` drops them for the project), signed by a named person.

Kept as a layout is, in the cockpit's own folder (``_cockpit/board_prefs/<sha256(person)[:20]>.json``), never in a
ledger: a lane folded is a person's view, not a record of the project. With access enforced, the verified identity is
the person. The browser keeps only a copy to draw from while offline.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from kernel.store import read_json, write_json

ROUTES = [("GET", r"/api/board/prefs", "get_board_prefs"), ("PUT", r"/api/board/prefs", "put_board_prefs")]
KEYS = 200
KEY_LEN = 120
MORE = (6, 3000)
_PID = re.compile(r"[a-z0-9][a-z0-9-]{0,80}\Z")
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _keys(raw: Any, what: str) -> list[str]:
    if not isinstance(raw, list) or len(raw) > KEYS or not all(isinstance(k, str) and len(k) <= KEY_LEN for k in raw):
        raise _error(400, f"{what} is a list of at most {KEYS} lane keys of at most {KEY_LEN} characters")
    return list(dict.fromkeys(raw))


def _more(raw: Any) -> dict[str, int]:
    ok = isinstance(raw, dict) and len(raw) <= KEYS and all(
        isinstance(k, str) and len(k) <= KEY_LEN and isinstance(v, int) and not isinstance(v, bool)
        and MORE[0] <= v <= MORE[1] for k, v in raw.items())
    if not ok:
        raise _error(400, f"more is a map of at most {KEYS} cells to a number of cards from {MORE[0]} to {MORE[1]}")
    return dict(raw)


def check(prefs: Any) -> dict[str, Any]:
    """The choices, checked: a group the Board knows, bounded lists and numbers, plain booleans."""
    from kernel.organic_board import GROUPS

    if not isinstance(prefs, dict):
        raise _error(400, "prefs is an object")
    out: dict[str, Any] = {}
    if "by" in prefs:
        if prefs["by"] not in GROUPS:
            raise _error(400, f"by is one of {', '.join(GROUPS)}")
        out["by"] = prefs["by"]
    for key in ("folded", "open"):
        if key in prefs:
            out[key] = _keys(prefs[key], key)
    if "more" in prefs:
        out["more"] = _more(prefs["more"])
    if "compact" in prefs:
        if prefs["compact"] not in (True, False, None):
            raise _error(400, "compact is true, false or null (as the Board's size says)")
        out["compact"] = prefs["compact"]
    if "old" in prefs:
        if not isinstance(prefs["old"], bool):
            raise _error(400, "old is true or false")
        out["old"] = prefs["old"]
    unknown = set(prefs) - {"by", "folded", "open", "more", "compact", "old"}
    if unknown:
        raise _error(400, f"unknown choices: {', '.join(sorted(unknown))}")
    return out


class BoardPrefsRoutes:
    """Mixed into the status routes (and so into the cockpit's Api): it has ``server``, ``access``, ``identity``,
    ``_sign``, ``_stamp`` and ``_project``."""

    def _board_prefs_path(self, person: str) -> Path:
        key = hashlib.sha256(person.strip().encode("utf-8")).hexdigest()[:20]
        return Path(self.server.layouts_dir).parent / "board_prefs" / f"{key}.json"  # type: ignore[attr-defined]

    def _board_scope(self, raw: Any) -> str:
        scope = str(raw or "")
        if not _PID.match(scope):
            raise _error(400, "scope is a project id")
        self._project(scope)  # type: ignore[attr-defined]
        return scope

    def get_board_prefs(self, query: dict[str, Any], **_: Any) -> Reply:
        verified = self.access.enforced and self.identity is not None  # type: ignore[attr-defined]
        person = self.identity.name if verified else str(query.get("person") or "")  # type: ignore[attr-defined]
        saved = read_json(self._board_prefs_path(person)) if person.strip() else None
        scopes = ((saved or {}).get("scopes") or {}) if isinstance(saved, dict) else {}
        if not query.get("scope"):     # no project named: which projects the person kept choices for
            return 200, {"scope": None, "scopes": sorted(scopes), "person": person or None,
                         "where": "kept per person on the server, outside every ledger"}
        scope = self._board_scope(query.get("scope"))
        mine = scopes.get(scope)
        return 200, {"scope": scope, "prefs": mine if isinstance(mine, dict) else {}, "saved": isinstance(mine, dict),
                     "person": person or None, "where": "kept per person on the server, outside every ledger"}

    def put_board_prefs(self, body: dict[str, Any], **_: Any) -> Reply:
        from cockpit.server import _require_person, _text

        scope = self._board_scope(body.get("scope"))
        sign = self._sign  # type: ignore[attr-defined]
        person, persona = sign(_text(body, "person", limit=200), _text(body, "persona", limit=64), scope)
        _require_person(person, persona)
        path = self._board_prefs_path(person)
        saved = read_json(path)
        scopes = dict((saved or {}).get("scopes") or {}) if isinstance(saved, dict) else {}
        if body.get("reset") is True:
            scopes.pop(scope, None)
            mine: dict[str, Any] = {}
        else:
            mine = dict(scopes.get(scope) or {}) | check(body.get("prefs"))
            scopes[scope] = mine
        write_json(path, {"person": person, "saved": self._stamp(), "scopes": scopes})  # type: ignore[attr-defined]
        return 200, {"scope": scope, "prefs": mine, "saved": body.get("reset") is not True, "person": person,
                     "where": "kept per person on the server, outside every ledger"}


__all__ = ["ROUTES", "BoardPrefsRoutes", "check"]
