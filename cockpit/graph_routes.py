"""The cockpit's routes for the Knowledge graph (kernel/graph_view.py, FR-GRV1).

- ``GET /api/projects/<pid>/graph?kinds=&rels=&states=&window=&q=&focus=&hops=&issues=&limit=&audience=``: one
  project's graph, filtered. With access enforced, only for an identity that holds a persona on the project.
- ``GET /api/graph?projects=a,b&...``: every project's graph in one view (with access enforced, only the projects
  the identity holds a persona on).
- ``GET /api/graph/prefs?person=&scope=<pid or *>``: a person's saved graph views for a project (or for the page
  across projects) and the mode they open in; the defaults when nothing is saved.
- ``GET /api/projects/<pid>/graph/node?id=<node>`` (FR-GRV2): one node in depth (kernel/graph_node.py): every
  link it has, what it rests on and what rests on it, and its trail in the ledger. Access as for the graph.
- ``POST /api/projects/<pid>/graph/groups`` (FR-GRV2): name a group of the graph's nodes (kernel/graph_groups.py),
  signed, recorded as ``group_named`` in the project's ledger.
- ``PUT /api/graph/prefs``: save them (``presets``: at most MAX_PRESETS named filter queries, each with the clusters
  it opens, ``expand``, and the nodes dragged into place, ``pins``, FR-GRV3; ``add_preset``: one view added to those
  already saved, as Ask Rihma's ``save_graph_view`` sends it; ``mode``: graph, table or auto), or ``reset`` them.
  Signed by a named person, kept in the cockpit's own folder (``_cockpit/graph_views/``) as a layout is, and never in
  any project's ledger: a view is a preference, not a record.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl

from kernel import graph_view as kview
from kernel.store import read_json, write_json

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
ROUTES = [
    ("GET", r"/api/graph", "get_graph"),
    ("GET", r"/api/graph/prefs", "get_graph_prefs"),
    ("PUT", r"/api/graph/prefs", "put_graph_prefs"),
    ("GET", r"/api/projects/" + PID + r"/graph", "get_project_graph"),
    ("GET", r"/api/projects/" + PID + r"/graph/node", "get_project_graph_node"),
    ("POST", r"/api/projects/" + PID + r"/graph/groups", "post_project_graph_groups"),
]
# The Knowledge graph widget a person pins to Home (cockpit/server.py WIDGETS): a slice, read by itself.
WIDGET = ("Knowledge graph", "graph",
          "A slice of a project's knowledge graph: what traces to what, and what has no test?")
MODES = ("auto", "graph", "trace", "table")     # graph: the organic map (FR-GRV2); trace: the columns
MAX_PRESETS, MAX_NAME, MAX_QUERY = 20, 60, 600
MAX_EXPAND, MAX_CLUSTER_ID, MAX_PINS, MAX_NODE_ID, MAX_XY = 20, 200, 200, 300, 1e6
ALL = "*"
DEFAULT = {"mode": "auto", "presets": [], "default_preset": None}
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value.strip()) > limit:
        raise _error(400, f"{key} is text of at most {limit} characters")
    return value.strip()


def _expand(name: str, raw: Any) -> list[str]:
    """The clusters a saved view opens: at most MAX_EXPAND cluster ids, each plain text of at most MAX_CLUSTER_ID."""
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_EXPAND or not all(
            isinstance(c, str) and 0 < len(c) <= MAX_CLUSTER_ID for c in raw):
        raise _error(400, f"saved view {name!r}: expand is a list of at most {MAX_EXPAND} cluster ids")
    return list(dict.fromkeys(raw))


def _xy(v: Any) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            and -MAX_XY <= v <= MAX_XY)


def _pins(name: str, raw: Any) -> dict[str, list[float]]:
    """The nodes a saved view keeps in place: {node id: [x, y]}, at most MAX_PINS, finite numbers within MAX_XY."""
    if raw is None:
        return {}
    if not isinstance(raw, dict) or len(raw) > MAX_PINS:
        raise _error(400, f"saved view {name!r}: pins is an object of at most {MAX_PINS} nodes")
    out: dict[str, list[float]] = {}
    for nid, at in raw.items():
        if not (isinstance(nid, str) and 0 < len(nid) <= MAX_NODE_ID and isinstance(at, list) and len(at) == 2
                and all(_xy(v) for v in at)):
            raise _error(400, f"saved view {name!r}: each pin is a node id and two numbers [x, y] within "
                              f"{MAX_XY:.0e}")
        out[nid] = [round(float(at[0]), 1), round(float(at[1]), 1)]
    return out


def _preset(p: Any, taken: set[str]) -> dict[str, Any]:
    if not isinstance(p, dict):
        raise _error(400, "each saved view is an object with a name and a query")
    name, query = _text(p, "name", MAX_NAME), _text(p, "query", MAX_QUERY).lstrip("?")
    if not name or name in taken:
        raise _error(400, "each saved view has a name of its own")
    try:
        kview.parse_filters(dict(parse_qsl(query)))
    except ValueError as exc:
        raise _error(400, f"saved view {name!r}: {exc}") from None
    out: dict[str, Any] = {"name": name, "query": query}
    expand, pins = _expand(name, p.get("expand")), _pins(name, p.get("pins"))
    if expand:
        out["expand"] = expand
    if pins:
        out["pins"] = pins
    return out


def check_presets(raw: Any) -> list[dict[str, Any]]:
    """Saved views as sent: a list of {name, query, expand?, pins?}, each query a filter query the read model takes,
    ``expand`` the clusters it opens and ``pins`` the nodes it keeps in place (FR-GRV3), bounded and validated."""
    if not isinstance(raw, list) or len(raw) > MAX_PRESETS:
        raise _error(400, f"presets is a list of at most {MAX_PRESETS} saved views")
    out: list[dict[str, Any]] = []
    for p in raw:
        out.append(_preset(p, {x["name"] for x in out}))
    return out


def added(presets: list[dict[str, Any]], raw: Any) -> list[dict[str, Any]]:
    """The saved views with one more (``add_preset``): the same name replaces that view; the rest are kept."""
    if not isinstance(raw, dict):
        raise _error(400, "add_preset is one saved view: an object with a name and a query")
    name = _text(raw, "name", MAX_NAME)
    return check_presets([p for p in presets if p.get("name") != name] + [raw])


class GraphRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``server``, ``access`` and ``identity``."""

    factory: Any
    server: Any
    access: Any
    identity: Any

    def _sign(self, person: str, persona: str, pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _stamp(self) -> str:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _graph_visible(self) -> Callable[[str], bool] | None:
        """With access enforced, the projects the verified identity holds a persona on; else every project."""
        if not self.access.enforced or self.identity is None:
            return None
        from kernel import access as kaccess

        return lambda pid: bool(kaccess.personas(self.access, self.identity, pid))

    def _graph_project(self, pid: str) -> Any:
        try:
            project = self.factory.project(pid)
        except KeyError:
            raise _error(404, f"no project {pid}") from None
        visible = self._graph_visible()
        if visible is not None and not visible(pid):
            raise _error(403, f"refused: {self.identity.name} holds no persona on {pid}, so its graph is not shown")
        return project

    @staticmethod
    def graph_pins() -> dict[str, Any]:
        """The Knowledge graph widget's part of GET /api/dashboard: where a pinned slice reads itself, so the
        dashboard never builds a graph it may not show."""
        return {"project": "/api/projects/<pid>/graph", "factory": "/api/graph", "page": "#/graph"}

    def get_project_graph(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        from kernel import graph_hide, vocab, vocab_graph

        project = self._graph_project(pid)       # read through the team's and the project's words (FR-TM2)
        eff = vocab.effective(self.factory, project)
        view = kview.project_view(project, kview.parse_filters(query), hidden=graph_hide.hidden_kinds(eff))
        return 200, vocab_graph.relabel(view, eff)

    def get_graph(self, query: dict[str, Any], **_: Any) -> Reply:
        from kernel import graph_hide, vocab, vocab_graph

        every = kview.parse_filters(query)
        shown = kview.shown_projects(self.factory, every, self._graph_visible())
        eff = vocab.context(self.factory, None, shown)
        view = kview.factory_view(self.factory, every, visible=self._graph_visible(),
                                  hidden=graph_hide.hidden_kinds(eff))
        return 200, vocab_graph.relabel(view, eff, factory=self.factory, projects=shown)

    def get_project_graph_node(self, pid: str, query: dict[str, Any], **_: Any) -> Reply:
        from kernel import graph_node

        project = self._graph_project(pid)
        node = str(query.get("id") or "").strip()[:300]
        if not node:
            raise _error(400, "id names the node")
        try:
            return 200, graph_node.detail(project, node) | {"outcome": "answered"}
        except KeyError as exc:      # said in words, as every read model says what it does not hold
            return 200, {"project": pid, "outcome": "not_found", "why": str(exc.args[0] if exc.args else exc)}

    def post_project_graph_groups(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import graph_groups
        from kernel.canon import DecisionRefused

        try:
            project = self.factory.project(pid)
        except KeyError:
            raise _error(404, f"no project {pid}") from None
        person, persona = self._sign(_text(body, "person", 200), _text(body, "persona", 64), pid)   # a persona on it
        try:
            group = graph_groups.name(project, name=_text(body, "name", graph_groups.MAX_NAME),
                                      members=body.get("members"),
                                      description=_text(body, "description", graph_groups.MAX_TEXT),
                                      person=person, persona=persona)
        except DecisionRefused as exc:
            raise _error(403, f"refused: {exc}") from None
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        return 201, {"group": group}

    # -- saved views: per person, in the cockpit's own folder ------------------------------------------------

    def _prefs_path(self, person: str) -> Path:
        key = hashlib.sha256(person.strip().encode("utf-8")).hexdigest()[:20]
        return Path(self.server.layouts_dir).parent / "graph_views" / f"{key}.json"

    def _scope(self, raw: Any) -> str:
        scope = str(raw or ALL)
        if scope != ALL and not re.fullmatch(PID[8:-1], scope):
            raise _error(400, "scope is a project id, or * for the page across projects")
        if scope != ALL:
            self._graph_project(scope)
        return scope

    def get_graph_prefs(self, query: dict[str, Any], **_: Any) -> Reply:
        scope = self._scope(query.get("scope"))
        verified = self.access.enforced and self.identity is not None
        person = self.identity.name if verified else str(query.get("person") or "")
        saved = read_json(self._prefs_path(person)) if person.strip() else None
        mine = ((saved or {}).get("scopes") or {}).get(scope) if isinstance(saved, dict) else None
        return 200, {"scope": scope, "prefs": mine if isinstance(mine, dict) else dict(DEFAULT),
                     "saved": isinstance(mine, dict), "default": dict(DEFAULT), "modes": list(MODES)}

    def put_graph_prefs(self, body: dict[str, Any], **_: Any) -> Reply:
        from cockpit.server import _require_person

        person, persona = self._sign(_text(body, "person", 200), _text(body, "persona", 64), None)
        _require_person(person, persona)
        scope = self._scope(body.get("scope"))
        path = self._prefs_path(person)
        saved = read_json(path)
        scopes = dict((saved or {}).get("scopes") or {}) if isinstance(saved, dict) else {}
        if body.get("reset") is True:
            scopes.pop(scope, None)
            mine: dict[str, Any] = dict(DEFAULT)
        else:
            mine = dict(scopes.get(scope) or DEFAULT)
            if "mode" in body:
                if body["mode"] not in MODES:
                    raise _error(400, f"mode is one of {', '.join(MODES)}")
                mine["mode"] = body["mode"]
            if "presets" in body:
                mine["presets"] = check_presets(body["presets"])
            if "add_preset" in body:
                mine["presets"] = added(list(mine.get("presets") or []), body["add_preset"])
            if "default_preset" in body:
                name = body["default_preset"]
                if name is not None and name not in {p["name"] for p in mine.get("presets") or []}:
                    raise _error(400, "default_preset names one of the saved views, or null")
                mine["default_preset"] = name
            scopes[scope] = mine
        write_json(path, {"person": person, "saved": self._stamp(), "scopes": scopes})
        return 200, {"scope": scope, "prefs": mine, "saved": body.get("reset") is not True, "default": dict(DEFAULT),
                     "modes": list(MODES)}
