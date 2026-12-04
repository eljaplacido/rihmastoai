"""The cockpit's routes for the data and context layer (FR-CTX1, docs/guides/context-and-data.md).

Reads write nothing:

- ``GET /api/projects/<pid>/context-map``: the context map and every pack in one row each;
- ``GET /api/projects/<pid>/context/pack?pack=&persona=&target=&question=``: one pack, part by part. Its content
  is shown only to a persona that may see it (with access enforced, one granted on the project), and anything of
  the holdout custody never;
- ``GET /api/projects/<pid>/context/audit``: the project's compression audit;
- ``GET /api/context/health``: the factory's Context health per role, the findings and what FR-CTX1 compressed;
- ``GET /api/data``: the factory home's stores, ledgers and their integrity, retention and what can be cleaned.

Where each project's knowledge comes from, and every number traced to its records (FR-DAT1, FB-0018):

- ``GET /api/data/sources``: every project's sources on the scorecard (area ``data``), with the sentence of what it
  tells and what to do;
- ``GET /api/projects/<pid>/data/sources`` and ``.../data/source?source=<id>``: one project's sources, or one source
  with the ledger records that read it, its file's record (custody-safe) and the fix; own plans not mapped yet also
  say what Rihma finds to map (read from the repository only here, on a click);
- ``GET /api/projects/<pid>/trail?ref=<id>``: a record by its id, its file and its ledger trail (with no id: what
  ids look like);
- ``GET /api/projects/<pid>/records?kind=&state=``: the records behind a count;
- ``GET /api/projects/<pid>/ledger/recent?kind=&limit=``: a ledger's latest records;
- ``GET /api/data/store?store=<name>``: a store's largest entries (the largest store's, with no name), its
  retention and what can be cleaned.

Each card's sentences carry why it matters for the persona asked (``?persona=``, kernel/context_explain.py,
FR-DAT1-AC-9). What each agent knows, how fresh, how deep and across projects (FR-CTX2) is read by the routes of
cockpit/knowledge_routes.py, mixed in here.

Writes are signed by a person and persona as the other write routes are, and recorded in Rihma's own ledger:
``POST /api/data/cleanup`` proposes a clean-up, ``POST /api/data/cleanup/<CU-id>/apply`` carries one out.
``POST /api/data/demo-marker/retire`` retires a demo marker left over in a real home (kernel/demo_home.py ``retire``:
renamed, never deleted), pressed by a person on Data and context, never on its own.
``POST /api/projects/<pid>/data/sync`` syncs an adopted project's code from where it lives (kernel/adopt.py
``sync``: a fetch, main is not moved), recorded in the project's ledger with who asked.
"""

from __future__ import annotations

from typing import Any

from cockpit.context_knowledge_routes import ROUTES as GIVEN_ROUTES
from cockpit.context_knowledge_routes import ContextKnowledgeRoutes
from cockpit.knowledge_routes import ROUTES as KNOWLEDGE_ROUTES
from cockpit.knowledge_routes import KnowledgeRoutes
from kernel import (
    context_audit,
    context_explain,  # each card's sentence and why it matters per persona (FR-DAT1-AC-9)
    context_findings,  # the audit's findings grouped by kind and pack, each filed once (FR-CTX1-AC-10)
    context_map,
    context_packs,
    context_parts,
    data_scorecard,  # noqa: F401  (registers the data area's scorecard and fixes, FR-DAT1)
    data_sources,
    data_stores,
    record_trail,
)

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
ROUTES = [
    ("GET", rf"/api/projects/{PID}/context-map", "get_context_map"),
    ("GET", rf"/api/projects/{PID}/context/pack", "get_context_pack"),
    ("GET", rf"/api/projects/{PID}/context/audit", "get_context_audit"),
    ("GET", r"/api/context/health", "get_context_health"),
    ("GET", r"/api/data", "get_data"),
    ("POST", r"/api/data/cleanup", "post_data_cleanup"),
    ("POST", r"/api/data/cleanup/(?P<cid>CU-\d{1,6})/apply", "post_data_apply"),
    ("POST", r"/api/data/demo-marker/retire", "post_demo_retire"),
    ("GET", r"/api/data/sources", "get_data_sources"),
    ("GET", rf"/api/projects/{PID}/data/sources", "get_project_data_sources"),
    ("GET", rf"/api/projects/{PID}/data/source", "get_project_data_source"),
    ("GET", rf"/api/projects/{PID}/trail", "get_record_trail"),
    ("GET", rf"/api/projects/{PID}/records", "get_records"),
    ("GET", rf"/api/projects/{PID}/ledger/recent", "get_ledger_recent"),
    ("GET", r"/api/data/store", "get_data_store"),
    ("POST", rf"/api/projects/{PID}/data/sync", "post_data_sync"),
    *KNOWLEDGE_ROUTES,   # what each agent knows, how fresh, how deep, across projects (FR-CTX2)
    *GIVEN_ROUTES,   # knowledge given to the agents, findings filed, what was captured (FR-CTX1-AC-9/10, FR-CAP1)
]
MAX_RECORD_CHARS = 20000   # a source's file shown in the drawer is cut here, and says so
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _asked(query: dict[str, Any]) -> str | None:
    """The persona a page is read as, for the sentences of why it matters (never for what is shown)."""
    from kernel.people import PERSONAS

    return str(query["persona"]) if query.get("persona") in PERSONAS else None


class ContextRoutes(KnowledgeRoutes, ContextKnowledgeRoutes):
    """Mixed into the cockpit's Api: it has ``factory``, ``access``, ``identity``, ``_project`` and ``_who``."""

    factory: Any
    access: Any
    identity: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _viewer(self, query: dict[str, Any], pid: str) -> str | None:
        """The persona whose view a read shows: as asked, and with access enforced only one granted on ``pid``."""
        persona = query.get("persona") or None
        if persona is None or not getattr(self.access, "enforced", False):
            return persona
        from kernel import access as kaccess

        granted = kaccess.personas(self.access, self.identity, pid) if self.identity is not None else []
        return persona if persona in granted else None

    def get_context_map(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        persona = self._viewer(query, pid)
        rows, measured_at, refreshing = context_packs.rows(self.factory, project, persona=persona)
        m = context_map.context_map(self.factory, project)
        return 200, {"map": m, "packs": rows, "persona": persona, "measured_at": measured_at,
                     "refreshing": refreshing, "explain": context_explain.cards(m, rows, None, _asked(query))}

    def get_context_pack(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        from kernel.custody import held_strings

        project = self._project(pid)
        pack = str(query.get("pack") or "assistant")
        persona = self._viewer(query, pid)
        try:
            built = context_packs.build(self.factory, project, pack, target=query.get("target") or None,
                                        persona=persona, question=(query.get("question") or "")[:2000] or None)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
        except context_packs.Unavailable as exc:
            return 200, {"id": pack, "label": context_packs.LABELS.get(pack, pack), "unavailable": str(exc)}
        held = held_strings(self.factory.holdouts_dir, self.factory.projects_dir)
        out = context_parts.shown(built, persona, held)
        for o in out.get("outputs") or []:
            o["content"] = o["content"] if out["content_shown"] else None
        return 200, out

    def get_context_audit(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        self._project(pid)
        doc = context_audit.audit(self.factory, pid, commands=False)
        grouped = context_findings.groups(doc, context_findings.filed(self.factory))   # FR-CTX1-AC-10
        return 200, doc | {"explain": context_explain.findings(doc, _asked(query)), "groups": grouped}

    def get_context_health(self, query: dict[str, Any], **_: object) -> Reply:
        doc = context_audit.audit(self.factory, commands=False)
        out = {k: doc[k] for k in ("health", "findings", "counts", "fixes", "tokens", "measured_at", "refreshing")} | {
            "projects": [{k: p[k] for k in ("project", "title")} for p in doc["projects"]],
            "groups": context_findings.groups(doc, context_findings.filed(self.factory))}   # FR-CTX1-AC-10
        return 200, out | {"explain": context_explain.health(out, _asked(query))}

    def get_data(self, query: dict[str, Any], **_: object) -> Reply:
        d = data_stores.view(self.factory)
        return 200, d | {"explain": context_explain.with_why(d["explain"], _asked(query))}

    def post_data_cleanup(self, body: dict[str, Any], **_: object) -> Reply:
        from kernel.learn import FACTORY_PID

        person, persona = self._who(body, FACTORY_PID)
        return 201, {"proposal": data_stores.propose_cleanup(self.factory, person=person, persona=persona)}

    def post_demo_retire(self, body: dict[str, Any], **_: object) -> Reply:
        """Retire a demo marker left over in a home that holds projects of its own, signed (FR-AOP3)."""
        from kernel import demo_home
        from kernel.learn import FACTORY_PID

        person, persona = self._who(body, FACTORY_PID)
        try:
            return 200, {"retired": demo_home.retire(self.factory, person=person, persona=persona)}
        except FileNotFoundError as exc:
            raise _error(404, str(exc)) from None

    # -- where each project's knowledge comes from, and every number traced (FR-DAT1) --------------------------

    def get_data_sources(self, query: dict[str, Any], **_: object) -> Reply:
        from kernel import scorecard
        from kernel.people import PERSONAS

        persona = str(query["persona"]) if query.get("persona") in PERSONAS else None
        summary = data_sources.summary(self.factory)
        why = context_explain.with_why({}, persona, "data-sources")
        return 200, {"grid": scorecard.recent(self.factory, area="data", persona=persona),
                     "tells": summary["tells"], "do": summary["do"], "why": why["why"], "persona": why["persona"],
                     "levels": summary["levels"],
                     "with_problems": summary["with_problems"], "fixable": summary["fixable"],
                     "projects": summary["projects"]}

    def get_project_data_sources(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        rows = data_sources.sources(project)
        bad = [r for r in rows if r["state"] in ("look", "gap", "failing", "not_measured")]
        title = project.meta.get("title") or pid
        tells = (f"Where Rihma's knowledge of {title} comes from and when each was read: {len(rows)} sources, "
                 f"{len(bad)} old, behind or missing.")
        do = ("Press a row to see its record and trail; read the old ones again with one click." if bad else
              "Everything is read and current: no action needed.")
        return 200, {"project": pid, "sources": rows} | context_explain.with_why({"tells": tells, "do": do},
                                                                                 _asked(query), "cx-sources")

    def _source_record(self, project: Any, row: dict[str, Any]) -> tuple[str | None, Any]:
        """The file a source keeps (the first one named), custody-safe and cut to MAX_RECORD_CHARS."""
        import json

        from kernel.custody import held_strings, redact

        first = str(row.get("file") or "").split(",")[0].strip()
        if not first.endswith(".json") or "*" in first:
            return first or None, None
        doc = project.read(first, None)
        if doc is None:
            return first, None
        safe = redact(doc, held_strings(self.factory.holdouts_dir, self.factory.projects_dir))
        text = json.dumps(safe, ensure_ascii=False)
        if len(text) > MAX_RECORD_CHARS:
            return first, {"cut": f"{len(text):,} characters; the first {MAX_RECORD_CHARS:,} are shown",
                           "start": text[:MAX_RECORD_CHARS]}
        return first, safe

    def get_project_data_source(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        sid = str(query.get("source") or "") or data_sources.sources(project)[0]["id"]
        try:
            row = data_sources.one(project, sid)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
        src = data_sources.BY_ID[sid]
        file, rec = self._source_record(project, row)
        out = {"project": pid, "title": project.meta.get("title") or pid, "source": row, "file": file,
               "record": rec, "trail": record_trail.of_kinds(project, src.reads) if src.reads else
               record_trail.recent(project, limit=12)}
        if sid == "own_plans" and row.get("unmapped"):
            out["proposals"] = self._own_proposals(project)
        from kernel.context_drift import drift  # commits since this source was read (FR-CTX2-AC-2)
        out["drift"] = ((drift(project).get("sources") or {}).get(sid) or {}).get("said")
        return 200, out

    @staticmethod
    def _own_proposals(project: Any) -> dict[str, Any]:
        """What Rihma finds to map as the project's own plans, read from its repository (on this click only)."""
        from kernel import native_sources

        if not native_sources.applies(project):
            return {"items": [], "why": "it has no repository of its own to read plans from"}
        try:
            found = native_sources.proposals(project)
        except Exception as exc:  # noqa: BLE001 - a repository that cannot be read is said, never a 500
            return {"items": [], "why": f"its repository could not be read ({type(exc).__name__})"}
        items = [{"key": p.get("key"), "kind": p.get("kind"), "glob": p.get("glob"), "count": p.get("files"),
                  "label": p.get("why") or p.get("kind")} for p in found.get("proposals") or []]
        return {"items": items[:8], "why": "" if items else "nothing in its code looks like plans, findings, tasks "
                                                             "or test results"}

    def get_record_trail(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        ref = str(query.get("ref") or "").strip()
        if not ref:
            return 200, {"ref": None, "said": record_trail.LOOKS, "trail": []}
        try:
            out = record_trail.record(project, ref)
            return 200, out | {"fix": __import__("kernel.record_fix", fromlist=["fix"]).fix(project, out)}   # DAT1-8
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None

    def get_records(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        try:
            return 200, record_trail.records(project, str(query.get("kind") or ""), query.get("state") or None)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None

    def get_ledger_recent(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        raw = str(query.get("limit") or "20")
        limit = min(100, int(raw)) if raw.isdigit() else 20
        rows = record_trail.recent(project, kind=str(query.get("kind") or "") or None, limit=limit)
        led = project.ledger()
        return 200, {"project": pid, "title": project.meta.get("title") or pid, "records": rows,
                     "ledger": context_map.ledger_state(led.path, led.records())}

    def get_data_store(self, query: dict[str, Any], **_: object) -> Reply:
        store = str(query.get("store") or "") or max(data_stores.stores(self.factory, outside=False),
                                                       key=lambda r: r["bytes"], default={"store": ""})["store"]
        try:
            return 200, data_stores.store_detail(self.factory, store)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None

    def post_data_sync(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        """Sync an adopted project's code from where it lives, signed; recorded with who asked."""
        from cockpit import server
        from kernel import adopt

        project = self._project(pid)
        person, persona = self._who(body, pid)
        server._require_person(person, persona)
        if not adopt.is_adopted(project):
            raise _error(409, f"{project.meta.get('title') or pid} was built here: there is no upstream to sync")
        out = adopt.sync(project, timeout=120, asked=True)          # a person's Sync always tries
        project.log("data_source_reread", {"source": "repository", "person": person, "persona": persona,
                                           "verdict": out.get("verdict"), "new_commits": out.get("new_commits")})
        said = (f"synced: {data_sources.plural(int(out.get('new_commits') or 0), 'new commit')} since it was "
                f"brought in, {data_sources.plural(int(out.get('files_changed') or 0), 'file')} changed"
                if out.get("verdict") == "passed" else
                str(out.get("reason") or "not measured"))
        return 200, {"verdict": out.get("verdict"), "said": said, "card": out.get("card"),
                     "tone": "good" if out.get("verdict") == "passed" else "warning",     # not measured is no success
                     "source": data_sources.one(project, "repository")}

    def post_data_apply(self, cid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel.learn import FACTORY_PID

        person, persona = self._who(body, FACTORY_PID)
        try:
            return 200, {"proposal": data_stores.apply_cleanup(self.factory, cid, person=person, persona=persona)}
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
