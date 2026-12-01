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
- ``GET /api/models/list?preset=``: the preset endpoint's own list of models; the key is never echoed. With no
  preset named, the presets (a network GPU machine's address read from the machines list); nothing is called.
- ``PUT /api/models/presets/use`` ``{preset, roles?, models?}``: every role (or those named) on the preset, signed and
  checked as a whole (kernel/models_presets.py).
"""

from __future__ import annotations

from typing import Any

from kernel import handoff_state, models_presets, organic_board, project_scan, scorecard
from kernel import progress as kprogress
from kernel import status_area  # noqa: F401  (registers the status area's fixes, FR-STA1)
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
]
UNLOCKED = {"post_project_scan"}     # a scan reads many folders: it keeps its own records, outside the write lock
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def ms_presets() -> list[dict[str, Any]]:
    return list(PRESETS)


class StatusRoutes:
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
                     "handoffs": board["handoffs"], "scorecard": row,
                     "applies": status_area.applies(project)}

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
        return 200, organic_board.board(project, by, old=str(query.get("old") or "") in ("1", "true"))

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
            try:
                refresh()
            except (OSError, ValueError, RuntimeError):
                pass
        return 200, {"preset": out}


__all__ = ["ROUTES", "StatusRoutes", "UNLOCKED"]
