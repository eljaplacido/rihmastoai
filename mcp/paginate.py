"""Pagination and output-budget bounding for oversized MCP read tools (FR-CTX1 / FR-SYG1-AC-4)."""

from __future__ import annotations

import copy
import json
from typing import Any

BUDGET_CHARS = 7_600  # ~1,900 estimated tokens at 4 chars/token (under OUTPUT_BUDGET = 2,000 tokens)


def compact_len(obj: Any) -> int:
    """Character length of ``obj`` serialized as compact MCP JSON."""
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str))


def parse_window(limit: str | None, offset: str | None, *, default_limit: int,
                 max_limit: int = 200) -> tuple[int, int]:
    """Parse optional string ``limit`` and ``offset`` arguments."""
    lim = default_limit
    off = 0
    if limit is not None:
        try:
            lim = int(limit)
        except ValueError:
            raise ValueError(f"limit must be a positive integer, got {limit!r}") from None
        if lim < 1:
            raise ValueError(f"limit must be at least 1, got {lim}")
        lim = min(lim, max_limit)
    if offset is not None:
        try:
            off = int(offset)
        except ValueError:
            raise ValueError(f"offset must be a non-negative integer, got {offset!r}") from None
        if off < 0:
            raise ValueError(f"offset must be non-negative, got {off}")
    return lim, off


def _compact_req(req: dict[str, Any], *, drop_then: bool = False) -> dict[str, Any]:
    crits = [{"id": c["id"]} if drop_then else {"id": c["id"], "then": str(c.get("then") or "")[:90]}
             for c in req.get("criteria") or []]
    return {"id": req["id"], "statement": str(req.get("statement") or "")[:180], "criteria": crits}


def _plan_single(raw: dict[str, Any], rid: str) -> dict[str, Any]:
    reqs = (raw.get("contract") or {}).get("requirements") or []
    match = [r for r in reqs if r.get("id") == rid]
    if not match:
        raise KeyError(f"no requirement {rid} in {raw.get('project')}")
    crit_ids = {c["id"] for c in match[0].get("criteria") or []}
    tasks = [t for t in raw.get("tasks") or [] if set(t.get("criteria") or []) & crit_ids]
    out = copy.deepcopy(raw)
    out["contract"] = {**out["contract"], "requirements": match}
    out["tasks"] = tasks
    return out


def _fit_plan(build: Any, reqs: list[dict[str, Any]], tasks: list[dict[str, Any]]) -> dict[str, Any]:
    out = build(reqs, tasks)
    if compact_len(out) <= BUDGET_CHARS:
        return out
    reqs = [_compact_req(r) for r in reqs]
    out = build(reqs, tasks)
    if compact_len(out) > BUDGET_CHARS:
        reqs = [_compact_req(r, drop_then=True) for r in reqs]
        out = build(reqs, tasks)
    while compact_len(out) > BUDGET_CHARS and (len(reqs) > 1 or tasks):
        if len(tasks) > len(reqs) or (len(reqs) <= 1 and tasks):
            tasks = tasks[:-1]
        else:
            reqs = reqs[:-1]
        out = build(reqs, tasks)
    return out


def paginate_plan(raw: dict[str, Any], *, limit: str | None = None, offset: str | None = None,
                  requirement: str | None = None) -> dict[str, Any]:
    """Return full plan when within budget, or a budgeted paginated slice / single requirement."""
    if requirement is not None:
        return _plan_single(raw, requirement)
    if limit is None and offset is None and compact_len(raw) <= BUDGET_CHARS:
        return raw
    contract = raw.get("contract") or {}
    all_reqs = list(contract.get("requirements") or [])
    all_tasks = list(raw.get("tasks") or [])
    total_crits = sum(len(r.get("criteria") or []) for r in all_reqs)
    lim, off = parse_window(limit, offset, default_limit=20, max_limit=100)
    reqs, tasks = all_reqs[off:off + lim], all_tasks[off:off + lim]

    def build(r_rows: list[dict[str, Any]], t_rows: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "project": raw.get("project"), "spec": raw.get("spec"),
            "contract": {"revision": contract.get("revision"), "requirements": r_rows,
                         "counts": {"requirements": len(all_reqs), "criteria": total_crits, "tasks": len(all_tasks)}},
            "tasks": t_rows, "note": raw.get("note"),
            "page": {"offset": off, "limit": lim, "shown_requirements": len(r_rows),
                     "more_requirements": max(0, len(all_reqs) - off - len(r_rows)),
                     "shown_tasks": len(t_rows), "more_tasks": max(0, len(all_tasks) - off - len(t_rows))},
        }

    return _fit_plan(build, reqs, tasks) if limit is None else build(reqs, tasks)


def paginate_evidence(raw: dict[str, Any], *, limit: str | None = None, offset: str | None = None,
                      state: str | None = None) -> dict[str, Any]:
    """Return full evidence when within budget, or a filtered/paginated slice."""
    if limit is None and offset is None and state is None and compact_len(raw) <= BUDGET_CHARS:
        return raw
    all_rows = list(raw.get("criteria") or [])
    filtered = [r for r in all_rows if r.get("state") == state] if state else all_rows
    lim, off = parse_window(limit, offset, default_limit=40, max_limit=200)
    rows = [{**r, "then": str(r.get("then") or "")[:140]} for r in filtered[off:off + lim]]

    def build(items: list[dict[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {
            "project": raw.get("project"), "criteria": items, "counts": raw.get("counts") or {},
            "page": {"offset": off, "limit": lim, "total": len(filtered), "shown": len(items),
                     "more": max(0, len(filtered) - off - len(items))},
        }
        if raw.get("note"):
            out["note"] = raw["note"]
        return out

    out = build(rows)
    while limit is None and compact_len(out) > BUDGET_CHARS and len(rows) > 1:
        rows = rows[:max(1, len(rows) // 2)]
        out = build(rows)
    return out


def _shrink_graph(clusters: list[Any], nodes: list[Any], edges: list[Any]) -> tuple[list[Any], list[Any], list[Any]]:
    if len(edges) > 8:
        return clusters, nodes, edges[:max(8, len(edges) // 2)]
    if len(clusters) > 6:
        return clusters[:max(6, len(clusters) // 2)], nodes, edges
    if len(nodes) > 1:
        return clusters, nodes[:max(1, len(nodes) // 2)], edges
    if len(edges) > 1:
        return clusters, nodes, edges[:max(1, len(edges) // 2)]
    return clusters[:1], nodes, edges


def _fit_graph(build: Any, clusters: list[Any], nodes: list[Any], edges: list[Any]) -> dict[str, Any]:
    out = build(clusters, nodes, edges)
    while compact_len(out) > BUDGET_CHARS and (len(edges) > 1 or len(nodes) > 1 or len(clusters) > 1):
        clusters, nodes, edges = _shrink_graph(clusters, nodes, edges)
        out = build(clusters, nodes, edges)
    return out


def paginate_graph(view: dict[str, Any], *, limit: str | None = None, offset: str | None = None) -> dict[str, Any]:
    """Return the graph view unchanged when within budget, or paginate nodes/edges/clusters."""
    if view.get("outcome") != "answered":
        return view
    if limit is None and offset is None and compact_len(view) <= BUDGET_CHARS:
        return view
    all_nodes = list(view.get("nodes") or [])
    all_edges = list(view.get("edges") or [])
    all_clusters = list(view.get("clusters") or [])
    lim, off = parse_window(limit, offset, default_limit=60, max_limit=200)
    nodes, edges = all_nodes[off:off + lim], all_edges[off:off + lim]
    clusters = all_clusters[:min(len(all_clusters), max(lim, 12))]
    issues = list(view.get("issues") or [])[:20]

    def build(c_rows: list[Any], n_rows: list[Any], e_rows: list[Any]) -> dict[str, Any]:
        return {
            "project": view.get("project"), "outcome": "answered", "mode": view.get("mode"),
            "counts": view.get("counts"), "clusters": c_rows, "issues": issues,
            "nodes": n_rows, "edges": e_rows, "offset": off,
            "more": {"nodes": max(0, len(all_nodes) - off - len(n_rows)),
                     "edges": max(0, len(all_edges) - off - len(e_rows)),
                     "clusters": max(0, len(all_clusters) - len(c_rows))},
            "layers": view.get("layers"),
        }

    return _fit_graph(build, clusters, nodes, edges) if limit is None else build(clusters, nodes, edges)


def _slice_markdown(md: str, off: int, lim: int) -> str:
    if off >= len(md):
        return ""
    end = min(len(md), off + lim)
    if end < len(md):
        nl = md.rfind("\n", off, end)
        if nl > off:
            end = nl + 1
    return md[off:end]


def paginate_handoff(raw: dict[str, Any], *, limit: str | None = None, offset: str | None = None) -> dict[str, Any]:
    """Return handoff unchanged when within budget and unpaged, else paginate ``markdown`` by line boundaries."""
    if limit is None and offset is None and compact_len(raw) <= BUDGET_CHARS:
        return raw
    md = str(raw.get("markdown") or "")
    out = copy.deepcopy(raw)
    brief = out.get("brief")
    if limit is None and isinstance(brief, dict) and isinstance(brief.get("criteria"), list) and len(brief["criteria"]) > 20:
        brief["criteria"] = brief["criteria"][:20]
    shell = compact_len({**out, "markdown": ""})
    default_lim = max(400, BUDGET_CHARS - shell - 220)
    lim, off = parse_window(limit, offset, default_limit=default_lim, max_limit=20_000)
    chunk = _slice_markdown(md, off, lim)
    next_off = off + len(chunk) if off + len(chunk) < len(md) else None
    out["markdown"] = chunk
    out["page"] = {"offset": off, "shown_chars": len(chunk), "total_chars": len(md),
                   "more_chars": max(0, len(md) - off - len(chunk)), "next_offset": next_off}
    return out


def _shrink_questions(questions: list[dict[str, Any]], *, drop_rows: bool = False) -> list[dict[str, Any]]:
    return [{**q, "rows": [] if drop_rows else list(q.get("rows") or [])[:2]} for q in questions]


def paginate_insights(raw: dict[str, Any], *, limit: str | None = None, offset: str | None = None,
                      dimension: str | None = None) -> dict[str, Any]:
    """Return insights unchanged when within budget and unpaged, or filter by dimension and paginate questions."""
    out = copy.deepcopy(raw)
    ins = out.get("insights")
    if dimension is not None and isinstance(ins, dict) and ins.get("available") is not False:
        if dimension not in ins:
            raise KeyError(f"no insights dimension {dimension!r}")
        out["insights"] = {dimension: ins[dimension]}
    if limit is None and offset is None and dimension is None and compact_len(out) <= BUDGET_CHARS:
        return out
    lens = out.get("lens")
    if not isinstance(lens, dict) or not isinstance(lens.get("questions"), list):
        return out
    all_qs = list(lens["questions"])
    lim, off = parse_window(limit, offset, default_limit=8, max_limit=50)
    qs = all_qs[off:off + lim]

    def build(q_rows: list[dict[str, Any]], *, drop_rows: bool = False, trim_nvs: bool = False) -> dict[str, Any]:
        cur_lens = {**lens, "questions": _shrink_questions(q_rows, drop_rows=drop_rows)}
        if trim_nvs and isinstance(cur_lens.get("now_vs_should"), dict):
            cur_lens["now_vs_should"] = {"line": cur_lens["now_vs_should"].get("line"),
                                         "worst": cur_lens["now_vs_should"].get("worst")}
        return {**out, "lens": cur_lens,
                "page": {"offset": off, "limit": lim, "total_questions": len(all_qs),
                         "more_questions": max(0, len(all_qs) - off - len(q_rows))}}

    res = build(qs)
    if limit is None and compact_len(res) > BUDGET_CHARS:
        res = build(qs, drop_rows=True, trim_nvs=True)
        while compact_len(res) > BUDGET_CHARS and len(qs) > 1:
            qs = qs[:max(1, len(qs) // 2)]
            res = build(qs, drop_rows=True, trim_nvs=True)
    return res
