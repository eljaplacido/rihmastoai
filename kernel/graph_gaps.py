"""What is missing from a project's knowledge, as placeholders on the map and as fixes Rihma proposes (FR-GRV2).

The owner's bar (2026-11-30): when data is missing or not flowing, a view says so in words and offers the fix,
and Rihma does the set-up on confirmation; it never asks the person to type in what could be collected. Each rule
below reads the project's records (its graph, ``areas.json``, its own sources, its assessments) and, when it
fires, gives a **placeholder** (a dashed node on the map whose label starts "Missing:"; never a record, never in a
trace or an impact, never counted as a node's issue) and the **fix** that fills it (kernel/fixes.py, area
``graph``), applied through ``apply_fixes`` after a person confirms, signed:

- ``areas_not_read``: an adopted project whose areas were never read: Read the code by area (``read_areas``);
- ``starter_only``: a project holding only the starter records adoption added (8 or fewer of its own records)
  while its code has three or more areas: Read the code for alignment (``align_scan``), which
  proposes what to capture;
- ``active_uncaptured``: an area of the product (not a tool's own folder such as .github, nor the loose top-level
  files) that moved in the last 30 days with nothing placed in it (no requirement, rule, finding or check): one change per project naming every such area, filed for the deciders (``file_change``);
  one card, never one per area (approval fatigue);
- ``no_assessment``: an adopted project never assessed: Assess the project (``run_assessment``);
- ``sources_unread``: a project's own sources mapped and never read: Read them (``read_sources``);
- ``untested``: open requirements with no test: one request to a coding agent in the project's channel naming them
  all (``ask_agent``; recorded even when no agent is connected yet, for the next one that reads the channel), and a
  placeholder "Missing: a test for R-4" beside each of the first twelve (kernel/graph_gaps_more.py). While that
  request waits, the rule has no operation (``op`` None): it is said, with when it was asked, but never offered;
- ``sources_unmapped``: an adopted project whose own plans, findings, tasks or test results are found in its
  repository and none is mapped: Map the first one found (``map_source``); detection is kept per project mark.

``facts(project)`` measures what the rules need; ``ghosts`` gives the placeholders for one project's view;
``fixes(factory, project=None)`` is the area's provider of fixes. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel import graph_gaps_more as more
from kernel.fixes import Fix

AREA = "graph"
GOVERNED = ("request", "question", "assumption", "requirement", "criterion", "task", "decision", "card", "comment",
            "release", "signal", "observation")
STARTER = 8
PLACED = ("native_rule", "native_finding", "assessment_check", "requirement", "task", "group")


def _adopted(project: Any) -> bool:
    return (project.meta.get("source_kind") in ("adopted", "attached")
            or bool(project.read("adopted.json", None)))


def _product(area: str) -> bool:
    """An area that holds the product: not a tool's own folder (.github, .claude) nor the loose top-level files."""
    from kernel.areas import TOP

    return area != TOP and not area.split("/")[-1].startswith(".")


def _active(found: dict[str, Any]) -> tuple[int, list[tuple[str, int]]]:
    """How many areas there are, and the product's areas that changed in 30 days with nothing placed in them, busiest
    first."""
    nodes = found["nodes"]
    area_nodes = {i: n for i, n in nodes.items() if n["kind"] == "area"}
    placed = {e["to"] for e in found["edges"] if e["rel"] in ("lives_in", "evidence_in")
              and nodes.get(e["from"], {}).get("kind") in PLACED}
    busy = [(n["short"], int(n["detail"].get("commits_30d") or 0)) for i, n in area_nodes.items() if i not in placed]
    return len(area_nodes), sorted((a for a in busy if a[1] and _product(a[0])), key=lambda a: (-a[1], a[0]))


def _mapped(project: Any) -> int:
    from kernel import native_sources

    book = project.read(native_sources.FILE, None)
    sources = book.get("sources") if isinstance(book, dict) else None
    return sum(1 for s in sources or [] if s.get("state") == "mapped")


def _assessed(project: Any, nodes: dict[str, Any]) -> bool:
    if any(n["kind"] == "assessment_check" for n in nodes.values()):
        return True
    folder = project.path("assessments")
    return folder.is_dir() and any(folder.glob("AS-*.json"))


def facts(project: Any, found: dict[str, Any]) -> dict[str, Any]:
    """What the rules read, from a project's collected nodes (its own and its context, every layer)."""
    nodes = found["nodes"]
    governed = [n for n in nodes.values() if n["kind"] in GOVERNED]
    areas, active = _active(found)
    live = [n for n in governed if n["kind"] == "requirement" and n["state"] == "open"]
    rules = [n for n in nodes.values() if n["kind"] == "native_rule"]
    mapped = _mapped(project)
    return {"adopted": _adopted(project), "governed": len(governed), "areas_read": bool(found.get("areas")),
            "areas": areas, "active_uncaptured": active,
            "requirements": len(live), "untested": sum(1 for n in live if "untested" in n["issues"]),
            **more.untested_facts(project, found),     # FR-GRV2-AC-10: untested_ids, untested_asked
            "rules": len(rules), "rules_tested": sum(1 for n in rules if n["detail"].get("tests")),
            "sources_mapped": mapped, "sources_detected": more.sources_detected(project, mapped),
            "sources_read": isinstance(project.read("native_read.json", None), dict),
            "assessed": _assessed(project, nodes), "starter_only": len(governed) <= STARTER and areas >= 3}


def capture_text(title: str, active: list[tuple[str, int]]) -> str:
    """The change a project gets for its active areas with nothing captured: one card naming every area."""
    named = "; ".join(f"{a} ({n} change{'s' if n != 1 else ''} in 30 days)" for a, n in active[:12])
    more = f"; and {len(active) - 12} more" if len(active) > 12 else ""
    return (f"Capture what {title} needs in the areas that changed with nothing traced: {named}{more}. "
            "For each area: what it must do (requirements) and how we know it works (tests).")[:2000]


def rules(project: Any, f: dict[str, Any]) -> list[dict[str, Any]]:
    """The rules that fire on a project: each with its kind, its words, its operation and arguments."""
    title = str(project.meta.get("title") or project.pid)
    out: list[dict[str, Any]] = []
    if f["adopted"] and not f["areas_read"]:
        out.append({"kind": "areas_not_read", "op": "read_areas", "args": {}, "priority": "P2",
                    "title": "Read the code by area",
                    "said": "its areas were never read, so nothing can be placed or compared by area",
                    "ghost": "Missing: the code read by area", "writes": ["areas.json"]})
    if f["starter_only"]:
        out.append({"kind": "starter_only", "op": "align_scan", "args": {}, "priority": "P2",
                    "title": "Read the code for alignment",
                    "said": f"only {f['governed']} starter records from adoption, with "
                            f"{f['areas']} areas in its code",
                    "ghost": f"Missing: only the starter records from adoption; {f['areas']} areas not captured",
                    "writes": ["alignment/"]})
    if f["active_uncaptured"]:
        n = len(f["active_uncaptured"])
        out.append({"kind": "active_uncaptured", "op": "file_change",
                    "args": {"text": capture_text(title, f["active_uncaptured"])}, "priority": "P3",
                    "title": "Capture what the busy areas need",
                    "said": f"{n} area{'s' if n != 1 else ''} changed in the last 30 days with nothing traced "
                            f"({', '.join(a for a, _ in f['active_uncaptured'][:3])})",
                    "ghost": None, "writes": ["canon/inbox/ (one change card)"]})
    if f["adopted"] and not f["assessed"]:
        out.append({"kind": "no_assessment", "op": "run_assessment", "args": {}, "priority": "P3",
                    "title": "Assess the project", "said": "it was never assessed: no checks to place or compare",
                    "ghost": "Missing: an assessment of the project", "writes": ["assessments/"]})
    if f["sources_mapped"] and not f["sources_read"]:
        out.append({"kind": "sources_unread", "op": "read_sources", "args": {}, "priority": "P3",
                    "title": "Read the project's own sources",
                    "said": f"{f['sources_mapped']} of its own sources are mapped and were never read",
                    "ghost": "Missing: the project's own sources read", "writes": ["native_read.json"]})
    return out + _more_rules(f)


def _more_rules(f: dict[str, Any]) -> list[dict[str, Any]]:
    """Open requirements with no test, and a project's own sources found but none mapped (FR-GRV2-AC-10)."""
    out: list[dict[str, Any]] = []
    ids = f.get("untested_ids") or []
    if ids:
        n, on = len(ids), str(f.get("untested_asked") or "")[:10]
        said = (f"{n} open requirement{'s have' if n != 1 else ' has'} no test ({', '.join(ids[:3])}"
                f"{', ...' if n > 3 else ''})")
        out.append({"kind": "untested", "op": None if on else "ask_agent",       # asked: waits, never asked twice
                    "args": {} if on else {"text": more.ask_text(ids)}, "priority": "P3",
                    "title": "Ask a coding agent for the missing tests",
                    "said": said + (f"; asked a coding agent on {on}, waiting" if on else ""),
                    "ghost": None, "writes": [] if on else ["agent_channel.json (one request)"]})
    found = f.get("sources_detected") or []
    if found and not f["sources_mapped"]:
        out.append({"kind": "sources_unmapped", "op": "map_source", "args": {"key": found[0]["key"]},
                    "priority": "P3", "title": "Map the project's own sources",
                    "said": f"its own plans or test results were found ({more.labels(found)}) and none is mapped",
                    "ghost": "Missing: the project's own sources mapped", "writes": ["native_sources.json"]})
    return out


def fix_id(kind: str) -> str:
    return f"graph.{kind}"


def ghosts(project: Any, found: dict[str, Any], *, prefix: bool) -> dict[str, Any]:
    """The placeholders for one project's view: dashed nodes, each carrying the fix that fills it."""
    from urllib.parse import quote

    f = facts(project, found)
    vid = (lambda nid: f"{project.pid}/{nid}") if prefix else (lambda nid: nid)
    title = str(project.meta.get("title") or project.pid)
    href = f"#/p/{quote(project.pid, safe='')}/graph"
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []

    def ghost(nid: str, label: str, rule: dict[str, Any], near: str | None = None) -> None:
        i = vid(nid)
        nodes[i] = {"id": i, "node": nid, "kind": "gap", "family": "gap", "short": label[:60], "label": label,
                    "state": None, "seq": None, "at": None, "record": "", "href": href, "issues": [],
                    "detail": {"fix": fix_id(rule["kind"]) if rule["op"] else None, "op": rule["op"],
                               "why": rule["said"], "title": rule["title"], "rule": rule["kind"]},
                    "pid": project.pid, "project": title, "context": True, "_text": f"missing {label}".lower()}
        if near and near in found["nodes"]:
            edges.append({"from": i, "to": near, "rel": "lives_in", "origin": "convention", "by": "rule",
                          "proposed": True, "ended": False})

    for rule in rules(project, f):
        if rule["kind"] == "active_uncaptured":
            for area, n in f["active_uncaptured"][:12]:
                ghost(f"gap:area:{area}", f"Missing: what {area} must do ({n} changes in 30 days, nothing traced)",
                      rule, vid(f"area:{area}"))
        elif rule["kind"] == "untested":       # beside each requirement, the rest in one (FR-GRV2-AC-10)
            reqs = more.untested(found)
            for short, nid in reqs[:more.MAX_GHOSTS]:
                ghost(f"gap:test:{short}", f"Missing: a test for {short}", rule, vid(nid))
            if len(reqs) > more.MAX_GHOSTS:
                ghost("gap:test:more", f"Missing: tests for {len(reqs) - more.MAX_GHOSTS} more requirements", rule)
        elif rule["ghost"]:
            ghost(f"gap:{rule['kind']}", rule["ghost"], rule)
    return {"nodes": nodes, "edges": edges, "facts": f}


def provide(factory: Any, project: Any = None) -> list[Fix]:
    """The area's fixes (kernel/fixes.py provider): one Fix per rule, across every project it fires on."""
    from kernel.graph_view import project_found

    projects = [project] if project is not None else [p for p in factory.projects() if not p.pid.startswith("_")]
    by_kind: dict[str, dict[str, Any]] = {}
    for p in projects:
        if p.pid.startswith("_") or p.meta.get("archived"):
            continue
        found = project_found(p)
        if found is None:
            continue
        for rule in rules(p, facts(p, found)):
            if not rule["op"]:          # nothing to apply: it waits (the tests asked of a coding agent)
                continue
            row = by_kind.setdefault(rule["kind"], {"rule": rule, "projects": [], "args": {}, "writes": {},
                                                    "said": []})
            row["projects"].append(p.pid)
            row["args"][p.pid] = rule["args"]
            row["writes"][p.pid] = rule["writes"]
            row["said"].append(f"{p.meta.get('title') or p.pid}: {rule['said']}")
    out = []
    for kind, row in by_kind.items():
        n = len(row["projects"])
        out.append(Fix(id=fix_id(kind), area=AREA, kind=kind, title=row["rule"]["title"], op=row["rule"]["op"],
                       projects=row["projects"], args=row["args"], priority=row["rule"]["priority"], cause=kind,
                       writes=row["writes"],
                       evidence={"said": "; ".join(row["said"][:3]) + (f"; and {n - 3} more" if n > 3 else ""),
                                 "count": n, "href": f"#/p/{row['projects'][0]}/graph" if n == 1 else "#/graph"}))
    return out


__all__ = ["AREA", "capture_text", "facts", "fix_id", "ghosts", "provide", "rules"]
