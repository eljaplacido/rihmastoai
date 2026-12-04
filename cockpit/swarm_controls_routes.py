"""The Swarm's controls over its lanes, and the governance that holds decisions (FR-SWM2, FR-QRM1, FR-PTH1, FR-DEO1).

- ``POST /api/projects/<pid>/swarm/pause`` ``{lane, reason?}``: pause a connected Claude Code session at its next tool
  call (kernel/agent_hold.py); ``POST .../swarm/unpause`` ``{lane}``: let it carry on (a running one is told so);
- ``POST /api/projects/<pid>/swarm/resume`` ``{lane, text}``: resume an ended session headless, as a console job
  (kernel/session_resume.py);
- ``GET /api/projects/<pid>/swarm/rerun?lane=&mark=``: what a re-run does, or why not; ``POST .../swarm/rerun``
  ``{lane, mark?}``: re-run it through the automation's or the check's own path (kernel/swarm_rerun.py);
- ``GET /api/projects/<pid>/swarm/setup?to=&session=``: the steps that make an agent hear a nudge (kernel/swarm_setup.py);
- ``GET /api/swarm/connect-all?project=``: every swarm fix as one plan, applied by ``POST /api/fixes/apply``;
- ``GET /api/projects/<pid>/cards/<id>/held?person=``: whether approving the card is held by the quorum, and why;
- ``GET /api/projects/<pid>/path-guard/enforced``: whether the path guard stops a connected session, per folder.

Every write needs a named person and a persona (the kernel says who may), and is on the project's ledger.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
CID = r"(?P<cid>[A-Z]{1,4}-\d{1,6})"
ROUTES = [
    ("POST", rf"/api/projects/{PID}/swarm/pause", "post_swarm_pause"),
    ("POST", rf"/api/projects/{PID}/swarm/unpause", "post_swarm_unpause"),
    ("POST", rf"/api/projects/{PID}/swarm/resume", "post_swarm_resume"),
    ("GET", rf"/api/projects/{PID}/swarm/rerun", "get_swarm_rerun"),
    ("POST", rf"/api/projects/{PID}/swarm/rerun", "post_swarm_rerun"),
    ("GET", rf"/api/projects/{PID}/swarm/setup", "get_swarm_setup"),
    ("GET", r"/api/swarm/connect-all", "get_swarm_connect_all"),
    ("GET", rf"/api/projects/{PID}/cards/{CID}/held", "get_card_held"),
    ("GET", rf"/api/projects/{PID}/path-guard/enforced", "get_path_guard_enforced"),
]
UNLOCKED: set[str] = set()
Reply = tuple[int, dict[str, Any]]
LANE = re.compile(r"[a-z][a-z0-9-]{0,20}(?::[A-Za-z0-9._@/-]{1,80})?\Z")   # claude-code:1a2b3c4d, au:AU-3, ci


def _server() -> Any:
    from cockpit import server

    return server


def _lane(body: dict[str, Any]) -> str:
    lane = body.get("lane")
    if not isinstance(lane, str) or not LANE.match(lane):
        raise ValueError("lane is the swarm's key of a lane, such as claude-code:1a2b3c4d or au:AU-3")
    return lane


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value


def _active(project: Any, lane: str) -> bool | None:
    """Whether the paused session still runs in its window (None when it is not seen)."""
    from kernel import agent_sessions

    row = next((r for r in agent_sessions.sessions(project, fresh=True)["sessions"] if r["lane"] == lane), None)
    return None if row is None else bool(row.get("active"))


class SwarmControlsRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``server``, ``identity``, ``_project`` and ``_who``."""

    factory: Any
    server: Any
    identity: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _controls_signer(self, body: dict[str, Any], pid: str) -> tuple[str, str]:
        person, persona = self._who(body, pid)
        _server()._require_person(person, persona)
        return person, persona

    # -- pause, unpause, resume headless ----------------------------------------------------------------------

    def post_swarm_pause(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import agent_hold

        project = self._project(pid)
        person, persona = self._controls_signer(body, pid)
        return 200, agent_hold.hold(project, _lane(body), person=person, persona=persona,
                                    reason=_text(body, "reason", 300))

    def post_swarm_unpause(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import agent_hold

        project = self._project(pid)
        person, persona = self._controls_signer(body, pid)
        lane = _lane(body)
        return 200, agent_hold.release(project, lane, person=person, persona=persona, active=_active(project, lane))

    def post_swarm_resume(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import access as kaccess
        from kernel import session_resume

        project = self._project(pid)
        person, persona = self._controls_signer(body, pid)
        ident = self.identity

        def signed(write: Any) -> None:
            with kaccess.signing(ident):
                write()

        jobs = getattr(self, "_console_jobs", lambda: None)()
        try:
            out = session_resume.resume(project, _lane(body), _text(body, "text", session_resume.MAX_TEXT),
                                        person=person, persona=persona, jobs=jobs, on_end=signed)
        except KeyError as exc:
            raise _server().ApiError(404, str(exc.args[0] if exc.args else exc)) from None
        lock = getattr(self.server, "_jobs_lock", None)
        if lock is not None:
            with lock:
                self.server.jobs.append({"id": out["job"], "kind": "console", "project": pid, "args": [out["command"]],
                                         "log": str(project.factory.home / "jobs" / out["log"]),
                                         "started": self.factory.clock.stamp(),
                                         "by": {"person": person, "persona": persona}, "runner": jobs,
                                         "what": "command"})
        return 200, out

    # -- re-run -----------------------------------------------------------------------------------------------

    def get_swarm_rerun(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import swarm_rerun

        return 200, swarm_rerun.target(self._project(pid), str(query.get("lane") or ""),
                                       str(query.get("mark") or "") or None)

    def post_swarm_rerun(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import swarm_rerun

        project = self._project(pid)
        person, persona = self._controls_signer(body, pid)
        try:
            return 200, swarm_rerun.rerun(project, _lane(body), _text(body, "mark", 120) or None, person=person,
                                          persona=persona, scheduler=getattr(self.server, "automation_scheduler", None))
        except KeyError as exc:
            raise _server().ApiError(404, str(exc.args[0] if exc.args else exc)) from None

    # -- reads ------------------------------------------------------------------------------------------------

    def get_swarm_setup(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import swarm_setup

        return 200, swarm_setup.offer(self._project(pid), str(query.get("to") or "claude-code")[:20],
                                      str(query.get("session") or "")[:40] or None)

    def get_swarm_connect_all(self, query: dict[str, Any], **_: object) -> Reply:
        from kernel import swarm_batch

        pid = str(query.get("project") or "")
        return 200, swarm_batch.all_fixes(self.factory, self._project(pid) if pid else None)

    def get_card_held(self, pid: str, cid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import decision_holds
        from kernel.canon import Canon

        project = self._project(pid)
        try:
            card = Canon(project).get_card(cid)
        except KeyError as exc:
            raise _server().ApiError(404, str(exc.args[0] if exc.args else exc)) from None
        return 200, decision_holds.status(project, card, str(query.get("person") or "")[:200] or None)

    def get_path_guard_enforced(self, pid: str, **_: object) -> Reply:
        from kernel import path_guard_enforce

        return 200, path_guard_enforce.enforced(self._project(pid))


__all__ = ["ROUTES", "SwarmControlsRoutes", "UNLOCKED"]
