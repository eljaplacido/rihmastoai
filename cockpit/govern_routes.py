"""The cockpit's routes for governance and delivery (FR-GOV1; kernel/govern.py and its readers).

Reads write nothing:

- ``GET /api/govern``: every project now against what it should be, one column per governance area (the
  scorecard's ``govern`` area), the platform's mode per area, and each area's line across the projects;
- ``GET /api/projects/{pid}/govern`` (``?area=``): one project's areas, or one, each with its mode, its items (now,
  should, state, evidence, record, file) and the fix Rihma suggests for each as the suggestion hub serves it;
- ``GET /api/projects/{pid}/govern/trace`` (``?ref=FB-0011`` or a commit): the delivery trace, report to running,
  each hop with its record and the ledger steps that name it;
- ``GET /api/projects/{pid}/govern/ledger`` (``?kind=&who=&q=&limit=&before=``): the ledger as evidence, filterable,
  each record with what it signed, and the anchors with their check.

Writes are a person's, signed:

- ``POST /api/govern/mode {area, mode, project?, reason?}``: audit or enforce an area, on a project or (no project)
  as the platform's default;
- ``POST /api/projects/{pid}/ledger/anchor``: anchor the ledger's head now.
"""

from __future__ import annotations

from typing import Any

from kernel import govern as g
from kernel import govern_ledger, govern_trace
from kernel import govern_scorecard  # noqa: F401  (registers the governance area and its fixes, FR-GOV1)
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
ROUTES = [
    ("GET", r"/api/govern", "get_govern"),
    ("POST", r"/api/govern/mode", "post_govern_mode"),
    ("GET", rf"/api/projects/{PID}/govern", "get_project_govern"),
    ("GET", rf"/api/projects/{PID}/govern/trace", "get_govern_trace"),
    ("GET", rf"/api/projects/{PID}/govern/ledger", "get_govern_ledger"),
    ("POST", rf"/api/projects/{PID}/ledger/anchor", "post_ledger_anchor"),
]
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _text(query: dict[str, Any], key: str, limit: int = 120) -> str | None:
    value = str(query.get(key) or "").strip()
    return value[:limit] or None


def _number(query: dict[str, Any], key: str, default: int | None, most: int) -> int | None:
    raw = str(query.get(key) or "")
    return min(most, int(raw)) if raw.isdigit() and len(raw) < 10 else default


class GovernRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_who`` and ``_project``."""

    factory: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _govern_signer(self, body: dict[str, Any], pid: str) -> tuple[str, str]:
        from cockpit import server

        person, persona = self._who(body, pid)
        server._require_person(person, persona)
        return person, persona

    def get_govern(self, query: dict[str, Any], **_: object) -> Reply:
        from kernel import scorecard
        from kernel.learn import factory_project

        persona = _text(query, "persona", 30)
        grid = scorecard.recent(self.factory, govern_scorecard.AREA, persona=persona)
        home = factory_project(self.factory, create=False)
        lines = []
        for key, meta in g.AREAS.items():
            bad = [r for r in grid["rows"] if (r["cells"].get(key) or {}).get("state") in g.PROBLEM]
            lines.append({"area": key, "title": meta["title"], "question": meta["question"], "view": meta["view"],
                          "problems": len(bad), "projects": sum(1 for r in grid["rows"]
                                                                if (r["cells"].get(key) or {}).get("state") != "na"),
                          "mode": g.mode(self.factory, home, key)})
        return 200, {**grid, "areas_said": lines, "modes": list(g.MODES), "mode_words": g.MODE_WORDS}

    def get_project_govern(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        only = _text(query, "area", 30)
        if only and only not in g.AREAS:
            raise _error(404, f"no governance area {only!r}; the areas are {', '.join(g.AREAS)}")
        own = ("ledger", "delivery")       # Rihmasto's own records: its record of events and its feedback's trace
        keys = [only] if only else list(own if pid == FACTORY_PID else g.AREAS)
        areas = [g.area(self.factory, project, k) for k in keys if pid != FACTORY_PID or k in own]
        found = govern_scorecard.resolve(self.factory, project, [r for a in areas for r in a["items"]])
        return 200, {"project": pid, "title": project.meta.get("title") or pid, "areas": areas, "fixes": found,
                     "modes": list(g.MODES), "mode_words": g.MODE_WORDS, "setters": list(g.SETTERS)}

    def get_govern_trace(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        try:
            t = govern_trace.trace(self.factory, project, _text(query, "ref", 64), deep=True)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
        t["fixes"] = govern_scorecard.resolve(self.factory, project, t["hops"])
        return 200, t

    def get_govern_ledger(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        out = govern_ledger.rows(project, kind=_text(query, "kind", 60), who=_text(query, "who", 80),
                                 words=_text(query, "q", 80), actor=_text(query, "actor", 20),
                                 limit=_number(query, "limit", govern_ledger.LIMIT, govern_ledger.MAX_LIMIT) or 1,
                                 before=_number(query, "before", None, 10**9),
                                 seq=_number(query, "seq", None, 10**9))
        return 200, {**out, "title": project.meta.get("title") or pid, "anchors": govern_ledger.anchors(project)}

    def post_govern_mode(self, body: dict[str, Any], **_: object) -> Reply:
        pid = str(body.get("project") or "").strip() or None
        project = self._project(pid) if pid and pid != FACTORY_PID else None
        person, persona = self._govern_signer(body, pid or FACTORY_PID)
        area, wanted = str(body.get("area") or ""), str(body.get("mode") or "")
        out = g.set_mode(self.factory, project, area, wanted, person=person, persona=persona,
                         reason=str(body.get("reason") or ""))
        scope = "the platform's default" if project is None else project.meta.get("title") or pid
        out["said"] = f"{g.AREAS[area]['title']}: {out['mode']['label'].lower()} for {scope}."
        return 200, out

    def post_ledger_anchor(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        person, persona = self._govern_signer(body, pid)
        out = govern_ledger.anchor(project, person=person, persona=persona)
        g.clear_cache()
        return 201, out


__all__ = ["GovernRoutes", "ROUTES"]
