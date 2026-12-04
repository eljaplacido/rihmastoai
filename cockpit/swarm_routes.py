"""The cockpit's routes for the agent swarm (FR-SWM1; kernel/swarm.py, kernel/nudge.py).

Reads write nothing:

- ``GET /api/projects/{pid}/swarm?window=24h|7d|30d``: every agent on the project as a lane (people, each coding
  agent session, Rihma's agents, pipelines), the tracker of nudges and hand-offs, what is stuck, the summary and
  what cannot be seen;
- ``GET /api/projects/{pid}/swarm/lane?lane=claude-code:1a2b3c4d``: one session in depth for the drawer (its to-do
  list, what it is doing now, the files it touched, its context, its reach, the nudges sent to it).

The projects' reach as a grid is the scorecard's (``GET /api/scorecard?area=swarm``), and Connect it is the swarm's
fix, applied through ``POST /api/fixes/apply``. Writes are a person's, signed:

- ``POST /api/projects/{pid}/swarm/nudge {to, session?, kind?, text, refs?}``: nudge a coding agent (kernel/nudge.py
  ``create``); the answer says where and when it will arrive;
- ``POST /api/projects/{pid}/swarm/withdraw {nudge}``: take back a nudge not delivered yet.
"""

from __future__ import annotations

import re
from typing import Any

from cockpit.swarm_more_routes import MORE_ROUTES, SwarmMoreRoutes
from kernel import nudge as knudge
from kernel import (
    scorecard_swarm,  # noqa: F401  (registers the swarm's fixes: Connect it, FR-SWM1)
    swarm_lane_more,
    swarm_plus,
)
from kernel import swarm as kswarm
from kernel.swarm_seen import delivery_word

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
NID = re.compile(r"N-\d{4,6}\Z")
ROUTES = [
    ("GET", rf"/api/projects/{PID}/swarm", "get_swarm"),
    ("GET", rf"/api/projects/{PID}/swarm/lane", "get_swarm_lane"),
    ("POST", rf"/api/projects/{PID}/swarm/nudge", "post_swarm_nudge"),
    ("POST", rf"/api/projects/{PID}/swarm/withdraw", "post_swarm_withdraw"),
    *MORE_ROUTES,       # the graph, across projects, usage, rules and the attention batch (FR-SWV1, FR-SWM2)
]
Reply = tuple[int, dict[str, Any]]
REF_KEYS = ("tasks", "cards", "handoff")


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _refs(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    out: dict[str, Any] = {}
    for k in REF_KEYS:
        v = value.get(k)
        if isinstance(v, str) and v.strip():
            out[k] = v.strip()[:40] if k == "handoff" else [v.strip()[:40]]
        elif isinstance(v, list):
            out[k] = [str(x)[:40] for x in v if str(x).strip()][:10]
    return out


class SwarmRoutes(SwarmMoreRoutes):
    """Mixed into the cockpit's Api: it has ``factory``, ``_who`` and ``_project``."""

    factory: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _swarm_signer(self, body: dict[str, Any], pid: str) -> tuple[str, str]:
        from cockpit import server

        person, persona = self._who(body, pid)
        server._require_person(person, persona)
        return person, persona

    def get_swarm(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        window = str(query.get("window") or "24h")
        try:
            return 200, swarm_plus.view(self._project(pid), window)   # with its strip, rules, idle lines (SWV1)
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def get_swarm_lane(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        if not query.get("lane"):       # no lane named: the sessions there are to open
            return 200, {"lane": None, "lanes": kswarm.lanes_listed(project),
                         "said": "Name a lane (lane=claude-code:1a2b3c4d) to read that session in depth."}
        try:
            return 200, swarm_lane_more.drawer(project, str(query.get("lane") or ""))   # + usage, flags, known
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None

    def post_swarm_nudge(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        person, persona = self._swarm_signer(body, pid)
        to = str(body.get("to") or "")
        session = str(body.get("session") or "") or None
        try:
            made = knudge.create(project, to=to, session=session, kind=str(body.get("kind") or "ask"),
                                 text=str(body.get("text") or ""), person=person, persona=persona,
                                 refs=_refs(body.get("refs")))
        except knudge.NudgeRefused as exc:
            raise _error(400, str(exc)) from None
        reach = kswarm.reach_for(project, made["to"], made.get("session"))
        reach["delivery"] = delivery_word(reach)      # queued, or can't deliver until connected (FR-SWV1-AC-7)
        return 201, {"nudge": made, "reach": reach,
                     "said": f"{made['id']} sent to {reach['target']}. {reach['word']}: {reach['delivery']}."}

    def post_swarm_withdraw(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        person, persona = self._swarm_signer(body, pid)
        nid = str(body.get("nudge") or "").strip()
        if not NID.match(nid):
            raise _error(400, "name the nudge to withdraw, such as N-0003")
        try:
            return 200, {"nudge": knudge.withdraw(project, nid, person=person, persona=persona)}
        except knudge.NudgeRefused as exc:
            raise _error(409 if "already" in str(exc) else 404 if "no nudge" in str(exc) else 400, str(exc)) from None


__all__ = ["ROUTES", "SwarmRoutes"]
