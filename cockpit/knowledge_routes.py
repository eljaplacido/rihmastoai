"""The cockpit's routes for what each agent knows, how fresh and how deep, across projects (FR-CTX2,
docs/guides/context-and-data.md). Mixed into cockpit/context_routes.py ``ContextRoutes``; its ``ROUTES`` are added
to that module's, so cockpit/server.py is unchanged. Every route reads and writes nothing:

- ``GET /api/projects/<pid>/context/reach?persona=``: kinds of knowledge x context packs (kernel/context_reach.py),
  names, sizes and paths only;
- ``GET /api/projects/<pid>/context/lanes``: a lane per source with its reads, commits since each read and the
  repository's lane (kernel/context_lanes.py);
- ``GET /api/projects/<pid>/context/depth``: how deep its folder was read (kernel/context_depth.py), and
  ``.../context/depth/files?action=&offset=``: one segment's files, a page at a time (the first segment when no
  action is named, 400 for an unknown one);
- ``GET /api/context/coverage?archived=&persona=``: knowledge coverage across projects (kernel/context_coverage.py).
"""

from __future__ import annotations

from typing import Any

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
ROUTES = [
    ("GET", rf"/api/projects/{PID}/context/reach", "get_context_reach"),
    ("GET", rf"/api/projects/{PID}/context/lanes", "get_context_lanes"),
    ("GET", rf"/api/projects/{PID}/context/depth", "get_context_depth"),
    ("GET", rf"/api/projects/{PID}/context/depth/files", "get_context_depth_files"),
    ("GET", r"/api/context/coverage", "get_context_coverage"),
]
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


class KnowledgeRoutes:
    """Mixed into ContextRoutes: it has ``factory``, ``_project`` and ``_viewer``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _viewer(self, query: dict[str, Any], pid: str) -> str | None:  # pragma: no cover - ContextRoutes' own
        raise NotImplementedError

    def get_context_reach(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import context_explain, context_reach

        project = self._project(pid)
        persona = self._viewer(query, pid)
        out = context_reach.reach(self.factory, project, persona=persona)
        n = len(out["gaps"])
        do = (f"Press a {'held' if n else 'given'} cell to see where it is kept and why it is or is not given."
              + (" Ask Rihma how to give it." if n else ""))
        return 200, out | {"explain": context_explain.with_why({"tells": out["line"], "do": do}, persona,
                                                               "cx-reach")}

    def get_context_lanes(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import context_explain, context_lanes

        project = self._project(pid)
        out = context_lanes.lanes(project)
        behind = [r for r in out["rows"] if r.get("commits_since")]
        do = ("Press a behind lane to read its source again, signed." if behind else
              "Press a read to open its ledger record; a lane opens its source.")
        return 200, out | {"explain": context_explain.with_why({"tells": out["line"], "do": do},
                                                               self._viewer(query, pid), "cx-lanes")}

    def get_context_depth(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import context_depth, context_explain

        project = self._project(pid)
        out = context_depth.depth(project)
        step = out["how"][-1]["label"] if out.get("how") else "No action needed."
        return 200, out | {"project": pid, "explain": context_explain.with_why(
            {"tells": out["said"], "do": f"Press a segment to list its files. {step}." if out["state"] == "read"
             else step}, self._viewer(query, pid), "cx-depth")}

    def get_context_depth_files(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel import context_depth

        project = self._project(pid)
        raw = str(query.get("offset") or "0")
        try:
            return 200, context_depth.files(project, str(query.get("action") or context_depth.ACTIONS[0]),
                                            offset=int(raw) if raw.isdigit() else 0)   # none named: the first
        except ValueError as exc:
            raise _error(400, str(exc)) from None

    def get_context_coverage(self, query: dict[str, Any], **_: object) -> Reply:
        from kernel import context_coverage, context_explain
        from kernel.people import PERSONAS

        persona = str(query["persona"]) if query.get("persona") in PERSONAS else None
        archived = str(query.get("archived") or "").lower() in ("1", "true", "yes")
        out = context_coverage.coverage(self.factory, persona, archived=archived)
        with_gaps = next((t["value"] for t in out["tiles"] if t["key"] == "gaps"), 0)
        do = ("Press a gap to open the project's row of what each agent knows." if with_gaps else
              "Nothing held is kept from an agent that needs it: no action needed.")
        return 200, out | {"explain": context_explain.with_why({"tells": out["line"], "do": do}, persona,
                                                               "data-coverage")}


__all__ = ["ROUTES", "KnowledgeRoutes"]
