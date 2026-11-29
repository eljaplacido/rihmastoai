"""Evolution routes for Judgement Quality & Missing Lenses, Agent Drift & Dev-to-Deploy Sync Investigations,
Governed External Research Sanity-Checks, and Opt-In 2-Way Telegram Bot Connector.
"""

from __future__ import annotations

from typing import Any

from kernel import agent_drift as kdrift
from kernel import judgement as kjudgement
from kernel import research as kresearch
from kernel import telegram_bot as ktelegram

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
RID = r"(?P<rid>RES-\d{1,6})"

ROUTES = [
    ("GET", r"/api/judgement", "get_judgement"),
    ("GET", rf"/api/projects/{PID}/judgement", "get_project_judgement"),
    ("GET", rf"/api/projects/{PID}/agent-drift", "get_agent_drift"),
    ("GET", r"/api/investigate/sync", "get_investigate_sync"),
    ("GET", rf"/api/projects/{PID}/investigate/sync", "get_project_investigate_sync"),
    ("POST", rf"/api/projects/{PID}/investigate/sync", "post_investigate_sync"),
    ("GET", rf"/api/projects/{PID}/research", "get_research"),
    ("POST", rf"/api/projects/{PID}/research", "post_research"),
    ("POST", rf"/api/projects/{PID}/research/{RID}/propose", "post_research_propose"),
    ("GET", r"/api/telegram", "get_telegram"),
    ("PUT", r"/api/telegram", "put_telegram"),
    ("POST", rf"/api/projects/{PID}/telegram/send", "post_telegram_send"),
]
UNLOCKED: set[str] = {"post_investigate_sync", "post_research", "post_telegram_send"}
Reply = tuple[int, dict[str, Any]]


def _server() -> Any:
    from cockpit import server

    return server


def _error(status: int, message: str) -> Exception:
    return _server().ApiError(status, message)


class EvolutionRoutes:
    """Cockpit HTTP handlers for judgement lenses, agent drift, sync investigations, research, and Telegram."""

    factory: Any
    server: Any

    def get_judgement(self, **_: object) -> Reply:
        return 200, kjudgement.summary(self.factory, None)

    def get_project_judgement(self, pid: str, **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        return 200, kjudgement.summary(self.factory, project)

    def get_agent_drift(self, pid: str, **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        return 200, kdrift.report(project)

    def get_investigate_sync(self, **_: object) -> Reply:
        return 200, kdrift.investigate_sync(self.factory, None)

    def get_project_investigate_sync(self, pid: str, **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        return 200, kdrift.investigate_sync(self.factory, project)

    def post_investigate_sync(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        out = kdrift.investigate_sync(self.factory, project)
        project.log("sync_investigated", {"person": person, "persona": persona, "alerts": out["alert_count"],
                                          "critical": out["critical_count"]})
        return 200, out

    def get_research(self, pid: str, **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        return 200, {"project": pid, "confidential": bool(project.meta.get("confidential")),
                     "topics": [{"id": k, **v} for k, v in kresearch.TOPICS.items()],
                     "reports": list(reversed(kresearch.list_reports(project)))}

    def post_research(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        topic = str(body.get("topic") or "architecture_sanity").strip()
        query = str(body.get("query") or "").strip()
        try:
            report = kresearch.run(self.factory, project, topic=topic, query=query,
                                   person=person, persona=persona)
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        return 201, {"report": report}

    def post_research_propose(self, pid: str, rid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        idx = int(body.get("index") or 0)
        try:
            out = kresearch.promote(project, rid, idx, person=person, persona=persona)
        except (KeyError, IndexError, ValueError) as exc:
            raise _error(400, str(exc)) from None
        return 201, out

    def get_telegram(self, **_: object) -> Reply:
        return 200, ktelegram.config(self.factory)

    def put_telegram(self, body: dict[str, Any], **_: object) -> Reply:
        person, persona = self._signer(body)  # type: ignore[attr-defined]
        try:
            cfg = ktelegram.set_config(self.factory, token_env=body.get("token_env"),
                                       chat_id=body.get("chat_id"),
                                       webhook_secret_env=body.get("webhook_secret_env"),
                                       person=person, persona=persona)
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        return 200, cfg

    def post_telegram_send(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        text = str(body.get("text") or "").strip()
        if not text:
            raise _error(400, "message text is required")
        out = ktelegram.send_message(self.factory, text)
        project.log("telegram_sent", {"person": person, "persona": persona, "outcome": out.get("outcome")})
        return (200 if out.get("ok") else 400), out
