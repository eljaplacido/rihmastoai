"""The cockpit's routes for a scan's live progress and the sources it proposes (FR-STA1-AC-23, AC-25).

- ``GET /api/projects/{pid}/scan/progress?since=<seq>``: the running (or last) scan's plan and steps since a cursor,
  as the project's "scan" job reports them (kernel/progress.py, registered by ``post_project_scan``); None when no
  scan ran since the cockpit started. Reading writes nothing.
- ``POST /api/projects/{pid}/scan/accept`` ``{keys: [...]}``: map the project's own sources the scan proposes, each
  by its key, with one signature (kernel/scan_proposals.py ``accept_sources``), ledgered as ``scan_accepted``.

Mixed into the status routes (cockpit/status_routes.py), so the server needs no line of its own.
"""

from __future__ import annotations

from typing import Any

from kernel import progress as kprogress
from kernel import scan_proposals
from kernel.canon import DecisionRefused

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"   # as the server's own (cockpit/server.py PID)
ROUTES = [
    ("GET", rf"/api/projects/{PID}/scan/progress", "get_scan_progress"),
    ("POST", rf"/api/projects/{PID}/scan/accept", "post_scan_accept"),
]
Reply = tuple[int, dict[str, Any]]


def _cursor(query: dict[str, Any]) -> int:
    raw = str(query.get("since") or "0").strip()
    return int(raw) if raw.isdigit() and len(raw) < 10 else 0


class ScanProgressRoutes:
    """Mixed into the cockpit's Api through StatusRoutes: it has ``_project`` and ``_status_signer``."""

    def get_scan_progress(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        rep = kprogress.live(kprogress.key_for(project, "scan"))
        return 200, {"progress": rep.since(_cursor(query)) if rep is not None else None}

    def post_scan_accept(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from cockpit import server

        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._status_signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 200, scan_proposals.accept_sources(project, body.get("keys"), person=person, persona=persona)
        except (DecisionRefused, PermissionError) as exc:
            raise server.ApiError(403, f"refused: {exc}") from None
        except KeyError as exc:
            raise server.ApiError(404, str(exc.args[0] if exc.args else exc)) from None
        except ValueError as exc:
            raise server.ApiError(400, str(exc)) from None


__all__ = ["ROUTES", "ScanProgressRoutes"]
