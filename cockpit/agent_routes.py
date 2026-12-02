"""The cockpit's route for "AI tools in this project" and "Work on it from your IDE" (FR-AGC1, kernel/ide.py).

A read: how the project's AI tools are set up, read from its committed revision (an adopted project's main,
an attached repository's branch) and never run; ready-to-paste MCP configuration pointing at Rihmasto's own
MCP server; how a developer's change comes back; and the section a person pastes into their own AGENTS.md or
CLAUDE.md. It records nothing and writes nothing, here or in the person's folder.

What each coding agent is given, now against what it should be, and who did what (FR-AGR1, FB-0014):

- ``GET /api/projects/<pid>/agent-rules``: the project's rules per source and per agent, Rihmasto's record against
  the code, the drift, the sessions per agent with their swarm lanes (kernel/agent_rules_view.py ``view``);
- ``POST /api/projects/<pid>/agent-rules/record``: Rihmasto records the rules from the code, signed: it writes its
  own ``agent_context.json`` and logs ``agent_context_read`` with who asked; nothing in the project's folders;
- ``GET /api/projects/<pid>/who-did?window=&actor=``: the people and agents who acted in the window, or one of
  them with their records, each a ledger id the drill drawer opens (kernel/who_did.py).
"""

from __future__ import annotations

import re
from typing import Any

from kernel import agent_rules_score  # noqa: F401  (registers the agent context area's scorecard and fixes)
from kernel import agent_rules_view, who_did
from kernel import ide as kide
from kernel.learn import FACTORY_PID
from kernel.people import PERSONAS, is_person

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
ROUTES = [("GET", rf"/api/projects/{PID}/ai-tools", "get_ai_tools"),
          ("GET", rf"/api/projects/{PID}/agent-rules", "get_agent_rules"),
          ("POST", rf"/api/projects/{PID}/agent-rules/record", "post_agent_rules_record"),
          ("GET", rf"/api/projects/{PID}/who-did", "get_who_did")]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


class AgentContextRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``identity`` and ``_project``."""

    factory: Any
    identity: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_ai_tools(self, pid: str, query: dict, **_: Any) -> tuple[int, dict[str, Any]]:
        project = self._project(pid)
        persona = query.get("persona") if query.get("persona") in PERSONAS else "developer"
        name = self.identity.name if self.identity is not None else (query.get("person") or "").strip()[:200]
        out = kide.view(project, name=name if name and is_person(name) else None, persona=persona)
        if out.get("applies"):      # the agent observability hub's hooks, by file names (kernel/agentobs, FR-OBS1)
            from kernel.agentobs.feeds import catalogue_entry

            out["agent_observability"] = catalogue_entry(self.factory, project)
        return 200, out

    def get_agent_rules(self, pid: str, **_: Any) -> tuple[int, dict[str, Any]]:
        """What each coding agent is given on the project, now against what it should be, with the changes already
        handed to an agent and still open; records nothing."""
        return 200, agent_rules_view.view(self._project(pid))

    def post_agent_rules_record(self, pid: str, body: dict[str, Any], **_: Any) -> tuple[int, dict[str, Any]]:
        """Record the project's agent rules from the code, signed; recorded with who asked."""
        from cockpit import server

        project = self._project(pid)
        person, persona = self._who(body, pid)
        server._require_person(person, persona)
        try:
            out = agent_rules_view.record(project, person=person, persona=persona)
        except ValueError as exc:
            raise _error(409, str(exc)) from None
        agent_rules_score.forget(pid)
        return 200, out

    def get_who_did(self, pid: str, query: dict[str, Any], **_: Any) -> tuple[int, dict[str, Any]]:
        """Who acted on the project in a window, or one of them with their records; records nothing."""
        project = self._project(pid)
        window = str(query.get("window") or "7d")
        try:
            if query.get("actor"):
                return 200, who_did.records(project, str(query["actor"])[:200], window)
            return 200, who_did.actors(project, window)
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        except KeyError as exc:
            raise _error(404, str(exc.args[0]) if exc.args else "no such actor") from None
