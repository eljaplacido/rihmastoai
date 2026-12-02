"""What a project already holds, drawn into its knowledge graph beside Rihmasto's own records (FR-GRV2).

The owner (2026-11-30): the Knowledge graph was rows, and most projects looked empty, because it drew only the
records Rihmasto keeps (requirements, criteria, tasks, decisions...). A project adopted from its repository holds
far more: its areas (kernel/areas.py, ``areas.json``), its design documents, the rules and findings its own files
state (kernel/native_sources.py, ``native_read.json``), the checks of its latest assessment (``assessments/AS-n.json``)
and the groups people named on the graph (``canon/groups.json``, kernel/graph_groups.py). This module reads them, by
rule and with no model, as **context nodes** in the same shape as the graph's own (kernel/graph_view_nodes.py), so
the view clusters, filters and searches them alike. They are a layer of the view, not of the ontology: nothing is
written, and the ontology's hash and the graph's stamp are untouched.

Kinds (the family ``where``, "where it lives in the project"): ``area``, ``document``, ``native_rule`` (a rule
the project's own files state), ``native_finding`` (only the open ones), ``test_file`` (a test file a rule names,
family ``built``), ``assessment_check`` and ``group``. Relations: ``lives_in`` (a rule, finding, document, test
file or a governed requirement whose statement names a path, placed in its area), ``tested_by_file`` (a rule to
the test file it names), ``evidence_in`` (a check to the areas of its evidence files) and ``grouped_in`` (a member
to the group a person named). Placement is by rule, so those edges carry the origin ``convention`` and are drawn
dotted; a person's group is ``person_confirmed``. Titles go through ``clean`` like every label.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from urllib.parse import quote

from kernel.graph_view_nodes import clean

KINDS = {
    "area": "Area of the code", "document": "Design document", "native_rule": "Project rule",
    "native_finding": "Open finding", "test_file": "Test file", "assessment_check": "Assessment check",
    "group": "Named group",
}
FAMILY = {"test_file": "built"}            # every other context kind is "where"
RELATIONS = {"lives_in": "lives in", "tested_by_file": "tested by file", "evidence_in": "has evidence in",
             "grouped_in": "grouped in"}
LAYERS = ("governed", "native", "areas", "assessment", "groups", "gaps")
LAYER_OF = {"area": "areas", "document": "areas", "native_rule": "native", "native_finding": "native",
            "test_file": "native", "assessment_check": "assessment", "group": "groups"}
ISSUES = {
    "check_failed": ("warning", "This check of the latest assessment failed."),
    "open_finding": ("warning", "The project's own records hold this finding open."),
}
MAX_RULES, MAX_FINDINGS, MAX_DOCS = 2000, 400, 60
_PATHISH = re.compile(r"(?<![\w/])((?:[\w.-]+/)+[\w.-]+)")
_TEST_PATH = re.compile(r"^(?:res://)?(\S+)")


def area_finder(areas: dict[str, Any] | None) -> Any:
    """``place(path)``: the area a repository path lives in, as areas.json names it, or None."""
    from kernel.areas import TOP, _area

    names = {str(a.get("area")) for a in (areas or {}).get("areas") or []}
    split = frozenset((areas or {}).get("split") or [])

    def place(path: Any) -> str | None:
        p = str(path or "").strip().replace("\\", "/")
        while p.startswith("./"):           # "./src/x" is src/x; ".github/x" keeps its dot
            p = p[2:]
        if not p:
            return None
        at = _area(p, split)
        if at in names:
            return at
        top = p.split("/", 1)[0] if "/" in p else TOP
        return top if top in names else None
    return place


def _commits(areas: dict[str, Any], days: str = "30") -> dict[str, int]:
    rows = ((areas.get("activity") or {}).get("windows") or {}).get(days) or []
    return {str(r.get("area")): int(r.get("commits") or 0) for r in rows if isinstance(r, dict)}


def latest_assessment(project: Any) -> tuple[str, dict[str, Any]] | None:
    """The newest assessments/AS-n.json and its record, or None."""
    d = Path(project.dir) / "assessments"
    found = []
    for p in d.glob("AS-*.json") if d.is_dir() else []:
        m = re.fullmatch(r"AS-(\d+)\.json", p.name)
        if m:
            found.append((int(m.group(1)), p.name))
    for _, name in sorted(found, reverse=True):
        got = project.read(f"assessments/{name}", None)
        if isinstance(got, dict):
            return name, got
    return None


class _Out:
    """The nodes and edges being collected, ids prefixed across projects."""

    def __init__(self, pid: str, title: str, prefix: bool) -> None:
        self.pid, self.title = pid, title
        self.vid = (lambda nid: f"{pid}/{nid}") if prefix else (lambda nid: nid)
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: list[dict[str, Any]] = []
        self.aliases: dict[str, str] = {}

    def node(self, nid: str, kind: str, short: str, label: str, *, record: str, href: str | None,
             detail: dict[str, Any] | None = None, state: str | None = None, issues: list[str] | None = None,
             at: str | None = None) -> str:
        vid = self.vid(nid)
        if vid in self.nodes:
            return vid
        label = clean(label)
        self.nodes[vid] = {"id": vid, "node": nid, "kind": kind, "family": FAMILY.get(kind, "where"),
                           "short": clean(short)[:80], "label": label[:400], "state": state, "seq": None, "at": at,
                           "record": record, "href": href, "issues": list(issues or []), "detail": detail or {},
                           "pid": self.pid, "project": self.title, "context": True,
                           "_text": f"{nid} {short} {label} {kind}".lower()}
        self.aliases[vid] = vid
        return vid

    def edge(self, a: str, b: str, rel: str, origin: str = "convention") -> None:
        if a in self.nodes and b in self.nodes and a != b:
            self.edges.append({"from": a, "to": b, "rel": rel, "origin": origin, "by": "rule",
                               "proposed": False, "ended": False})


def _areas(out: _Out, areas: dict[str, Any], base: str) -> dict[str, str]:
    """The area nodes and their documents; returns area name -> node id."""
    busy = _commits(areas)
    ids = {}
    for a in areas.get("areas") or []:
        name = str(a.get("area") or "")
        if not name:
            continue
        n30 = busy.get(name, 0)
        ids[name] = out.node(f"area:{name}", "area", name,
                             f"{a.get('files', 0)} files" + (f", {n30} changes in 30 days" if n30 else ""),
                             record="areas.json", href=base + "overview",
                             detail={"files": a.get("files"), "commits_30d": n30, "path": name})
    for d in (areas.get("documents") or [])[:MAX_DOCS]:
        path = str(d.get("path") or "")
        doc = out.node(f"doc:{path}", "document", Path(path).name, str(d.get("title") or path), record=path,
                       href=base + "overview", detail={"path": path})
        if d.get("area") in ids:
            out.edge(doc, ids[d["area"]], "lives_in")
    return ids


def _test_file(out: _Out, raw: str, place: Any, ids: dict[str, str], base: str) -> str | None:
    m = _TEST_PATH.match(str(raw or "").strip())
    if not m:
        return None
    path = m.group(1).rstrip(",;")
    tid = out.node(f"file:{path}", "test_file", Path(path).name, path, record=path, href=base + "spec",
                   detail={"path": path})
    where = place(path)
    if where in ids:
        out.edge(tid, ids[where], "lives_in")
    return tid


def _where(r: dict[str, Any]) -> str:
    return f"{r.get('path')}:{r.get('line')}" if r.get("path") else "native_read.json"


def _place(out: _Out, node: str, path: Any, place: Any, ids: dict[str, str], rel: str = "lives_in") -> None:
    where = place(path)
    if where in ids:
        out.edge(node, ids[where], rel)


def _rule(out: _Out, r: dict[str, Any], place: Any, ids: dict[str, str], base: str) -> None:
    """One of the project's own rules, placed by its file, linked to the test files it names."""
    ref = str(r.get("ref") or r.get("id") or "")
    if not ref:
        return
    tests = [t for t in (r.get("tests") or []) if isinstance(t, str)]
    rid = out.node(f"rule:{ref}", "native_rule", ref, str(r.get("title") or r.get("statement") or ref),
                   record=_where(r), href=base + "overview", state="open",
                   detail={"path": r.get("path"), "line": r.get("line"), "source": r.get("source"),
                           "tests": len(tests)})
    _place(out, rid, r.get("path"), place, ids)
    for tid in filter(None, (_test_file(out, t, place, ids, base) for t in tests[:6])):
        out.edge(rid, tid, "tested_by_file")


def _finding(out: _Out, f: dict[str, Any], place: Any, ids: dict[str, str], base: str) -> None:
    fid = str(f.get("id") or "")
    if not fid:
        return
    node = out.node(f"finding:{fid}", "native_finding", fid, str(f.get("title") or fid), record=_where(f),
                    href=base + "overview", state="open", issues=["open_finding"],
                    detail={"path": f.get("path"), "line": f.get("line"), "source": f.get("source"),
                            "where": f.get("where")})
    _place(out, node, f.get("where") or f.get("path"), place, ids)


def _native(out: _Out, read: dict[str, Any], place: Any, ids: dict[str, str], base: str) -> None:
    """The project's own rules and its open findings (a fixed or closed one is not drawn)."""
    for r in (read.get("requirements") or [])[:MAX_RULES]:
        _rule(out, r, place, ids, base)
    open_ = [f for f in read.get("findings") or [] if str(f.get("status") or "").lower() == "open"]
    for f in open_[:MAX_FINDINGS]:
        _finding(out, f, place, ids, base)


def _check(out: _Out, name: str, at: str | None, c: dict[str, Any], place: Any, ids: dict[str, str],
           base: str) -> None:
    key = str(c.get("key") or "")
    if not key:
        return
    failed = c.get("verdict") == "failed"
    files = [e.get("file") for e in c.get("evidence") or [] if isinstance(e, dict) and e.get("file")]
    node = out.node(f"check:{key}", "assessment_check", key, str(c.get("title") or key),
                    record=f"assessments/{name}", href=base + "assessment",
                    state="open" if failed else "closed", issues=["check_failed"] if failed else [],
                    detail={"verdict": c.get("verdict"), "perspective": c.get("perspective"),
                            "severity": c.get("severity"), "evidence": len(files),
                            "summary": clean(str(c.get("summary") or ""))[:240]}, at=at)
    for path in dict.fromkeys(files):
        _place(out, node, path, place, ids, "evidence_in")


def _checks(out: _Out, name: str, got: dict[str, Any], place: Any, ids: dict[str, str], base: str) -> None:
    """The latest assessment's checks, a failed one open with its issue, each linked to its evidence's areas."""
    for c in got.get("checks") or []:
        _check(out, name, str(got.get("at") or "") or None, c, place, ids, base)


def _groups(out: _Out, project: Any, base: str, governed: dict[str, str]) -> None:
    from kernel.graph_groups import groups

    for g in groups(project):
        gid = out.node(f"group:{g['id']}", "group", g["name"], g.get("description") or g["name"],
                       record="canon/groups.json", href=base + "graph?cluster=group", state="open",
                       detail={"members": len(g.get("members") or []), "by": g.get("by"), "persona": g.get("persona")},
                       at=g.get("at"))
        for m in g.get("members") or []:
            if out.vid(m) in out.nodes:
                out.edge(out.vid(m), gid, "grouped_in", origin="person_confirmed")
            elif governed.get(m):                 # one of Rihmasto's records: the edge reaches into the graph's own
                out.edges.append({"from": governed[m], "to": gid, "rel": "grouped_in", "origin": "person_confirmed",
                                  "by": "rule", "proposed": False, "ended": False})


def _place_governed(out: _Out, governed: dict[str, dict[str, Any]], place: Any, ids: dict[str, str]) -> None:
    """A governed requirement or task whose words name a repository path lives in that path's area."""
    for vid, n in governed.items():
        if n["kind"] not in ("requirement", "task") or n.get("state") == "superseded":
            continue
        for token in _PATHISH.findall(str(n.get("label") or "")):
            where = place(token)
            if where in ids:
                out.edges.append({"from": vid, "to": ids[where], "rel": "lives_in", "origin": "convention",
                                  "by": "rule", "proposed": False, "ended": False})
                break


def _read_areas(project: Any) -> dict[str, Any]:
    areas = project.read("areas.json", None)
    return areas if isinstance(areas, dict) and areas.get("measured") else {}


def _layer(out: _Out, layer: str, project: Any, governed: dict[str, dict[str, Any]], place: Any,
           ids: dict[str, str], base: str) -> None:
    """One context layer drawn into ``out``."""
    if layer == "native":
        read = project.read("native_read.json", None)
        if isinstance(read, dict):
            _native(out, read, place, ids, base)
    elif layer == "assessment":
        latest = latest_assessment(project)
        if latest:
            _checks(out, latest[0], latest[1], place, ids, base)
    elif layer == "groups":
        _groups(out, project, base, {n["node"]: vid for vid, n in governed.items()})
    elif layer == "governed" and ids:
        _place_governed(out, governed, place, ids)     # edges only: the governed nodes stay the graph's own


def _without_areas(out: _Out) -> None:
    drop = {v for v, n in out.nodes.items() if n["kind"] in ("area", "document")}
    out.nodes = {v: n for v, n in out.nodes.items() if v not in drop}
    out.edges = [e for e in out.edges if e["from"] not in drop and e["to"] not in drop]


def collect(project: Any, governed: dict[str, dict[str, Any]], *, prefix: bool,
            layers: Iterable[str] = LAYERS) -> dict[str, Any]:
    """The project's context nodes and edges for the layers asked (every layer when none is named): areas and
    documents, its own rules and open findings, its latest assessment's checks, its named groups. ``governed``
    are the graph's own nodes (for placing requirements and for group members)."""
    want = set(layers or LAYERS)
    out = _Out(project.pid, str(project.meta.get("title") or project.pid), prefix)
    base = f"#/p/{quote(project.pid, safe='')}/"
    areas = _read_areas(project)
    place = area_finder(areas)
    ids = _areas(out, areas, base) if areas else {}
    for layer in ("native", "assessment", "groups", "governed"):
        if layer in want:
            _layer(out, layer, project, governed, place, ids, base)
    if "areas" not in want:                      # the areas hold placement; without the layer they are left out
        _without_areas(out)
    return {"nodes": out.nodes, "edges": out.edges, "aliases": out.aliases, "areas": areas}


def kinds() -> list[dict[str, str]]:
    return [{"id": k, "label": v} for k, v in KINDS.items()]


__all__ = ["ISSUES", "KINDS", "LAYERS", "RELATIONS", "area_finder", "collect", "kinds", "latest_assessment"]
