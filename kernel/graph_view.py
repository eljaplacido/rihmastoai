"""The knowledge graph as a view: one project's records, or every project's, filtered (docs/guides/knowledge-graph.md;
FR-GRV1).

A read model over kernel/graph.py, which rebuilds the graph from the records on every read; nothing here
writes. ``project_view`` and ``factory_view`` give the nodes and edges the ontology defines (kernel/ontology.json),
each node with its kind, label, state, time and record (kernel/graph_view_nodes.py), narrowed by ``Filters``:

- **kinds** and **relations** (rels): only these node kinds, only these edge kinds;
- **states**: open, closed or superseded (a kind with no lifecycle, such as a test or a person, always passes);
- **window**: the records of the last 24 hours, 7, 30 or 90 days (a node with no time of its own passes);
- **q**: words in the id, the short id, the label or the kind;
- **focus** and **hops**: one node and what lies within that many links of it, in either direction;
- **issues**: only the nodes with an issue (a requirement no test checks, a decision overturned...);
- **projects** (across projects only) and **audience** (the ontology's: person, assistant, verifier, builder);
- **layers** (FR-GRV2): which records are drawn: Rihmasto's own (governed), the project's own rules and findings
  (native), its areas and documents (areas), its latest assessment (assessment), the groups people named (groups)
  and the placeholders of what is missing (gaps, kernel/graph_gaps.py); every layer when none is named;
- **cluster** (FR-GRV2): how the records group on the map (kernel/graph_cluster.py): each node carries its cluster,
  and ``clusters`` sums every cluster of the whole match (not only the slice shown) for the coverage strip.

When a project holds more than SUPERSEDED_MAX superseded versions and no state is asked for, the view shows the open
and closed records only and says so (``note``): a map of every old version is a tangle, not knowledge.

A slice larger than ``limit`` keeps the focus first, then the nodes with issues, then the kinds of the trace
(requirements, criteria, tests), newest first, and says honestly how many more are not shown, by kind. A graph
that cannot be measured now (kernel/graph.py: its records disagree with the ledger) shows no nodes and names why.
"""

from __future__ import annotations

from collections import Counter, deque
from collections.abc import Callable, Collection, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from kernel import graph_cluster, graph_context, graph_hide
from kernel.graph import Graph, build
from kernel.graph_view_nodes import FAMILIES, ISSUES, KIND_ORDER, collect
from kernel.ontology import load

STATES = ("open", "closed", "superseded")
WINDOWS = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30), "90d": timedelta(days=90),
           "all": None}
AUDIENCES = ("person", "assistant", "verifier", "builder")
DEFAULT_LIMIT, MAX_LIMIT, MAX_HOPS, MAX_PROJECTS = 300, 2000, 4, 40
NOUNS = {"criterion": ("criterion", "criteria"), "holdout_ref": ("held-out check", "held-out checks"),
         "person": ("person", "people"), "request": ("request", "requests")}
LABELS = {"holdout_ref": "Held-out check", "round": "Agent run"}     # where the ontology's label is a code name
CONTEXT_KINDS = {**graph_context.KINDS, "gap": "Missing (a placeholder)"}
ALL_ISSUES = {**ISSUES, **graph_context.ISSUES}
SUPERSEDED_MAX = 200


@dataclass(frozen=True)
class Filters:
    """What a view shows. The defaults show everything, up to DEFAULT_LIMIT nodes."""

    kinds: tuple[str, ...] = ()
    rels: tuple[str, ...] = ()
    states: tuple[str, ...] = ()
    window: str = "all"
    q: str = ""
    focus: str = ""
    hops: int = 1
    issues: bool = False
    limit: int = DEFAULT_LIMIT
    projects: tuple[str, ...] = ()
    audience: str = "person"
    cluster: str = "auto"
    layers: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(self).items()}

    def query(self) -> str:
        """The filters as a route's query string, only what differs from the defaults: kinds=a,b&focus=R-1."""
        base = Filters()
        out: dict[str, str] = {}
        for k, v in asdict(self).items():
            if v == getattr(base, k):
                continue
            out[k] = ",".join(v) if isinstance(v, tuple) else ("1" if v is True else str(v))
        return urlencode(out, safe=",@:/")


def _listed(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    items = value if isinstance(value, (list, tuple)) else str(value).split(",")
    return [str(x).strip() for x in items if str(x).strip()]


def _choose(name: str, given: list[str], allowed: Any) -> tuple[str, ...]:
    bad = [g for g in given if g not in allowed]
    if bad:
        raise ValueError(f"{name}: {', '.join(bad[:5])} is not one of {', '.join(sorted(allowed))}")
    return tuple(dict.fromkeys(given))


def _number(query: Mapping[str, Any], name: str, default: int, top: int) -> int:
    raw = query.get(name)
    if raw in (None, ""):
        return default
    try:
        value = int(str(raw))
    except ValueError:
        raise ValueError(f"{name} is a whole number") from None
    if not 0 <= value <= top:
        raise ValueError(f"{name} is between 0 and {top}")
    return value


def parse_filters(query: Mapping[str, Any]) -> Filters:
    """Filters from a request's query (or a saved preset): unknown kinds, relations or states are refused
    (ValueError), as are a window, hops or limit out of range. Parameters it does not know are ignored."""
    onto = load()
    window = str(query.get("window") or "all")
    if window not in WINDOWS:
        raise ValueError(f"window is one of {', '.join(WINDOWS)}")
    audience = str(query.get("audience") or "person")
    if audience not in AUDIENCES:
        raise ValueError(f"audience is one of {', '.join(AUDIENCES)}")
    projects = tuple(p for p in _listed(query.get("projects")) if p)[:MAX_PROJECTS]
    cluster = str(query.get("cluster") or "auto")
    if cluster not in graph_cluster.MODES:
        raise ValueError(f"cluster is one of {', '.join(graph_cluster.MODES)}")
    return Filters(kinds=_choose("kinds", _listed(query.get("kinds")), {**onto.kinds, **CONTEXT_KINDS}),
                   rels=_choose("rels", _listed(query.get("rels")), {**onto.relations, **graph_context.RELATIONS}),
                   states=_choose("states", _listed(query.get("states")), STATES), window=window,
                   q=str(query.get("q") or "").strip()[:200], focus=str(query.get("focus") or "").strip()[:200],
                   hops=max(1, _number(query, "hops", 1, MAX_HOPS)),
                   issues=str(query.get("issues") or "") in ("1", "true"),
                   limit=max(1, _number(query, "limit", DEFAULT_LIMIT, MAX_LIMIT)), projects=projects,
                   audience=audience, cluster=cluster,
                   layers=_choose("layers", _listed(query.get("layers")), graph_context.LAYERS))


# -- choosing the slice ------------------------------------------------------------------------------------

def _since(window: str, now: datetime) -> str | None:
    span = WINDOWS[window]
    return None if span is None else (now - span).strftime("%Y-%m-%dT%H:%M:%SZ")


def layer_of(n: dict[str, Any]) -> str:
    """The layer a node belongs to: a context kind's own, a placeholder's gaps, else governed."""
    return "gaps" if n["kind"] == "gap" else graph_context.LAYER_OF.get(n["kind"], "governed")


def _passes(n: dict[str, Any], f: Filters, since: str | None, words: list[str]) -> bool:
    if f.layers and layer_of(n) not in f.layers:
        return False
    if f.kinds and n["kind"] not in f.kinds:
        return False
    if f.states and n["state"] is not None and n["state"] not in f.states:
        return False
    if since and n["at"] and str(n["at"]) < since:
        return False
    if f.issues and not n["issues"]:
        return False
    return all(w in n["_text"] for w in words)


def _near(focus: str, edges: list[dict[str, Any]], hops: int) -> dict[str, int]:
    """Every node within ``hops`` links of the focus, in either direction, with its distance."""
    both: dict[str, list[str]] = {}
    for e in edges:
        both.setdefault(e["from"], []).append(e["to"])
        both.setdefault(e["to"], []).append(e["from"])
    dist, queue = {focus: 0}, deque([focus])
    while queue:
        at = queue.popleft()
        if dist[at] >= hops:
            continue
        for other in both.get(at, []):
            if other not in dist:
                dist[other] = dist[at] + 1
                queue.append(other)
    return dist


def _rank(n: dict[str, Any], dist: dict[str, int]) -> tuple[Any, ...]:
    kind = KIND_ORDER.index(n["kind"]) if n["kind"] in KIND_ORDER else len(KIND_ORDER)
    return (dist.get(n["id"], 99), 0 if n["issues"] else 1, kind, -(n["seq"] if n["seq"] is not None else -1), n["id"])


def noun(kind: str, count: int) -> str:
    """A kind as a word, singular or plural: 1 criterion, 3 criteria, 2 held-out checks."""
    one, many = NOUNS.get(kind, (kind.replace("_", " "), kind.replace("_", " ") + "s"))
    return f"{count} {one if count == 1 else many}"


def _more(dropped: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not dropped:
        return None
    by_kind = Counter(n["kind"] for n in dropped)
    parts = ", ".join(noun(k, c) for k, c in by_kind.most_common())
    return {"count": len(dropped), "by_kind": dict(by_kind),
            "note": f"{len(dropped)} more not shown ({parts}). Narrow the filters or focus on a node to see them."}


Kept = tuple[set[str], str | None, dict[str, int], list[dict[str, Any]]]


def _kept(found: dict[str, Any], f: Filters, now: datetime) -> Kept:
    """The node ids the filters keep, the focus and each kept node's distance from it, and the edges kept."""
    edges = [e for e in found["edges"] if not f.rels or e["rel"] in f.rels]
    since, words = _since(f.window, now), f.q.lower().split()
    keep = {k for k, n in found["nodes"].items() if _passes(n, f, since, words)}
    focus = found["aliases"].get(f.focus) if f.focus else None
    if focus is None:
        return keep, None, {}, edges
    dist = _near(focus, edges, f.hops)
    return (keep & set(dist)) | {focus}, focus, dist, edges


def _shown(n: dict[str, Any], dist: dict[str, int]) -> dict[str, Any]:
    out = {k: v for k, v in n.items() if not k.startswith("_")}
    return out | {"distance": dist[n["id"]]} if dist else out


def _kinds(nodes: dict[str, dict[str, Any]], keep: set[str]) -> list[dict[str, Any]]:
    totals, matching = Counter(n["kind"] for n in nodes.values()), Counter(nodes[k]["kind"] for k in keep)
    own = [{"id": k, "label": LABELS.get(k, v.get("label", k).split("@")[0]), "total": totals.get(k, 0),
            "matching": matching.get(k, 0)} for k, v in load().kinds.items()]
    return own + [{"id": k, "label": label, "total": totals.get(k, 0), "matching": matching.get(k, 0)}
                  for k, label in CONTEXT_KINDS.items()]


def _fair(ranked: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """At most ``limit`` nodes with every kind in it: kinds take turns, each its best-ranked first, so 400
    requirements never crowd out the tasks, cards and decisions (the owner, 2026-11-26)."""
    if len(ranked) <= limit:
        return ranked
    queues: dict[str, list[dict[str, Any]]] = {}
    for n in ranked:
        queues.setdefault(n["kind"], []).append(n)
    picked: list[dict[str, Any]] = []
    while len(picked) < limit:
        for q in queues.values():
            if q and len(picked) < limit:
                picked.append(q.pop(0))
    order = {n["id"]: i for i, n in enumerate(ranked)}
    return sorted(picked, key=lambda n: order[n["id"]])


def select(found: dict[str, Any], f: Filters, *, now: datetime, mode: str = "kind") -> dict[str, Any]:
    """The slice of collected nodes and edges the filters keep, at most ``f.limit`` nodes, each with its cluster
    in ``mode``; ``clusters`` sums every cluster of the whole match."""
    nodes = found["nodes"]
    keep, focus, dist, edges = _kept(found, f, now)
    cluster_of, clusters = graph_cluster.apply(nodes, keep, edges, mode)
    ranked = sorted((nodes[k] for k in keep), key=lambda n: _rank(n, dist))
    shown = ranked[:f.limit] if focus is not None else _fair(ranked, f.limit)
    ids = {n["id"] for n in shown}
    dropped = [n for n in ranked if n["id"] not in ids]
    ids = {n["id"] for n in shown}
    out_edges = [e for e in edges if e["from"] in ids and e["to"] in ids]
    _said(clusters, ids)
    return {"nodes": [_shown(n, dist) | {"cluster": cluster_of.get(n["id"])} for n in shown], "edges": out_edges,
            "focus": focus, "mode": mode, "clusters": clusters,
            "focus_missing": bool(f.focus) and focus is None, "more": _more(dropped),
            "counts": {"nodes": len(nodes), "matching": len(keep), "shown": len(shown), "edges": len(out_edges)},
            "kinds": _kinds(nodes, keep),
            "relations": [{"id": r, "label": v.get("label", r)} for r, v in load().relations.items()]
            + [{"id": r, "label": label} for r, label in graph_context.RELATIONS.items()],
            "issues": _issue_counts(nodes, keep)}


def _said(clusters: list[dict[str, Any]], ids: set[str]) -> None:
    """Each cluster: how many of its members are drawn, and why they are together."""
    for c in clusters:
        c["shown"] = sum(1 for m in c["members"] if m in ids)
        c["why"] = graph_cluster.explain(c)


def _issue_counts(nodes: dict[str, dict[str, Any]], keep: set[str]) -> list[dict[str, Any]]:
    counted = Counter(i for k in keep for i in nodes[k]["issues"])
    return [{"id": i, "severity": sev, "text": text, "count": counted[i]} for i, (sev, text) in ALL_ISSUES.items()
            if counted[i]]


# -- the views ----------------------------------------------------------------------------------------------

def _times(project: Any) -> dict[int, str]:
    out: dict[int, str] = {}
    for rec in project.ledger().records():
        event = rec.get("event") if isinstance(rec, dict) else None
        if isinstance(event, dict) and isinstance(rec.get("seq"), int) and event.get("at"):
            out[rec["seq"]] = str(event["at"])
    return out


def _now(factory: Any) -> datetime:
    clock = getattr(factory, "clock", None)
    now = clock.now() if clock is not None else datetime.now(UTC)
    return now if now.tzinfo else now.replace(tzinfo=UTC)


def _families() -> list[dict[str, Any]]:
    out = [{"id": fid, "label": label, "kinds": list(kinds) + (["test_file"] if fid == "built" else [])}
           for fid, label, kinds in FAMILIES]
    where = [k for k in graph_context.KINDS if k != "test_file"]
    return out + [{"id": "where", "label": "Where it lives in the project", "kinds": where},
                  {"id": "gap", "label": "What is missing", "kinds": ["gap"]}]


def _shell(scope: str, f: Filters) -> dict[str, Any]:
    return {"scope": scope, "filters": f.as_dict(), "route_query": f.query(), "families": _families(),
            "states": list(STATES), "windows": list(WINDOWS), "audiences": list(AUDIENCES),
            "issue_kinds": [{"id": i, "severity": s, "text": t} for i, (s, t) in ALL_ISSUES.items()],
            "layers": list(graph_context.LAYERS),
            "modes": [{"id": m, "label": graph_cluster.MODE_WORDS.get(m, "chosen for you")}
                      for m in graph_cluster.MODES]}


def _gathered(project: Any, f: Filters, graph: Graph | None, prefix: bool) -> tuple[dict[str, Any] | None, list[str]]:
    """One project's collected nodes, or the causes that keep its graph from being measured now."""
    seen = (graph or build(project)).view(f.audience)
    causes = seen.unmeasured()
    if causes:
        return None, causes
    return collect(seen, project.pid, str(project.meta.get("title") or project.pid), _times(project), prefix=prefix), []


def collected(project: Any) -> dict[str, Any] | None:
    """One project's collected nodes (with their issues), or None when its graph cannot be measured now."""
    found, _ = _gathered(project, parse_filters({}), None, prefix=False)
    return found


def _with_context(project: Any, found: dict[str, Any], f: Filters, prefix: bool) -> dict[str, Any]:
    """The project's own nodes with its context (kernel/graph_context.py) and its placeholders
    (kernel/graph_gaps.py), for the layers the filters ask for."""
    from kernel import graph_gaps

    if not hasattr(project, "read"):          # a stand-in for a graph alone (tests/graph_view_fixture.py synthetic)
        return found
    layers = f.layers or graph_context.LAYERS
    ctx = graph_context.collect(project, found["nodes"], prefix=prefix, layers=layers)
    nodes = (dict(found["nodes"]) if "governed" in layers else {}) | ctx["nodes"]
    edges = [e for e in found["edges"] + ctx["edges"] if e["from"] in nodes and e["to"] in nodes]
    out = {"nodes": nodes, "edges": edges, "aliases": {**found["aliases"], **ctx["aliases"]}, "areas": ctx["areas"]}
    if "gaps" in layers:
        whole = {"nodes": found["nodes"] | ctx["nodes"], "edges": found["edges"] + ctx["edges"],
                 "areas": ctx["areas"]} if set(layers) >= {"governed", "native", "areas", "assessment"} \
            else project_found(project, prefix=prefix)
        gaps = graph_gaps.ghosts(project, whole or out, prefix=prefix)
        out["nodes"] = out["nodes"] | gaps["nodes"]
        out["edges"] = out["edges"] + [e for e in gaps["edges"] if e["to"] in out["nodes"]]
        out["aliases"].update({k: k for k in gaps["nodes"]})
        out["facts"] = gaps["facts"]
        out["gaps"] = [{"id": graph_gaps.fix_id(r["kind"]), "kind": r["kind"], "title": r["title"], "said": r["said"],
                        "op": r["op"]} for r in graph_gaps.rules(project, gaps["facts"])]
    return out


_FOUND: dict[tuple[str, bool], tuple[tuple[Any, ...], dict[str, Any] | None]] = {}


def _mtimes(project: Any) -> tuple[Any, ...]:
    """What the found nodes rest on, cheaply: the ledger's, the records' and the context files' sizes and times.
    The records too, though every change of theirs is in the ledger: one edited by hand, which the graph then
    refuses to measure, must not go on being answered from the graph kept before."""
    out: list[Any] = []
    for name in ("ledger.jsonl", "areas.json", "native_read.json", "native_sources.json", "canon/groups.json",
                 "assessments/index.json", "spec.json", "tasks.json", "project.json", "contract.json",
                 "packs.json", "signals.json", "canon/questions.json", "canon/decisions.json",
                 "canon/assumptions.json", "canon/comments.json"):
        try:
            st = project.path(name).stat()
            out.append((name, st.st_size, st.st_mtime_ns))
        except OSError:
            out.append((name, None))
    return tuple(out)


def project_found(project: Any, *, prefix: bool = False) -> dict[str, Any] | None:
    """One project's every node, its own and its context (every layer but the placeholders), or None when its
    graph cannot be measured now. Kept while its records stand still, so the scorecard, the fixes and the view
    read it once."""
    key, stamp = (str(project.dir) + "|" + project.pid, prefix), _mtimes(project)
    hit = _FOUND.get(key)
    if hit and hit[0] == stamp:
        return hit[1]
    found, _ = _gathered(project, parse_filters({}), None, prefix=prefix)
    if found is not None:
        ctx = graph_context.collect(project, found["nodes"], prefix=prefix)
        found = {"nodes": found["nodes"] | ctx["nodes"], "edges": found["edges"] + ctx["edges"],
                 "aliases": {**found["aliases"], **ctx["aliases"]}, "areas": ctx["areas"]}
    if len(_FOUND) > 64:
        _FOUND.clear()
    _FOUND[key] = (stamp, found)
    return found


def project_node_ids(project: Any) -> tuple[set[str], dict[str, str]]:
    """The node ids of a project's graph now (its own and its context) and the plain ids that name them."""
    found = project_found(project)
    if found is None:
        return set(), {}
    return set(found["nodes"]), dict(found["aliases"])


def _old_versions(found: dict[str, Any], f: Filters) -> tuple[Filters, str | None]:
    """With no state asked for and more than SUPERSEDED_MAX superseded versions: only open and closed, said."""
    old = sum(1 for n in found["nodes"].values() if n.get("state") == "superseded")
    if f.states or old <= SUPERSEDED_MAX or f.focus:
        return f, None
    return replace(f, states=("open", "closed")), (
        f"{old} superseded versions are left out so the map stays readable; tick Superseded in the filters to "
        "see them.")


def project_view(project: Any, f: Filters, *, graph: Graph | None = None,
                 hidden: Collection[str] = ()) -> dict[str, Any]:
    """One project's knowledge graph, filtered: answered, or not_measured with the causes and no nodes. ``hidden``
    names the kinds a team or a project hides: they leave before anything is counted (kernel/graph_hide.py)."""
    out = _shell("project", f) | {"project": project.pid, "title": project.meta.get("title") or project.pid}
    found, causes = _gathered(project, f, graph, prefix=False)
    if found is None:
        return out | {"outcome": "not_measured", "causes": causes, "nodes": [], "edges": [], "more": None}
    found = _with_context(project, found, f, prefix=False)
    found, held = graph_hide.apply(found, set(hidden), f.focus)
    shown_f, note = _old_versions(found, f)
    mode = graph_cluster.resolve(f.cluster, "project", bool(found.get("areas")))
    return out | select(found, shown_f, now=_now(project.factory), mode=mode) | {
        "outcome": "answered", "causes": [], "hidden": held, "note": note, "facts": found.get("facts"),
        "gaps": found.get("gaps") or []}


def shown_projects(factory: Any, f: Filters, visible: Callable[[str], bool] | None = None) -> list[Any]:
    """The projects the page across projects shows: those ``f`` names (or all) that ``visible`` lets the person see."""
    both = [p for p in factory.projects() if (not f.projects or p.pid in f.projects)
            and (visible is None or visible(p.pid))]
    return both[:MAX_PROJECTS]


def factory_view(factory: Any, f: Filters, *, visible: Callable[[str], bool] | None = None,
                 hidden: Collection[str] = ()) -> dict[str, Any]:
    """Every project's knowledge graph in one view (ids are <pid>/<id>), only the projects ``visible`` lets the
    person see (access enforced: those they hold a persona on), and only ``f.projects`` when it names some."""
    merged: dict[str, Any] = {"nodes": {}, "edges": [], "aliases": {}}
    projects, unmeasured, depth = [], [], []
    for p in factory.projects():
        if (f.projects and p.pid not in f.projects) or (visible is not None and not visible(p.pid)):
            continue
        projects.append({"id": p.pid, "title": p.meta.get("title") or p.pid})
        if len(projects) > MAX_PROJECTS:
            break
        found, causes = _gathered(p, f, None, prefix=True)
        if found is None:
            unmeasured.append({"project": p.pid, "causes": causes})
            continue
        found = _with_context(p, found, f, prefix=True)
        depth.append(_depth(p, found))
        merged["nodes"].update(found["nodes"])
        merged["edges"] += found["edges"]
        merged["aliases"].update(found["aliases"])
    merged, held = graph_hide.apply(merged, set(hidden), f.focus)
    shown_f, note = _old_versions(merged, f)
    body = select(merged, shown_f, now=_now(factory), mode=graph_cluster.resolve(f.cluster, "factory", False))
    return _shell("factory", f) | body | {"outcome": "answered", "causes": [], "projects": projects[:MAX_PROJECTS],
                                          "unmeasured": unmeasured, "hidden": held, "note": note, "depth": depth}


DEPTH = (("governed", "Rihmasto's records"), ("native", "The project's own rules and findings"),
         ("areas", "Areas and documents"), ("assessment", "Assessment checks"), ("groups", "Named groups"),
         ("gaps", "Missing"))


def _depth(project: Any, found: dict[str, Any]) -> dict[str, Any]:
    """How deep a project's captured structure is, by layer, with its fixes: the structure-depth chart."""
    from kernel import graph_gaps

    layers = Counter(layer_of(n) for n in found["nodes"].values())
    f = found.get("facts") or {}
    fixes = graph_gaps.rules(project, f) if f else []
    return {"project": project.pid, "title": project.meta.get("title") or project.pid,
            "layers": {k: layers.get(k, 0) for k, _ in DEPTH}, "starter_only": bool(f.get("starter_only")),
            "facts": {k: v for k, v in f.items() if k != "active_uncaptured"},
            "fixes": [{"id": graph_gaps.fix_id(r["kind"]), "title": r["title"], "said": r["said"]} for r in fixes
                      if r["op"]]}


def with_focus(f: Filters, node: str, hops: int = 1) -> Filters:
    """The same filters, focused on one node."""
    return replace(f, focus=node, hops=max(1, min(MAX_HOPS, hops)))
