"""The cockpit's routes for what a scan proposes (FR-OBD1-AC-3, kernel/scan_proposals.py), mixed into the status routes.

- ``GET /api/projects/{pid}/scan/proposals``: the sheet: the latest scan's cards nobody accepted or dismissed yet,
  grouped by source, its missing items, and whether the project's own records show without acceptance (platform
  default or the project's own setting). Reading writes nothing.
- ``POST /api/projects/{pid}/scan/proposals`` ``{accept: [ids] | "all", dismiss: [ids], dismiss_source: [keys],
  reason, auto_own}``: signed, recorded as ``scan_proposals_decided``.
- ``POST /api/projects/{pid}/scan/proposals/restore`` ``{ids, sources}``: dismissed cards back as proposals, signed.
"""

from __future__ import annotations

from typing import Any

from kernel import scan_proposals
from kernel.canon import DecisionRefused

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
ROUTES = [
    ("GET", rf"/api/projects/{PID}/scan/proposals", "get_scan_proposals"),
    ("POST", rf"/api/projects/{PID}/scan/proposals", "post_scan_proposals"),
    ("POST", rf"/api/projects/{PID}/scan/proposals/restore", "post_scan_proposals_restore"),
]
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


class ScanProposalsRoutes:
    """Mixed into the status routes: it has ``_project`` and ``_status_signer``."""

    def get_scan_proposals(self, pid: str, **_: object) -> Reply:
        return 200, scan_proposals.sheet(self._project(pid))  # type: ignore[attr-defined]

    def post_scan_proposals(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._status_signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 200, scan_proposals.decide(project, accept=body.get("accept"), dismiss=body.get("dismiss"),
                                              dismiss_source=body.get("dismiss_source"),
                                              reason=str(body.get("reason") or ""), auto=body.get("auto_own"),
                                              person=person, persona=persona)
        except DecisionRefused as exc:
            raise _error(403, f"refused: {exc}") from None
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def post_scan_proposals_restore(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._status_signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 200, scan_proposals.restore(project, body.get("ids"), sources=body.get("sources"), person=person,
                                               persona=persona)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
        except ValueError as exc:
            raise _error(400, str(exc)) from None


__all__ = ["ROUTES", "ScanProposalsRoutes"]
