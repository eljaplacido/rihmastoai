"""Evolution routes for Judgement Quality & Missing Lenses, Agent Drift & Dev-to-Deploy Sync,
Governed External Research, Opt-In 2-Way Telegram Bot, Multi-Lens Quorum, Path Guard, DEO, and Action Gate.
"""

from __future__ import annotations

import subprocess
from typing import Any

from kernel import action_gate as kaction
from kernel import agent_drift as kdrift
from kernel import deo as kdeo
from kernel import judgement as kjudgement
from kernel import path_guard as kpath_guard
from kernel import quorum as kquorum
from kernel import research as kresearch
from kernel import telegram_bot as ktelegram
from kernel.learn import FACTORY_PID, factory_project

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
RID = r"(?P<rid>RES-\d{1,6})"
CID = r"(?P<cid>C-\d{1,9})"
AID = r"(?P<aid>ACT-\d{1,6})"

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
    ("GET", rf"/api/projects/{PID}/quorum", "get_quorum"),
    ("PUT", rf"/api/projects/{PID}/quorum", "put_quorum"),
    ("GET", rf"/api/projects/{PID}/cards/{CID}/endorse", "get_card_endorse"),
    ("POST", rf"/api/projects/{PID}/cards/{CID}/endorse", "post_card_endorse"),
    ("GET", rf"/api/projects/{PID}/path-guard", "get_path_guard"),
    ("PUT", rf"/api/projects/{PID}/path-guard", "put_path_guard"),
    ("GET", rf"/api/projects/{PID}/deo", "get_deo"),
    ("GET", rf"/api/projects/{PID}/actions", "get_actions"),
    ("POST", rf"/api/projects/{PID}/actions", "post_action_request"),
    ("POST", rf"/api/projects/{PID}/actions/{AID}/decide", "post_action_decide"),
    ("POST", rf"/api/projects/{PID}/actions/decide-batch", "post_actions_decide_batch"),
    ("GET", rf"/api/projects/{PID}/approval-rules", "get_approval_rules"),
    ("PUT", rf"/api/projects/{PID}/approval-rules", "put_approval_rules"),
    ("GET", rf"/api/projects/{PID}/approval-load", "get_approval_load"),
    ("POST", rf"/api/projects/{PID}/ide/connect", "post_ide_connect"),
    ("GET", rf"/api/projects/{PID}/parts", "get_parts"),
    ("POST", rf"/api/projects/{PID}/parts", "post_parts"),
    ("GET", r"/api/feedback/loop", "get_feedback_loop"),
    ("POST", r"/api/feedback/loop", "post_feedback_loop"),
    ("POST", r"/api/feedback/loop/(?P<fid>FB-\d{1,6})", "post_feedback_loop_item"),
    ("POST", r"/api/feedback/loop/batch", "post_feedback_loop_batch"),     # several items, one signature (FBL2)
]
UNLOCKED: set[str] = {"post_investigate_sync", "post_research", "post_telegram_send"}
Reply = tuple[int, dict[str, Any]]


def _server() -> Any:
    from cockpit import server

    return server


def _persona(query: dict[str, Any] | None) -> str | None:
    """The persona a page looks through (?persona=), to mark the alerts that are for it; only a known one."""
    from kernel.people import PERSONAS

    value = str((query or {}).get("persona") or "").strip()
    return value if value in PERSONAS else None


def _error(status: int, message: str) -> Exception:
    return _server().ApiError(status, message)


class EvolutionRoutes:
    """Cockpit HTTP handlers for lenses, drift, sync, research, Telegram, quorum, path guard, DEO, and actions."""

    factory: Any
    server: Any

    def get_judgement(self, **_: object) -> Reply:
        return 200, kjudgement.summary(self.factory, None)

    def get_project_judgement(self, pid: str, **_: object) -> Reply:
        return 200, kjudgement.summary(self.factory, self._project(pid))  # type: ignore[attr-defined]

    def get_agent_drift(self, pid: str, **_: object) -> Reply:
        return 200, kdrift.report(self._project(pid))  # type: ignore[attr-defined]

    def get_investigate_sync(self, query: dict[str, Any] | None = None, **_: object) -> Reply:
        return 200, kdrift.investigate_sync(self.factory, None, fresh=False, persona=_persona(query))

    def get_project_investigate_sync(self, pid: str, query: dict[str, Any] | None = None, **_: object) -> Reply:
        return 200, kdrift.investigate_sync(self.factory, self._project(pid),  # type: ignore[attr-defined]
                                            fresh=False, persona=_persona(query))

    def post_investigate_sync(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        out = kdrift.investigate_sync(self.factory, project)
        project.log("sync_investigated", {"person": person, "persona": persona, "alerts": out["alert_count"],
                                          "critical": out["critical_count"]})
        return 200, out

    def _maybe_project(self, pid: str) -> Any | None:
        if pid == FACTORY_PID:
            try:
                return self.factory.project(pid)
            except KeyError:
                return None
        return self._project(pid)  # type: ignore[attr-defined]

    def get_research(self, pid: str, **_: object) -> Reply:
        project = self._maybe_project(pid)
        if project is None:
            return 200, {"project": pid, "confidential": False,
                         "topics": [{"id": k, **v} for k, v in kresearch.TOPICS.items()],
                         "reports": []}
        from kernel import research_auto  # the weekly schedule here, and the platform's sources (FR-RSH1)

        return 200, {"project": pid, "confidential": bool(project.meta.get("confidential")),
                     "topics": [{"id": k, **v} for k, v in kresearch.TOPICS.items()],
                     "reports": list(reversed(kresearch.list_reports(project))),
                     "scheduled": research_auto.scheduled(self.factory, pid),
                     "scope": {"sources": "platform", "schedule": "project", "topics": "project"}}

    def post_research(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        project = factory_project(self.factory) if pid == FACTORY_PID else self._project(pid)  # type: ignore[attr-defined]
        try:
            model = getattr(self.server, "assistant_model", None)   # summarises the fetched sources (FR-RSH1)
            report = kresearch.run(self.factory, project, topic=str(body.get("topic") or "architecture_sanity").strip(),
                                   query=str(body.get("query") or "").strip(), person=person, persona=persona,
                                   model_fn=(lambda p: str(model.ask(p, role="analyst") or "")) if model else None)
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        return 201, {"report": report}

    def post_research_propose(self, pid: str, rid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 201, kresearch.promote(project, rid, int(body.get("index") or 0), person=person, persona=persona)
        except (KeyError, IndexError, ValueError) as exc:
            raise _error(400, str(exc)) from None

    def get_telegram(self, **_: object) -> Reply:
        return 200, ktelegram.config(self.factory)

    def put_telegram(self, body: dict[str, Any], **_: object) -> Reply:
        person, persona = self._signer(body, FACTORY_PID)  # type: ignore[attr-defined]
        try:
            return 200, ktelegram.set_config(self.factory, token_env=body.get("token_env"),
                                             chat_id=body.get("chat_id"),
                                             webhook_secret_env=body.get("webhook_secret_env"),
                                             person=person, persona=persona)
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def post_telegram_send(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        text = str(body.get("text") or "").strip()
        if not text:
            raise _error(400, "message text is required")
        out = ktelegram.send_message(self.factory, text)
        project.log("telegram_sent", {"person": person, "persona": persona, "outcome": out.get("outcome")})
        return 200, out

    def get_quorum(self, pid: str, **_: object) -> Reply:
        return 200, kquorum.policy(self._project(pid))  # type: ignore[attr-defined]

    def put_quorum(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 200, kquorum.set_policy(project, required_approvals=int(body.get("required_approvals") or 1),
                                           no_self_approval=bool(body.get("no_self_approval")),
                                           require_touched_lenses=bool(body.get("require_touched_lenses")),
                                           person=person, persona=persona)
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def get_card_endorse(self, pid: str, cid: str, **_: object) -> Reply:
        try:
            return 200, kquorum.status(self._project(pid), cid)  # type: ignore[attr-defined]
        except (KeyError, ValueError) as exc:
            raise _error(404, str(exc)) from None

    def post_card_endorse(self, pid: str, cid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 201, kquorum.endorse(project, cid, person=person, persona=persona,
                                        lens=str(body.get("lens") or "customer"),
                                        verdict=str(body.get("verdict") or "approve"),
                                        note=str(body.get("note") or ""))
        except (KeyError, ValueError) as exc:
            raise _error(400, str(exc)) from None

    def get_path_guard(self, pid: str, **_: object) -> Reply:
        return 200, kpath_guard.policy(self._project(pid))  # type: ignore[attr-defined]

    def put_path_guard(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        return 200, kpath_guard.set_policy(project, allowed_paths=body.get("allowed_paths"),
                                           forbidden_paths=body.get("forbidden_paths"),
                                           person=person, persona=persona)

    def get_deo(self, pid: str, **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        out = kdeo.export_deo(self.factory, project)
        return 200, out | {"workflow_yaml": kdeo.github_workflow_yaml(project)}

    def get_actions(self, pid: str, **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        return 200, {"project": pid, "requests": list(reversed(kaction.list_requests(project)))}

    def post_action_request(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            req = kaction.request_approval(project, agent=str(body.get("agent") or "coding-agent"),
                                           action=str(body.get("action") or ""), risk=str(body.get("risk") or "medium"),
                                           rollback=str(body.get("rollback") or ""),
                                           target=str(body.get("target") or ""), operator=person, persona=persona)
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        return 201, {"request": req}

    def post_action_decide(self, pid: str, aid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            req = kaction.decide(project, aid, verdict=str(body.get("verdict") or "approve"), person=person,
                                 persona=persona, edited_action=body.get("edited_action"),
                                 note=str(body.get("note") or ""))
        except (KeyError, ValueError) as exc:
            raise _error(400, str(exc)) from None
        return 200, {"request": req}

    # -- approval fatigue: batch decisions, standing rules and the load (FR-APL1) -----------------------------

    def post_actions_decide_batch(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        ids = body.get("ids")
        if not isinstance(ids, list):
            raise _error(400, "ids is a list of action ids, for example [\"ACT-0001\"]")
        try:
            return 200, kaction.decide_many(project, [str(i) for i in ids][:100],
                                            verdict=str(body.get("verdict") or "approve"),
                                            person=person, persona=persona, note=str(body.get("note") or ""))
        except (KeyError, ValueError) as exc:
            raise _error(400, str(exc)) from None

    def get_approval_rules(self, pid: str, **_: object) -> Reply:
        from kernel import approval_rules
        return 200, approval_rules.rules(self._project(pid))  # type: ignore[attr-defined]

    def put_approval_rules(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import approval_rules
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 200, approval_rules.set_rules(
                project, person=person, persona=persona, preset=body.get("preset"), max_risk=body.get("max_risk"),
                agents=body.get("agents") if isinstance(body.get("agents"), list) else None,
                targets=body.get("targets") if isinstance(body.get("targets"), list) else None,
                daily_cap=body.get("daily_cap"), days=body.get("days"), reason=str(body.get("reason") or ""))
        except (TypeError, ValueError) as exc:
            raise _error(400, str(exc)) from None

    def get_approval_load(self, pid: str, **_: object) -> Reply:
        from kernel import approval_rules
        return 200, approval_rules.load(self._project(pid))  # type: ignore[attr-defined]

    def post_ide_connect(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        """Connect Claude Code or Cursor in the project's folder to Rihmasto, for the signer (FR-IDE2)."""
        from kernel import ide_connect
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            return 200, ide_connect.connect(project, tool=str(body.get("tool") or "claude"), person=person,
                                            persona=persona, folder=body.get("folder") or None)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise _error(400, str(exc)) from None

    def get_parts(self, pid: str, **_: object) -> Reply:
        from kernel import project_parts
        return 200, {"parts": project_parts.status(self._project(pid))}  # type: ignore[attr-defined]

    def get_feedback_loop(self, **_: object) -> Reply:
        from kernel import feedback_loop
        return 200, {"items": feedback_loop.items(self.factory),  # type: ignore[attr-defined]
                     "counts": feedback_loop.counts(self.factory)}  # type: ignore[attr-defined]

    def post_feedback_loop(self, body: dict[str, Any], **_: object) -> Reply:
        """What a person reports, tracked until it is fixed and running here (FR-FBL1)."""
        from kernel import feedback_loop
        person, persona = self._signer(body, "_factory")  # type: ignore[attr-defined]
        try:
            return 200, feedback_loop.report(self.factory, words=str(body.get("words") or ""),  # type: ignore[attr-defined]
                                             person=person, persona=persona, source=str(body.get("source") or "cockpit"),
                                             where=body.get("where") if isinstance(body.get("where"), dict) else None,
                                             project=body.get("project") or None)
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def post_feedback_loop_item(self, fid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import feedback_loop, feedback_verdict
        person, persona = self._signer(body, "_factory")  # type: ignore[attr-defined]
        try:
            if str(body.get("state") or "") in feedback_verdict.VERBS:   # a person's verdict: confirm, close, reopen
                return 200, feedback_verdict.act(self.factory, fid, str(body["state"]), person=person,
                                                 persona=persona, note=str(body.get("note") or ""))
            return 200, feedback_loop.update(self.factory, fid, state=str(body.get("state") or ""),  # type: ignore[attr-defined]
                                             by=person, persona=persona, commit=str(body.get("commit") or ""),
                                             summary=str(body.get("summary") or ""), note=str(body.get("note") or ""))
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def post_feedback_loop_batch(self, body: dict[str, Any], **_: object) -> Reply:
        """Several items moved in one signed batch: closed, won't fix, fixed in a commit or confirmed (FR-FBL2)."""
        from kernel import feedback_close
        person, persona = self._signer(body, "_factory")  # type: ignore[attr-defined]
        try:
            return 200, feedback_close.close_many(self.factory, body.get("ids"), state=str(body.get("state") or ""),
                                                  person=person, persona=persona, note=str(body.get("note") or ""),
                                                  commit=str(body.get("commit") or ""))
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def post_parts(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        """Add or remove a part of the project, signed (FR-PRT1)."""
        from kernel import project_parts
        project = self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._signer(body, pid)  # type: ignore[attr-defined]
        try:
            if body.get("remove"):
                return 200, project_parts.remove(project, str(body["remove"]), person=person, persona=persona)
            return 200, project_parts.add(project, str(body.get("path") or ""), label=str(body.get("label") or ""),
                                          person=person, persona=persona)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            raise _error(400, str(exc)) from None
