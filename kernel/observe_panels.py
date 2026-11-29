"""Rich read-only panel data for the observer page (``POST /o/api/panel``).

Serves the real visual views of a project (Overview with stage stepper/health/WIP, organic Live map,
Development Board lanes, Knowledge graph SVG model, Deploy & runtime reach / Destinations, and live
Context with origin references and visibility gaps) strictly within the observer link's scope, read-only,
and with every string passed through ``mask_text`` so credentials or secrets are never exposed.
"""

from __future__ import annotations

from typing import Any

from kernel import assistant_live, destinations, devboard, graph_view, mycelium, observe, status, wip
from kernel.canon import Canon
from kernel.incidents import mask_text
from kernel.store import STAGES, Factory, Project

PANELS = ("overview", "map", "board", "graph", "destinations", "context")


def _mask(value: Any, *, depth: int = 0) -> Any:
    if depth > 8:
        return None
    if isinstance(value, str):
        return mask_text(value, 600)
    if isinstance(value, list):
        return [_mask(v, depth=depth + 1) for v in value[:120]]
    if isinstance(value, dict):
        return {str(k): _mask(v, depth=depth + 1) for k, v in value.items()}
    return value


def _choose(factory: Factory, link: dict[str, Any], pid: str | None) -> Project | None:
    shown = observe.in_scope(factory, link)
    by_id = {p.pid: p for p in shown}
    if pid and pid in by_id:
        return by_id[pid]
    return shown[0] if shown else None


def _safe(fn: Any, default: Any) -> Any:
    try:
        return fn()
    except Exception:  # read-only panel must degrade gracefully if one subsystem is unmeasured
        return default


def _wip_block(wip_s: dict[str, Any]) -> dict[str, Any]:
    changed = wip_s.get("changed")
    total = changed.get("total", 0) if isinstance(changed, dict) else 0
    return {
        "measured": bool(wip_s.get("measured")),
        "branch": wip_s.get("branch"),
        "changed": total,
        "said": wip_s.get("said") or wip_s.get("why") or "",
        "last_commit_at": wip_s.get("last_commit_at"),
    }


def _counts_block(cards: list[dict[str, Any]], open_decisions: int, pipelines: int) -> dict[str, int]:
    return {
        "board_cards": len(cards),
        "in_progress": sum(1 for c in cards if c.get("lane") == "in_progress"),
        "blocked": sum(1 for c in cards if c.get("lane") == "blocked"),
        "done": sum(1 for c in cards if c.get("lane") == "done"),
        "open_decisions": open_decisions,
        "pipelines": pipelines,
    }


def _overview(project: Project) -> dict[str, Any]:
    meta = project.meta
    raw_stage = meta.get("stage")
    stage: int = raw_stage if isinstance(raw_stage, int) else 1
    now_s = _safe(lambda: status.now(project), {"state": "working", "line": ""})
    health_s = _safe(lambda: status.health(project), {"state": "not_measured", "reasons": []})
    wip_s = _safe(lambda: wip.read(project), {"measured": False})
    pipes = _safe(lambda: mycelium.ci_pipelines(project), [])
    board_s = _safe(lambda: devboard.board(project), {"cards": []})
    canon = Canon(project)
    cards = board_s.get("cards") or []
    stages = [{"n": n, "name": name, "current": n == stage, "done": n < stage} for n, name in sorted(STAGES.items())]
    return {
        "title": meta.get("title") or project.pid,
        "profile": meta.get("profile") or meta.get("source_kind") or "project",
        "maturity": meta.get("maturity") or "",
        "mode": meta.get("mode") or "",
        "stage": stage,
        "stages": stages,
        "now": now_s,
        "health": health_s,
        "brief": (canon.brief or "").strip()[:800],
        "wip": _wip_block(wip_s),
        "counts": _counts_block(cards, len(canon.cards(state="open")), len(pipes)),
        "pipelines": pipes,
    }


def _map(project: Project) -> dict[str, Any]:
    g = _safe(lambda: mycelium.graph(project), {"nodes": [], "edges": [], "layers": ["soil", "core", "canopy"]})
    # Guests view nodes read-only inside /o/, never via authenticated cockpit routes.
    nodes = [{k: v for k, v in n.items() if k != "route"} for n in g.get("nodes") or []]
    return {**g, "nodes": nodes}


def _board(project: Project) -> dict[str, Any]:
    b = _safe(lambda: devboard.board(project), {"cards": [], "lanes": []})
    lanes = ["planned", "in_progress", "in_review", "blocked", "done"]
    cards = []
    for c in (b.get("cards") or [])[:120]:
        cards.append({
            "id": c.get("id") or "",
            "title": c.get("title") or "",
            "lane": c.get("lane") or "planned",
            "status": c.get("status") or "",
            "source": c.get("source") or c.get("kind") or "task",
            "harness": c.get("harness") or "",
            "why": c.get("why") or "",
        })
    return {"lanes": lanes, "cards": cards, "counts": {ln: sum(1 for c in cards if c["lane"] == ln) for ln in lanes}}


def _graph(project: Project) -> dict[str, Any]:
    f = graph_view.parse_filters({})
    g = _safe(lambda: graph_view.project_view(project, f), {"outcome": "empty", "nodes": [], "edges": []})
    nodes = [{k: v for k, v in n.items() if k != "href"} for n in g.get("nodes") or []]
    return {**g, "nodes": nodes}


def _destinations(project: Project) -> dict[str, Any]:
    d = _safe(lambda: destinations.view(project), {"groups": {}, "summary": {}})
    pipes = _safe(lambda: mycelium.ci_pipelines(project), [])
    return {"destinations": d, "pipelines": pipes}


def _context(project: Project) -> dict[str, Any]:
    live = _safe(lambda: assistant_live.gather(project), {})
    return {"live": live}


BUILDERS = {
    "overview": _overview,
    "map": _map,
    "board": _board,
    "graph": _graph,
    "destinations": _destinations,
    "context": _context,
}


def panel(factory: Factory, link: dict[str, Any], pid: str | None, view: str) -> dict[str, Any]:
    """Return one secret-masked, read-only visual panel for ``view`` within the observer link's scope."""
    project = _choose(factory, link, pid)
    if project is None:
        return {"ok": False, "view": view, "data": None}
    name = view if view in BUILDERS else "overview"
    data = BUILDERS[name](project)
    return _mask({"ok": True, "pid": project.pid, "title": project.meta.get("title") or project.pid,
                  "view": name, "data": data})


__all__ = ["PANELS", "panel"]
