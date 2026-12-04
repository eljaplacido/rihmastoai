"""The cockpit's routes for a project's status, its organic board, its hand-offs and the model presets (FR-STA1).

- ``GET /api/projects/{pid}/status``: the latest scan without its cards (where the work happens per folder, the
  project's own work structures, deploy targets, what is missing with how to get it, how fresh), the board's
  counts, the hand-offs and the status area's scorecard row. Reading writes nothing.
- ``POST /api/projects/{pid}/scan``: scan the project (kernel/project_scan.py), signed; its progress is live under
  the project's "scan" job. Nothing is written into the project's folders.
- ``GET /api/projects/{pid}/board/organic?by=part|owner|epic|source|none&old=1``: the organic board
  (kernel/organic_board.py); ``old=1`` shows the cards that may be an old plan too.
- ``POST /api/projects/{pid}/handoffs/link`` ``{handoff, message}``: a person says which reply answered a
  hand-off (kernel/handoff_state.py), signed.
- ``GET /api/projects/{pid}/board/organic?part=<label>``: the Board narrowed to one part (kernel/organic_board_part.py).
- ``POST /api/projects/{pid}/board/organic/move`` ``{card, to}`` and ``.../unmove`` ``{card}``: a card moved in one
  click, or its move taken back (kernel/board_moves.py), signed (FR-OBD1-AC-2).
- ``GET`` and ``PUT /api/projects/{pid}/board/hooks``: whether a starting session reads the Board and an ending one
  rescans it (kernel/board_hooks.py), the PUT signed (FR-OBD1-AC-8). The scan's proposals
  (cockpit/scan_proposals_routes.py), a person's lane choices (cockpit/board_prefs_routes.py), and a scan's live
  progress and the sources it proposes (cockpit/scan_progress_routes.py) are mixed in here.
- ``GET /api/projects/{pid}/board/since?hours=24|168``: the cards new, moved and done since yesterday or this week,
  and each card's badge (kernel/scan_history.py, FR-STA1-AC-17). The status also says readiness, the sources the
  scan proposes and every gap with its starter (``status_more``).
- ``GET /api/models/list?preset=``: the preset endpoint's own list of models; the key is never echoed. With no
  preset named, the presets (a network GPU machine's address read from the machines list); nothing is called.
- ``PUT /api/models/presets/use`` ``{preset, roles?, models?}``: every role (or those named) on the preset, signed and
  checked as a whole (kernel/models_presets.py).
"""

from __future__ import annotations

import contextlib
from typing import Any

from cockpit.board_prefs_routes import ROUTES as BOARD_PREFS_ROUTES
from cockpit.board_prefs_routes import BoardPrefsRoutes
from cockpit.scan_progress_routes import ROUTES as SCAN_PROGRESS_ROUTES
from cockpit.scan_progress_routes import ScanProgressRoutes
from cockpit.scan_proposals_routes import ROUTES as PROPOSAL_ROUTES
from cockpit.scan_proposals_routes import ScanProposalsRoutes
from kernel import (
    board_hooks,
    board_moves,
    handoff_state,
    models_presets,
    organic_board,
    project_scan,
    scorecard,
    status_area,  # noqa: F401  (registers the status area's fixes, FR-STA1)
)
from kernel import progress as kprogress
from kernel.canon import DecisionRefused
from kernel.learn import FACTORY_PID
from kernel.models_setup import PRESETS, ModelsRefused

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"   # as the server's own (cockpit/server.py PID)
ROUTES = [
    ("GET", rf"/api/projects/{PID}/status", "get_project_status"),
    ("POST", rf"/api/projects/{PID}/scan", "post_project_scan"),
    ("GET", rf"/api/projects/{PID}/board/organic", "get_organic_board"),
    ("POST", rf"/api/projects/{PID}/handoffs/link", "post_handoff_link"),
    ("GET", r"/api/models/list", "get_models_list"),
    ("PUT", r"/api/models/presets/use", "put_models_preset"),
    ("POST", rf"/api/projects/{PID}/board/organic/move", "post_board_move"),   # FR-OBD1: the Board's own work
    ("POST", rf"/api/projects/{PID}/board/organic/unmove", "post_board_unmove"),
    ("GET", rf"/api/projects/{PID}/board/hooks", "get_board_hooks"),
    ("PUT", rf"/api/projects/{PID}/board/hooks", "put_board_hooks"),
    *PROPOSAL_ROUTES, *BOARD_PREFS_ROUTES, *SCAN_PROGRESS_ROUTES,
    ("GET", rf"/api/projects/{PID}/board/since", "get_board_since"),   # FR-STA1-AC-17: since yesterday, this week
]
UNLOCKED = {"post_project_scan"}     # a scan reads many folders: it keeps its own records, outside the write lock
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def status_more(project: Any) -> dict[str, Any]:
    """What the status card adds to the scan: readiness now vs should, the sources the scan proposes to accept, and
    every gap with its starter (kernel/project_readiness.py, kernel/scan_proposals.py, kernel/scan_missing.py)."""
    from kernel import project_readiness, scan_missing, scan_proposals

    doc = project_scan.latest(project)
    return {"readiness": project_readiness.readiness(project, doc), "proposals": scan_proposals.sources(project),
            "gaps": scan_missing.gaps(doc)}


def ms_presets() -> list[dict[str, Any]]:
    return list(PRESETS)


class StatusRoutes(ScanProposalsRoutes, BoardPrefsRoutes, ScanProgressRoutes):
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _status_signer(self, body: dict[str, Any], pid: str) -> tuple[str, str]:
        from cockpit import server

        person, persona = self._who(body, pid)  # type: ignore[attr-defined]
        server._require_person(person, persona)
        return person, persona

    def get_project_status(self, pid: str, **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        summary = project_scan.summary(project)
        board = organic_board.board(project)
        try:
            row = scorecard.grid(self.factory, area="status", project=pid)
        except KeyError:
            row = None
        return 200, {"project": pid, "scan": summary, "counts": board.get("counts") or {},
                     "groups": organic_board.groups(board.get("cards") or [], "part"),
                     "handoffs": board["handoffs"], "prs": board.get("prs"), "scorecard": row,
                     "applies": status_area.applies(project),
                     "no_folder": status_area.no_folder(project),   # never scanned and no folder here (SW-board-3)
                     **status_more(project)}   # readiness, the sources proposed, gaps with starters (STA1-AC-15..25)

    def get_board_since(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        """New, moved and done cards since yesterday (``?hours=24``) or this week (``168``); reading only."""
        from kernel import scan_history

        project = self._project(pid)  # type: ignore[attr-defined]
        raw = str(query.get("hours") or "24").strip()
        out = scan_history.since(project, int(raw) if raw.isdigit() and len(raw) < 5 else 24)
        return 200, out | {"badges": scan_history.badges(out)}

    def post_project_scan(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._status_signer(body, pid)
        rep = kprogress.register(kprogress.key_for(project, "scan"),
                                 kprogress.Reporter("scan", f"Scanning {project.meta.get('title') or pid}"))
        try:
            return 200, project_scan.scan(project, person=person, persona=persona, progress=rep)
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def get_organic_board(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        by = str(query.get("by") or "").strip() or None
        old = str(query.get("old") or "") in ("1", "true")
        part = str(query.get("part") or "").strip()[:120]
        if part:   # one part's cards only (FR-OBD1-AC-5)
            from kernel import organic_board_part

            return 200, organic_board_part.for_part(project, part, old=old, by=by)
        return 200, organic_board.board(project, by, old=old)

    def _board_write(self, pid: str, body: dict[str, Any], run: Any) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._status_signer(body, pid)
        try:
            return 200, run(project, person, persona)
        except DecisionRefused as exc:
            raise _error(403, f"refused: {exc}") from None
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def post_board_move(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        card, to = str(body.get("card") or "").strip(), str(body.get("to") or "").strip()
        return self._board_write(pid, body, lambda p, who, as_: board_moves.move(p, card, to, person=who, persona=as_))

    def post_board_unmove(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        card = str(body.get("card") or "").strip()
        return self._board_write(pid, body, lambda p, who, as_: board_moves.undo(p, card, person=who, persona=as_))

    def get_board_hooks(self, pid: str, **_: object) -> Reply:
        from kernel.connect_items import records

        project = self._project(pid)  # type: ignore[attr-defined]
        live = [r for r in records(project, "ide_connected") if (r["event"].get("payload") or {}).get("live")]
        return 200, board_hooks.setting(project) | {"live_hooks": bool(live), "signer": board_hooks.signer(project)}

    def put_board_hooks(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        values = {k: body[k] for k in board_hooks.DEFAULTS if k in body}
        return self._board_write(pid, body, lambda p, who, as_: board_hooks.set_setting(p, values, person=who,
                                                                                         persona=as_))

    def post_handoff_link(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._status_signer(body, pid)
        try:
            return 200, handoff_state.link(project, str(body.get("handoff") or "").strip(),
                                           str(body.get("message") or "").strip(), person=person, persona=persona)
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def get_models_list(self, query: dict[str, Any], **_: object) -> Reply:
        """The preset's endpoint's models; with no preset named, the presets to choose from (nothing is called)."""
        pid = str(query.get("preset") or "").strip()
        if not pid:
            return 200, {"presets": [models_presets.preset(p["id"], self.factory) for p in ms_presets()],
                         "said": "name a preset (?preset=<id>) to list its endpoint's models"}
        try:
            return 200, models_presets.list_models(pid, self.factory)
        except ModelsRefused as exc:
            raise _error(400, str(exc)) from None

    def put_models_preset(self, body: dict[str, Any], **_: object) -> Reply:
        person, persona = self._status_signer(body, FACTORY_PID)
        models = body.get("models") if isinstance(body.get("models"), dict) else None
        if models is not None and not all(isinstance(k, str) and isinstance(v, str) for k, v in models.items()):
            raise _error(400, "models names a model id per role")
        try:
            out = models_presets.apply(self.factory, str(body.get("preset") or ""), person=person, persona=persona,
                                       roles=body.get("roles") or "all", models=models)
        except ModelsRefused as exc:
            raise _error(400, str(exc)) from None
        refresh = getattr(getattr(self.server, "shape_model", None), "refresh", None)  # type: ignore[attr-defined]
        if callable(refresh):
            with contextlib.suppress(OSError, ValueError, RuntimeError):
                refresh()
        return 200, {"preset": out}


__all__ = ["ROUTES", "StatusRoutes", "UNLOCKED"]
