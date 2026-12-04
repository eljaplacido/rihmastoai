"""The cockpit's routes for agent reviews and audits (FR-ARV1, FR-ARV2, docs/guides/agent-reviews.md).

- ``GET /api/projects/<pid>/agent-reviews``: the project's reviews, each with its state, ask, hand-off, latest report
  (findings ranked, each evidence's verdict as checked when it was filed, the class proposed, the decisions), the open
  change cards that read like a review, the agents and machines, the live requirements and the scope. ``?review=RW-n``
  gives one. Reading runs no git and writes nothing;
- ``POST /api/projects/<pid>/agent-reviews`` ``{text, to, machine, requirements, days}``: starts one, signed;
- ``POST …/agent-reviews/from-change`` ``{card, to, machine}``: a change card filed for a review becomes one;
- ``POST …/agent-reviews/<RW>/report`` ``{text}`` or ``{from_ask: true}``: files its findings report;
- ``POST …/agent-reviews/<RW>/accept`` ``{report, findings, classes, requirements}``,
  ``…/dismiss`` ``{report, findings, reason}``, ``…/withdraw`` ``{why}``.

The hand-off itself is the existing dialog (``POST /api/projects/<pid>/handoff`` with change ``RW-n``). Refusals: 400
for input not taken, 403 for a persona the rule does not allow, 404 for an unknown review or card, 409 for a withdrawn
review, a decided card, a stale report or the change loop switched off.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import agent_bridge as bridge
from kernel import agent_review as ar
from kernel import agent_review_accept as accept
from kernel import agent_review_brief as brief
from kernel import machines
from kernel.learn import FACTORY_PID
from kernel.modules import ModuleOff

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
RID = r"(?P<rid>RW-\d{4,6})"
ROUTES = [
    ("GET", rf"/api/projects/{PID}/agent-reviews", "get_agent_reviews"),
    ("POST", rf"/api/projects/{PID}/agent-reviews", "post_agent_review"),
    ("POST", rf"/api/projects/{PID}/agent-reviews/from-change", "post_agent_review_from_change"),
    ("POST", rf"/api/projects/{PID}/agent-reviews/{RID}/report", "post_agent_review_report"),
    ("POST", rf"/api/projects/{PID}/agent-reviews/{RID}/accept", "post_agent_review_accept"),
    ("POST", rf"/api/projects/{PID}/agent-reviews/{RID}/dismiss", "post_agent_review_dismiss"),
    ("POST", rf"/api/projects/{PID}/agent-reviews/{RID}/withdraw", "post_agent_review_withdraw"),
]
UNLOCKED: set[str] = set()        # reads run no git: the evidence verdicts were kept when the report was filed
Reply = tuple[int, dict[str, Any]]


def _server() -> Any:
    from cockpit import server

    return server


def _error(status: int, message: str) -> Exception:
    return _server().ApiError(status, message)


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value


def _ids(body: dict[str, Any], key: str) -> list[str]:
    value = body.get(key)
    if isinstance(value, str):
        value = re.split(r"[,\s]+", value)
    if not isinstance(value, list) or not all(isinstance(v, str) and len(v) <= 12 for v in value):
        raise ValueError(f"{key} is a list of ids, such as [\"F1\", \"F3\"]")
    return [v for v in value if v.strip()]


def _table(body: dict[str, Any], key: str) -> dict[str, str]:
    value = body.get(key) or {}
    if not isinstance(value, dict) or not all(isinstance(k, str) and isinstance(v, str) and len(v) <= 40
                                              for k, v in value.items()):
        raise ValueError(f"{key} is an object of finding ids and words, such as {{\"F1\": \"defect\"}}")
    return value


def _run(fn: Any) -> Reply:
    """The kernel's refusals as the routes answer them: 404 unknown, 409 settled otherwise or a module off."""
    try:
        return 200, fn()
    except ar.ReviewUnknown as exc:
        raise _error(404, str(exc)) from None
    except (ar.ReviewConflict, ModuleOff) as exc:
        raise _error(409, str(exc)) from None


class AgentReviewRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _signer(self, body: dict[str, Any], pid: str) -> tuple[str, str]:
        person, persona = self._who(body, pid)
        _server()._require_person(person, persona)
        return person, persona

    # -- reads -----------------------------------------------------------------------------------------------

    def get_agent_reviews(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        from kernel import scope_sources

        project = self._project(pid)
        if query.get("review"):
            return _run(lambda: {"project": pid, "review": ar.get(project, str(query["review"])[:12])})
        rows = ar.listed(project)
        try:
            suggested = ar.suggest(project) if pid != FACTORY_PID else []
        except (OSError, ValueError, KeyError):
            suggested = []
        return 200, {"project": pid, "reviews": rows, "suggest": suggested, "agents": bridge.AGENTS,
                     "machines": [{"name": m["name"], "agents": m.get("agents") or []}
                                  for m in machines.listed(self.factory)],
                     "requirements": sorted(ar.live_requirements(project)), "format": brief.FORMAT,
                     "states": {s: sum(1 for r in rows if r["state"] == s) for s in ar.STATES},
                     "scope": scope_sources.agent_reviews(self.factory, project)}

    # -- writes ----------------------------------------------------------------------------------------------

    def post_agent_review(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        days = body.get("days")
        reqs = body.get("requirements")
        return _run(lambda: ar.start(project, text=_text(body, "text", ar.TEXT_LIMIT), to=_text(body, "to", 41),
                                     machine=_text(body, "machine", 41) or None,
                                     requirements=reqs if isinstance(reqs, (list, str)) else (),
                                     days=int(days) if isinstance(days, int) and not isinstance(days, bool) else None,
                                     person=person, persona=persona))

    def post_agent_review_from_change(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        return _run(lambda: ar.from_change(project, _text(body, "card", 12), to=_text(body, "to", 41) or "generic",
                                           machine=_text(body, "machine", 41) or None, person=person,
                                           persona=persona))

    def post_agent_review_report(self, pid: str, rid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        from_ask = body.get("from_ask") is True
        text = None if from_ask else _text(body, "text", ar.MAX_REPORT)
        return _run(lambda: ar.file_report(project, rid, text, via="paste", person=person, persona=persona,
                                           from_ask=from_ask))

    def post_agent_review_accept(self, pid: str, rid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        return _run(lambda: accept.accept(project, rid, _ids(body, "findings"), person=person, persona=persona,
                                          classes=_table(body, "classes"), requirements=_table(body, "requirements"),
                                          sha=_text(body, "report", 64) or None))

    def post_agent_review_dismiss(self, pid: str, rid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        return _run(lambda: accept.dismiss(project, rid, _ids(body, "findings"),
                                           reason=_text(body, "reason", accept.REASON_LIMIT), person=person,
                                           persona=persona, sha=_text(body, "report", 64) or None))

    def post_agent_review_withdraw(self, pid: str, rid: str, body: dict[str, Any], **_: Any) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        return _run(lambda: ar.withdraw(project, rid, person=person, persona=persona, why=_text(body, "why", 300)))


__all__ = ["ROUTES", "UNLOCKED", "AgentReviewRoutes"]
