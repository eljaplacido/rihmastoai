"""The cockpit's routes for knowledge given to the agents, compression findings filed and what Rihmasto captured.

Mixed into cockpit/context_routes.py ``ContextRoutes``; its ``ROUTES`` are added to that module's, so
cockpit/server.py is unchanged (docs/guides/context-and-data.md, docs/guides/alignment.md).

What the team told agents (kernel/context_knowledge.py, FR-CTX1-AC-9), this project only:

- ``GET /api/projects/<pid>/context/knowledge``: every note, retired ones said so, and the brief's section;
- ``GET /api/projects/<pid>/context/knowledge/draft?term=``: do the agents know this term, and a note drafted from
  the record that holds it (a credential refused);
- ``POST /api/projects/<pid>/context/knowledge`` ``{term, text, surfaces?, source?, reason?}``: a note given,
  signed by a developer, product owner, business owner or IT;
- ``POST /api/projects/<pid>/context/knowledge/<K-n>/retire`` ``{reason?}``: a note no longer given, signed.

Compression findings (kernel/context_findings.py, FR-CTX1-AC-10): ``POST /api/context/findings/file`` ``{group}``
files one group as a change on Rihmasto's own project, signed by any persona; a second file says the change it is.

What Rihmasto captured (kernel/capture_checklist.py, FR-CAP1): ``GET /api/projects/<pid>/capture``: per context
area, captured, proposed, missing or not measured, with its next step. Reads write nothing.
"""

from __future__ import annotations

from typing import Any

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
ROUTES = [
    ("GET", rf"/api/projects/{PID}/context/knowledge", "get_context_knowledge"),
    ("GET", rf"/api/projects/{PID}/context/knowledge/draft", "get_context_knowledge_draft"),
    ("POST", rf"/api/projects/{PID}/context/knowledge", "post_context_knowledge"),
    ("POST", rf"/api/projects/{PID}/context/knowledge/(?P<kid>K-\d{{1,6}})/retire", "post_context_knowledge_retire"),
    ("POST", r"/api/context/findings/file", "post_context_findings_file"),
    ("GET", rf"/api/projects/{PID}/capture", "get_capture"),
]
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


NOT_HERE = ("Rihmasto's own records have no agents of their own to give knowledge to, nor context to capture: "
            "open a project")


def _product(project: Any) -> Any:
    if project.pid.startswith("_"):
        raise _error(400, NOT_HERE)
    return project


def _not_here(pid: str, **empty: Any) -> Reply:
    """A read of Rihmasto's own project: not applicable, said so (every read answers; writes are refused)."""
    return 200, {"project": pid, "applies": False, "why": NOT_HERE, **empty}


class ContextKnowledgeRoutes:
    """Mixed into ContextRoutes: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_context_knowledge(self, pid: str, **_: object) -> Reply:
        from kernel import context_knowledge

        if pid.startswith("_"):
            return _not_here(pid, notes=[], active=0, scope=context_knowledge.SCOPE)
        return 200, context_knowledge.view(_product(self._project(pid)))

    def get_context_knowledge_draft(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import context_chat, context_knowledge

        if pid.startswith("_"):
            return _not_here(pid, term=str(query.get("term") or "")[:200], text="", in_packs=[], in_records=[])
        project = _product(self._project(pid))
        if not str(query.get("term") or "").strip():       # nothing asked yet: said so, as every read answers
            return 200, {"project": pid, "term": "", "text": "", "in_packs": [], "in_records": [], "refused": None,
                         "why": "name the term to check", "surfaces": list(context_knowledge.DEFAULT_SURFACES)}
        got = context_knowledge.draft(project, str(query.get("term") or "")[:200])
        known = context_chat.known_where(self.factory, project, got["term"])
        known.pop("_built", None)       # the packs themselves: only where the term is is said
        return 200, got | known | {"surfaces": list(context_knowledge.DEFAULT_SURFACES)}

    def post_context_knowledge(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import context_knowledge

        project = _product(self._project(pid))
        person, persona = self._who(body, pid)
        note = context_knowledge.add(project, term=str(body.get("term") or ""), text=str(body.get("text") or ""),
                                     surfaces=body.get("surfaces"), source=body.get("source") or None,
                                     reason=str(body.get("reason") or ""), person=person, persona=persona)
        return 201, {"note": note, "preview": "\n".join(context_knowledge.lines(context_knowledge.given(project)))}

    def post_context_knowledge_retire(self, pid: str, kid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import context_knowledge

        project = _product(self._project(pid))
        person, persona = self._who(body, pid)
        try:
            note = context_knowledge.retire(project, kid, person=person, persona=persona,
                                            reason=str(body.get("reason") or ""))
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
        return 200, {"note": note}

    def post_context_findings_file(self, body: dict[str, Any], **_: object) -> Reply:
        from kernel import context_findings
        from kernel.learn import FACTORY_PID

        person, persona = self._who(body, FACTORY_PID)
        group = str(body.get("group") or "").strip()
        if not group:
            raise _error(400, "name the group to file (CF-...)")
        try:
            out = context_findings.file_group(self.factory, group, person=person, persona=persona)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
        return (200 if out["already"] else 201), out

    def get_capture(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import capture_checklist

        if pid.startswith("_"):
            return _not_here(pid, areas=[], line=NOT_HERE + ".", scope="this project")
        project = _product(self._project(pid))
        persona = str(query.get("persona") or "")[:40] or None
        return 200, capture_checklist.checklist(self.factory, project, persona=persona)


__all__ = ["ROUTES", "ContextKnowledgeRoutes"]
