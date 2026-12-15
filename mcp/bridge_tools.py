"""The agent bridge's MCP tools (FR-BRG1, FR-CHN1), registered on Rihma's MCP server (mcp/server.py) with one line.

Reads: ``rihma_next`` (what the project waits for and the actions), ``rihma_plan`` (spec, contract, criteria,
tasks), ``rihma_questions`` (open questions and assumptions), ``rihma_handoff`` (the hand-off brief),
``rihma_feedback`` (review feedback, failed gates and checks, change cards since a time), ``rihma_insights``,
``rihma_alignment`` and ``rihma_health`` (when this build has them), ``rihma_channel_read`` (the agent channel).

Writes, each signed as the agent for the server's named operator, recorded, and posted in the agent channel:
``rihma_progress``, ``rihma_propose_answer`` (a suggestion a person confirms, never an answer), ``rihma_request_gate``,
``rihma_channel_post`` and ``rihma_ask_rihma`` (a question a Rihma agent answers from the records, or through a model
when the server has one for its agents: ``RIHMA_AGENT_MODEL=gnomon``). None decides a card. Holdout content is
redacted from every answer by the server, as for every other tool.
"""

from __future__ import annotations

import os
import re
import threading
from typing import Any

from kernel import agent_bridge as bridge
from kernel import agent_channel as ch
from kernel import agent_writes as writes
from kernel import channel_consult, channel_rihma
from mcp.paginate import paginate_handoff, paginate_insights, paginate_plan

LIST = re.compile(r"[,\s]+")


def _items(text: str | None) -> list[str]:
    return [x for x in LIST.split(text or "") if x]


def register(ns: dict[str, Any]) -> None:
    """Add the bridge's tools to the server's table and their handlers to its class (``ns``: the server's globals)."""
    p, pid_arg = ns["_p"], ns["PID_ARG"]
    agent_args = {"agent": p("Agent name (default: agent).", required=False, limit=41),
                  "harness": p("Harness and version.", required=False, limit=80)}
    thread = {"thread": p("Thread (default: main).", required=False, limit=41)}
    T = ns["TOOLS"]
    T.update({
        "rihma_next": {"title": "What the project waits for", "read": True, "params": {"pid": pid_arg},
                       "description": "What a project waits for, who can act, and next actions with controls and CLI."},
        "rihma_plan": {"title": "The plan", "read": True,
                       "params": {"pid": pid_arg,
                                  "limit": p("Page size.", required=False, limit=10),
                                  "offset": p("Offset.", required=False, limit=10),
                                  "requirement": p("Requirement id.", required=False, limit=32)},
                       "description": "Project spec, contract requirements/criteria, and tasks with states."},
        "rihma_questions": {"title": "Open questions", "read": True, "params": {"pid": pid_arg},
                            "description": "Open questions and assumptions; use rihma_propose_answer to suggest one."},
        "rihma_handoff": {"title": "Hand-off brief", "read": True,
                          "params": {"pid": pid_arg,
                                     "change": p("Change, task or review id.", required=False, limit=12),
                                     "to": p("Target agent.", required=False, limit=16, enum=list(bridge.AGENTS)),
                                     "limit": p("Page size.", required=False, limit=10),
                                     "offset": p("Offset.", required=False, limit=10)},
                          "description": "Hand-off brief: goal/change, criteria, plan, findings, failed gates, "
                                         "tests, how to report."},
        "rihma_feedback": {"title": "Feedback since", "read": True,
                           "params": {"pid": pid_arg, "since": p("ISO timestamp.", required=False, limit=32)},
                           "description": "Review feedback, failed gates/checks, change cards, and channel "
                                          "messages since a time."},
        "rihma_insights": {"title": "Insights", "read": True,
                           "params": {"pid": pid_arg, "persona": p("Persona lens.", required=False, limit=32),
                                      "limit": p("Page size.", required=False, limit=10),
                                      "offset": p("Offset.", required=False, limit=10),
                                      "dimension": p("Dimension.", required=False, limit=40)},
                           "description": "Key figures per dimension and a persona lens with next actions."},
        "rihma_alignment": {"title": "Alignment gaps", "read": True, "params": {"pid": pid_arg},
                            "description": "Open gaps between repository and contract."},
        "rihma_health": {"title": "Health checks", "read": True, "params": {"pid": pid_arg},
                         "description": "Project health checks and failures."},
        "rihma_channel_read": {"title": "Read the agent channel", "read": True,
                               "params": {"pid": pid_arg,
                                          "since": p("After message id or time.", required=False, limit=32),
                                          **thread},
                               "description": "Project agent channel (oldest first) and asked_agents "
                                              "waiting for answers."},
        "rihma_progress": {"title": "Post progress", "read": False,
                           "params": {"pid": pid_arg, "text": p("What you did.", limit=8000),
                                      "files": p("Touched files, comma-separated.", required=False, limit=4000),
                                      "criteria": p("Addressed criteria, comma-separated.", required=False, limit=2000),
                                      "commit": p("Commit SHA.", required=False, limit=64), **agent_args, **thread},
                           "description": "Post progress to timeline and agent channel, signed for operator; "
                                          "decides nothing."},
        "rihma_propose_answer": {"title": "Propose an answer", "read": False,
                                 "params": {"pid": pid_arg, "question": p("Question id (e.g. Q-002).", limit=12),
                                            "text": p("Suggested answer.", limit=4000), **agent_args, **thread},
                                 "description": "Suggest an answer to an open question for a person to confirm "
                                                "or reject."},
        "rihma_request_gate": {"title": "Request the gate", "read": False,
                               "params": {"pid": pid_arg,
                                          "head": p("Commit SHA (default: HEAD).", required=False, limit=64),
                                          "check": p("Enabled check name.", required=False, limit=64),
                                          **agent_args, **thread},
                               "description": "Ask the gate to check a commit or run an enabled check; "
                                              "posts result to channel."},
        "rihma_channel_post": {"title": "Post in the agent channel", "read": False,
                               "params": {"pid": pid_arg,
                                          "text": p("Message; @analyst/@verifier asks Rihma.", limit=8000),
                                          "kind": p("Kind.", required=False, limit=16,
                                                    enum=["question", "answer", "progress", "feedback",
                                                          "plan", "note"]),
                                          "criteria": p("Criteria, comma-separated.", required=False, limit=2000),
                                          "commit": p("Commit.", required=False, limit=64),
                                          "reply_to": p("Message id answered.", required=False, limit=12),
                                          **agent_args, **thread},
                               "description": "Post in agent channel, signed for operator. Reply with "
                                              "kind=answer and reply_to."},
        "rihma_ask_rihma": {"title": "Ask Rihma", "read": False,
                            "params": {"pid": pid_arg, "question": p("Question.", limit=4000),
                                       "commit": p("Commit.", required=False, limit=64), **agent_args, **thread},
                            "description": "Ask a Rihma agent in the channel. Answers from records, by the same rules "
                                           "as the cockpit's Ask Rihma, or via a model when configured."},
        "rihma_request_action": {"title": "Request a human check before an action", "read": False,
                                 "params": {"pid": pid_arg, "action": p("Risky/external action.", limit=1200),
                                            "risk": p("Risk.", required=False, limit=16,
                                                      enum=["low", "medium", "high", "critical"]),
                                            "rollback": p("How to undo.", required=False, limit=400),
                                            "target": p("Affected target.", required=False, limit=240), **agent_args},
                                 "description": "Queue a risky action for human review/edit/reject; "
                                                "poll rihma_action_status."},
        "rihma_feedback_open": {"title": "Open feedback on Rihmasto", "read": True, "params": {},
                                "description": "Open feedback on Rihmasto itself and fixes not yet running here "
                                               "(FR-FBL1)."},
        "rihma_feedback_fixed": {"title": "Report progress on feedback", "read": False,
                                 "params": {"pid": pid_arg, "id": p("Feedback id (FB-0012).", limit=12),
                                            "state": p("State.", limit=16, enum=["being fixed", "fixed"]),
                                            "commit": p("Fixing commit.", required=False, limit=64),
                                            "summary": p("Summary.", required=False, limit=600), **agent_args},
                                 "description": "Mark Rihmasto feedback as being fixed or fixed in a commit."},
        "rihma_action_status": {"title": "Check pending action status", "read": True,
                                "params": {"pid": pid_arg,
                                           "request_id": p("Request id (ACT-0001).", required=False, limit=16)},
                                "description": "Read pending or decided human-gated action requests and "
                                               "edited commands."},
    })
    ns["WRITE_ROUTES"].update({n: "post_channel" for n in ("rihma_progress", "rihma_propose_answer",
                                                          "rihma_request_gate", "rihma_channel_post",
                                                          "rihma_ask_rihma", "rihma_request_action")})
    ns["WRITE_ROUTES"]["rihma_feedback_fixed"] = "post_feedback_loop_item"     # FR-FBL1
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]

    def refused(fn):
        def wrapped(self, *args, **kwargs):
            try:
                return fn(self, *args, **kwargs)
            except (ch.ChannelRefused, ValueError, KeyError, LookupError) as exc:
                raise tool_error(str(exc.args[0] if isinstance(exc, KeyError) and exc.args else exc)) from None
        wrapped.__name__ = fn.__name__
        return wrapped

    for name, fn in _handlers(ns).items():
        setattr(cls, "tool_" + name, refused(fn))


def _handlers(ns: dict[str, Any]) -> dict[str, Any]:
    note = ns["DECIDE_IN_COCKPIT"]

    def author(self, agent: str | None, harness: str | None) -> dict[str, Any]:
        return ch.agent((agent or "agent").lower(), self.person, self.persona, harness)

    def writing(self, tool: str, pid: str):
        project = self._project(pid)
        self._module_on(tool, pid)
        self._granted(pid)
        return project

    def model(self) -> Any:
        given = getattr(self, "channel_model", None)
        if given is not None or os.environ.get("RIHMA_AGENT_MODEL") != "gnomon":
            return given
        from kernel.assistant import assistant_model

        self.channel_model = assistant_model()
        return self.channel_model

    def optional(value: Any, what: str) -> Any:
        return value if value is not None else {"available": False, "note": f"{what} is not in this Rihmasto yet"}

    def next_(self, pid: str) -> dict:
        return writes.next_view(self._project(pid)) | {"note": note}

    def plan(self, pid: str, limit: str | None = None, offset: str | None = None,
             requirement: str | None = None) -> dict:
        return paginate_plan(writes.plan_view(self._project(pid)), limit=limit, offset=offset, requirement=requirement)

    def questions(self, pid: str) -> dict:
        return writes.questions_view(self._project(pid))

    def handoff(self, pid: str, change: str | None = None, to: str | None = None,
                limit: str | None = None, offset: str | None = None) -> dict:
        project = self._project(pid)
        b = bridge.brief(project, change=change)
        raw = {"brief": bridge.header(b), "markdown": bridge.render(b),     # the brief once, in full (FR-CTX1)
               "use": bridge.for_agent(self.kernel_factory, project, b, to=to or "generic", operator=self.person,
                                       persona=self.persona)}
        return paginate_handoff(raw, limit=limit, offset=offset)

    def feedback(self, pid: str, since: str | None = None) -> dict:
        return writes.feedback(self._project(pid), since)

    def insights(self, pid: str, persona: str | None = None, limit: str | None = None,
                 offset: str | None = None, dimension: str | None = None) -> dict:
        from kernel import (
            insights_agent,  # a persona's lens for the agent (FR-INS2-AC-11)
        )

        self._project(pid)
        raw = bridge.insights(self.kernel_factory, pid)
        lens = (insights_agent.for_agent(self.kernel_factory, pid, persona or self.persona)
                if raw is not None else optional(None, "Insights"))
        body = {"project": pid, "insights": optional(raw, "Insights"), "lens": lens}
        return paginate_insights(body, limit=limit, offset=offset, dimension=dimension)

    def alignment(self, pid: str) -> dict:
        return {"project": pid, "gaps": optional(bridge.alignment_gaps(self._project(pid)), "Repository alignment")}

    def health(self, pid: str) -> dict:
        project = self._project(pid)
        store = bridge.optional("kernel.checks.store")
        enabled = sorted(store.enabled(project)) if store is not None else None
        return {"project": pid, "enabled": optional(enabled, "Checks"),
                "failing": optional(bridge.failed_checks(project), "Checks")}

    def channel_read(self, pid: str, since: str | None = None, thread: str | None = None) -> dict:
        project = self._project(pid)
        doc = ch.read(project)
        return {"project": pid, "paused": doc.get("paused"),
                "messages": ch.messages(project, since=since, thread=thread, held=False),
                "asked_agents": channel_consult.waiting(project)}   # questions put to coding agents (FR-CHN2)

    def progress(self, pid: str, text: str, files: str | None = None, criteria: str | None = None,
                 commit: str | None = None, agent: str | None = None, harness: str | None = None,
                 thread: str | None = None) -> dict:
        project = writing(self, "rihma_progress", pid)
        msg = writes.progress(project, author(self, agent, harness), text, files=_items(files),
                              criteria=_items(criteria), commit=commit, thread=thread)
        return {"message": msg, "signed": self._signed(project, "progress", msg["id"]),
                "note": "Posted to the timeline and the agent channel. It decides nothing."}

    def propose_answer(self, pid: str, question: str, text: str, agent: str | None = None,
                       harness: str | None = None, thread: str | None = None) -> dict:
        project = writing(self, "rihma_propose_answer", pid)
        msg = writes.propose_answer(project, author(self, agent, harness), question, text, thread=thread)
        return {"message": msg, "signed": self._signed(project, "propose_answer", msg["id"]),
                "note": "A proposal: a person confirms or rejects it in the cockpit. The question stays open until "
                        "then."}

    def request_gate(self, pid: str, head: str | None = None, check: str | None = None, agent: str | None = None,
                     harness: str | None = None, thread: str | None = None) -> dict:
        project = writing(self, "rihma_request_gate", pid)
        req = writes.request_gate(project, author(self, agent, harness), head=head, check=check, thread=thread)
        result = None
        if req["run"] is not None and getattr(self, "gate_sync", False):
            result = req["run"](getattr(self, "gate_fn", None))
        elif req["run"] is not None:
            threading.Thread(target=req["run"], name=f"gate-{pid}", daemon=True).start()
        return {"request": req["request"], "result": result, "signed": self._signed(project, "request_gate",
                                                                                     req["request"]["id"]),
                "note": "The result posts itself into the agent channel: rihma_channel_read shows it."}

    def channel_post(self, pid: str, text: str, kind: str | None = None, criteria: str | None = None,
                     commit: str | None = None, agent: str | None = None, harness: str | None = None,
                     thread: str | None = None, reply_to: str | None = None) -> dict:
        project = writing(self, "rihma_channel_post", pid)
        refs = {k: v for k, v in (("criteria", _items(criteria)), ("commits", [commit] if commit else []),
                                  ("message", reply_to)) if v}
        msg = ch.post(project, author=author(self, agent, harness), kind=kind or "note", text=text, thread=thread,
                      refs=refs)
        answer = channel_rihma.reply(project, msg, model=model(self))
        return {"message": msg, "answer": answer, "signed": self._signed(project, "channel_post", msg["id"])}

    def ask_rihma(self, pid: str, question: str, commit: str | None = None, agent: str | None = None,
                  harness: str | None = None, thread: str | None = None) -> dict:
        project = writing(self, "rihma_ask_rihma", pid)
        msg = ch.post(project, author=author(self, agent, harness), kind="question", text=question, thread=thread,
                      refs={"commits": [commit]} if commit else None, ask=True)
        answer = channel_rihma.reply(project, msg, model=model(self))
        return {"question": msg, "answer": answer, "signed": self._signed(project, "ask_rihma", msg["id"]),
                "note": "Rihma's agents answer from the records and decide nothing." if answer else
                        "Not answered now: the channel is paused, or a limit holds. rihma_channel_read shows why."}

    def request_action(self, pid: str, action: str, risk: str | None = None, rollback: str | None = None,
                       target: str | None = None, agent: str | None = None, harness: str | None = None) -> dict:
        from kernel import action_gate

        project = writing(self, "rihma_request_action", pid)
        req = action_gate.request_approval(project, agent=agent or harness or "coding-agent", action=action,
                                           risk=risk or "medium", rollback=rollback or "", target=target or "",
                                           operator=self.person, persona=self.persona)
        note = (f"Approved at once: {req.get('why')}. You may run it." if req["state"] == "approved" else
                f"Queued for human review in People in the loop ({req.get('why')}). "
                "Poll rihma_action_status before running.")
        return {"request": req, "signed": self._signed(project, "request_action", req["id"]), "note": note}

    def action_status(self, pid: str, request_id: str | None = None) -> dict:
        from kernel import action_gate

        project = self._project(pid)
        if request_id:
            return {"request": action_gate.get(project, request_id)}
        return {"project": pid, "requests": action_gate.list_requests(project)}

    def feedback_open(self) -> dict:
        from kernel import feedback_loop

        rows = [r for r in feedback_loop.items(self.kernel_factory)
                if r["state"] in ("received", "being fixed") or (r["state"] == "fixed" and r.get("live") is False)]
        return {"open": rows, "note": "Take one with rihma_feedback_fixed state 'being fixed'; when it is committed, "
                                      "report state 'fixed' with the commit and a plain summary."}

    def feedback_fixed(self, pid: str, id: str, state: str, commit: str | None = None, summary: str | None = None,
                       agent: str | None = None, harness: str | None = None) -> dict:
        from kernel import feedback_loop

        writing(self, "rihma_feedback_fixed", pid)
        who = f"{(agent or 'agent').lower()} for {self.person}"
        return {"feedback": feedback_loop.update(self.kernel_factory, id, state=state, by=who, commit=commit or "",
                                                 summary=summary or "")}

    return {"next": next_, "plan": plan, "questions": questions, "handoff": handoff, "feedback": feedback,
            "feedback_open": feedback_open, "feedback_fixed": feedback_fixed,
            "insights": insights, "alignment": alignment, "health": health, "channel_read": channel_read,
            "progress": progress, "propose_answer": propose_answer, "request_gate": request_gate,
            "channel_post": channel_post, "ask_rihma": ask_rihma,
            "request_action": request_action, "action_status": action_status}
