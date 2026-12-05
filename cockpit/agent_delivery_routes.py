"""The cockpit's routes for delivering work to agents where they are (FR-SWM2-AC-5/6, FR-RMN1, FR-HOF1, FR-LND1-AC-10).

Reads (nothing recorded, no approval):

- ``GET /api/projects/{pid}/handoffs?task=T-002`` or ``?message=M-0007``: the hand-offs of a task, or the one a channel
  message gave, as the Board shows them (kernel/handoff_find.py); with neither, every hand-off of the project;
- ``GET /api/projects/{pid}/swarm/handoff?to=claude-code``: the running sessions a hand-off can go into, each with its
  reach (kernel/handoff_live.py);
- ``GET /api/projects/{pid}/swarm/held?lane=claude-code:1a2b3c4d``: the tasks a Swarm lane holds now
  (kernel/task_holder.py);
- ``GET /api/projects/{pid}/swarm/pull-tokens``: the pull tokens for remote hooks (platform-wide, each scoped to its
  projects), never a token (kernel/nudge_pull.py).

Writes, each signed by a person and a persona (cockpit/solo_routes_areas.py NEEDS), recorded in the ledger:

- ``POST .../swarm/handoff {to, session, change?}``: the brief sent into one running session (201; 404 an unknown
  session, 409 one that cannot be reached or the same brief again);
- ``POST .../swarm/resend {nudge, session?}``: a nudge sent again (201); ``POST .../swarm/reply {nudge, text}``: a
  follow-up threaded under the agent's answer (201);
- ``POST .../swarm/pull-tokens {machine, projects?, tools?, days?}``: a pull token, shown once;
  ``POST .../swarm/pull-tokens/revoke {id}``.
"""

from __future__ import annotations

import re
from typing import Any

from cockpit.shape_routes import _error

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
NID = re.compile(r"N-\d{4,6}\Z", re.I)
LANE = re.compile(r"[a-z0-9-]{2,20}:[A-Za-z0-9-]{1,40}\Z")
ROUTES = [
    ("GET", rf"/api/projects/{PID}/handoffs", "get_handoffs_here"),
    ("GET", rf"/api/projects/{PID}/swarm/handoff", "get_swarm_handoff"),
    ("POST", rf"/api/projects/{PID}/swarm/handoff", "post_swarm_handoff"),
    ("POST", rf"/api/projects/{PID}/swarm/resend", "post_swarm_resend"),
    ("POST", rf"/api/projects/{PID}/swarm/reply", "post_swarm_reply"),
    ("GET", rf"/api/projects/{PID}/swarm/held", "get_swarm_held"),
    ("GET", rf"/api/projects/{PID}/swarm/pull-tokens", "get_swarm_pull_tokens"),
    ("POST", rf"/api/projects/{PID}/swarm/pull-tokens", "post_swarm_pull_token"),
    ("POST", rf"/api/projects/{PID}/swarm/pull-tokens/revoke", "post_swarm_pull_token_revoke"),
]
UNLOCKED: set[str] = set()
Reply = tuple[int, dict[str, Any]]


def _str(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise _error(400, f"{key} is text of at most {limit} characters")
    return value.strip()


def _nudge_call(fn: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    from kernel import nudge

    try:
        return dict(fn(*args, **kwargs))
    except nudge.NudgeRefused as exc:
        said = str(exc)
        status = 404 if said.startswith("no nudge") else 403 if "not a person" in said else 409 \
            if (" is " in said or "already" in said) else 400
        raise _error(status, said) from None


def _token_call(fn: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    from kernel import scoped_tokens

    try:
        return dict(fn(*args, **kwargs))
    except scoped_tokens.TokenRefused as exc:
        raise _error(exc.status, str(exc)) from None


class AgentDeliveryRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``server``, ``_who`` and ``_project``."""

    factory: Any
    server: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _person(self, body: dict[str, Any], pid: str) -> tuple[str, str]:
        from cockpit import server

        person, persona = self._who(body, pid)
        server._require_person(person, persona)
        return person, persona

    # -- reads ------------------------------------------------------------------------------------------------

    def get_handoffs_here(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import handoff_find

        project = self._project(pid)
        if query.get("task"):
            return 200, {"task": str(query["task"]), "handoffs": handoff_find.of_task(project, str(query["task"]))}
        if query.get("message"):
            return 200, {"message": str(query["message"]),
                         "handoffs": handoff_find.of_message(project, str(query["message"]))}
        return 200, {"handoffs": handoff_find.every(project)}   # neither named: every hand-off, as the Board

    def get_swarm_handoff(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import handoff_live

        to = str(query.get("to") or "") or None
        return 200, {"to": to, "sessions": handoff_live.sessions(self._project(pid), to)}

    def get_swarm_held(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import task_holder

        project = self._project(pid)
        lane = str(query.get("lane") or "")
        if lane and not LANE.match(lane):
            raise _error(400, "a lane is named as the Swarm names it, such as claude-code:1a2b3c4d")
        held = task_holder.by_lane(project)
        return 200, {"lane": lane or None, "tasks": held.get(lane, []) if lane else [], "lanes": held}

    def _pull_project(self, pid: str) -> None:
        if pid != "_factory":
            self._project(pid)

    def get_swarm_pull_tokens(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import machines, nudge_pull

        self._pull_project(pid)
        rows = nudge_pull.listed(self.factory)
        return 200, {"tokens": rows, "machines": [m["name"] for m in machines.listed(self.factory)],
                     "here": [t for t in rows if t["projects"] == ["*"] or pid in (t["projects"] or [])],
                     "scope": "platform-wide: one store of pull tokens, each scoped to the projects named",
                     "front": getattr(self.server, "public_origin", None)}

    # -- writes -----------------------------------------------------------------------------------------------

    def post_swarm_handoff(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import handoff_live, swarm

        project = self._project(pid)
        person, persona = self._person(body, pid)
        to, session = _str(body, "to", 20).lower(), _str(body, "session", 64).lower()
        try:
            hit = handoff_live.target(project, to, session)
            got = handoff_live.deliver(project, to=to, session=hit["short"], change=_str(body, "change", 20) or None,
                                       person=person, persona=persona)
        except handoff_live.HandoffRefused as exc:
            raise _error(exc.status, str(exc)) from None
        reach = swarm.reach_for(project, to, hit["short"])
        return 201, got | {"reach": reach,
                           "said": f"Hand-off {got['message']['id']} sent into {reach['target']}. {reach['word']}: "
                                   f"{reach['said']}"}

    def post_swarm_resend(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import nudge_track, swarm

        project = self._project(pid)
        person, persona = self._person(body, pid)
        nid = _str(body, "nudge", 12).upper()
        if not NID.match(nid):
            raise _error(400, "name the nudge to send again, such as N-0003")
        made = _nudge_call(nudge_track.resend, project, nid, person=person, persona=persona,
                           session=_str(body, "session", 64) or None)
        reach = swarm.reach_for(project, made["to"], made.get("session"))
        return 201, {"nudge": made, "reach": reach,
                     "said": f"{made['id']} sends {nid} again to {reach['target']}. {reach['word']}: {reach['said']}"}

    def post_swarm_reply(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import nudge_track, swarm

        project = self._project(pid)
        person, persona = self._person(body, pid)
        nid = _str(body, "nudge", 12).upper()
        if not NID.match(nid):
            raise _error(400, "name the nudge whose answer you reply to, such as N-0003")
        made = _nudge_call(nudge_track.reply, project, nid, _str(body, "text", 2000), person=person, persona=persona)
        reach = swarm.reach_for(project, made["to"], made.get("session"))
        return 201, {"nudge": made, "reach": reach,
                     "said": f"{made['id']} replies to {made['reply_to']}, sent to {reach['target']}. "
                             f"{reach['word']}: {reach['said']}"}

    def post_swarm_pull_token(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import nudge_pull

        self._pull_project(pid)
        person, persona = self._person(body, pid)
        days = body.get("days")
        default = ["*"] if pid == "_factory" else [pid]
        projects = body.get("projects") or default
        tools = body.get("tools") or ["claude-code"]
        return 200, _token_call(nudge_pull.issue, self.factory, machine=_str(body, "machine", 41),
                                projects=projects if isinstance(projects, list) else default,
                                tools=tools if isinstance(tools, list) else ["claude-code"],
                                days=int(days) if isinstance(days, (int, str)) and str(days).isdigit() else None,
                                person=person, persona=persona, front=getattr(self.server, "public_origin", None))

    def post_swarm_pull_token_revoke(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import nudge_pull

        self._pull_project(pid)
        person, persona = self._person(body, pid)
        return 200, _token_call(nudge_pull.revoke, self.factory, _str(body, "id", 12), person=person,
                                persona=persona, why=_str(body, "why", 200))


__all__ = ["AgentDeliveryRoutes", "ROUTES", "UNLOCKED"]
