"""What each agent knows (FR-CTX2-AC-1, docs/guides/context-and-data.md): kinds of project knowledge x context packs.

The Context view listed each Rihma agent's pack one row at a time; nothing said which kinds of the project's
knowledge reach which agent, or what Rihmasto holds and does not give. ``reach(factory, project, persona)`` reads:

- **held**: per kind (kernel/context_reach_kinds.py ``KINDS``), how many of it the project's own records hold and
  where (its own plans read from its repository, the canon's decisions and questions, the spec, the contract's
  tasks, the files of its code, its rules for AI tools, the structure scan, the assessment, the checks' results,
  the declared integrations and its incidents);
- **given**: per pack, the kinds its parts carry, from the parts' sources (``classify``) and, for Ask Rihma, from
  what its snapshot carries; the packs are the ones kept (kernel/context_packs.py ``kept``), never built again
  per call;
- **a cell** per kind and pack: ``given``; ``cut`` (given, but the part says it was cut or the pack's compressed
  entries name it); ``held`` (held, needed, not given: a gap); ``none`` (the records hold none of it); ``na`` (the
  pack does not need it: never a gap); ``tool`` (the MCP tools answer it on request); ``unbuilt`` (the pack cannot
  be built yet, and why: never a gap).

Only names, sizes and paths: never a part's content. Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import context_reach_kinds as rk
from kernel.data_sources import plural as _n

STATES = {"given": "given", "cut": "given, cut to fit", "held": "held but not given", "none": "not in the records",
          "na": "not needed", "tool": "on request (MCP)", "unbuilt": "not built yet"}


def _int(v: Any) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) else len(v) if isinstance(v, (list, dict)) else 0


def _code(project: Any) -> tuple[int, str]:
    inv = project.read("inventory.json", None)
    if isinstance(inv, dict) and _int(inv.get("files")):
        return _int(inv.get("files")), "inventory.json"
    mp = project.read("material.json", None)
    if isinstance(mp, dict) and _int((mp.get("totals") or {}).get("files")):
        return _int(mp["totals"]["files"]), "material.json"
    return (1, "repo.git") if project.path("repo.git").exists() else (0, "repo.git")


def _conventions(project: Any) -> int:
    mp = project.read("material.json", None) or {}
    ctx = mp.get("agent_context") if isinstance(mp.get("agent_context"), dict) else \
        project.read("agent_context.json", None)
    return sum(_int(ctx.get(k)) for k in ("instructions", "stated", "skills")) if isinstance(ctx, dict) else 0


def _structure(project: Any) -> int:
    scan = project.read("alignment/scan.json", None)
    if not isinstance(scan, dict):
        return 0
    prop = scan.get("proposal")
    prop = prop if isinstance(prop, dict) else {}
    return _int(prop.get("items")) or _int(scan.get("items")) or sum(_int(v) for v in (scan.get("structure")
                                                                                        or {}).values())


def _findings(project: Any) -> tuple[int, str]:
    idx = project.read("assessments/index.json", None)
    last = idx[-1] if isinstance(idx, list) and idx and isinstance(idx[-1], dict) else None
    if last is None:
        return 0, "assessments/"
    counts = last.get("counts")
    counts = counts if isinstance(counts, dict) else {}
    return _int(counts.get("findings")), f"assessments/{last.get('id', '')}.json"


def _incidents(project: Any) -> int:
    from kernel import incidents as kinc

    try:
        return len(kinc.incidents(project.factory, pid=project.pid, limit=100000))
    except Exception:  # noqa: BLE001 - incidents that cannot be read count as none here, never an error
        return 0


def _obj(project: Any, name: str) -> dict[str, Any]:
    got = project.read(name, None)
    return got if isinstance(got, dict) else {}


def _goal(project: Any, canon: Any) -> dict[str, Any]:
    source, adopted = _obj(project, "source.json"), _obj(project, "adopted.json")
    count = 1 if source.get("text") or adopted or canon.brief.strip() else 0
    return {"count": count, "path": "source.json" if source else "adopted.json" if adopted else "canon/brief.md"}


def held(project: Any) -> dict[str, dict[str, Any]]:
    """Per kind: how many the project's records hold, and where."""
    from kernel.canon import Canon

    canon = Canon(project)
    spec, contract = _obj(project, "spec.json"), _obj(project, "contract.json")
    native = _obj(project, "native_read.json")
    code, code_path = _code(project)
    found, found_path = _findings(project)
    return {
        "goal": _goal(project, canon),
        "code": {"count": code, "path": code_path},
        "conventions": {"count": _conventions(project), "path": "agent_context.json"},
        "own_plans": {"count": sum(_int(native.get(k)) for k in ("requirements", "findings", "tasks", "results")),
                      "path": "native_read.json"},
        "spec": {"count": _int(spec.get("requirements")), "path": "spec.json"},
        "tasks": {"count": _int(contract.get("tasks")), "path": "contract.json"},
        "decisions": {"count": len(canon.decisions()), "path": "canon/decisions.json"},
        "questions": {"count": len(canon.questions()) + len(canon.assumptions()),
                      "path": "canon/questions.json, canon/assumptions.json"},
        "structure": {"count": _structure(project), "path": "alignment/scan.json"},
        "findings": {"count": found, "path": found_path},
        "checks": {"count": len(_obj(project, "checks/results.json")), "path": "checks/results.json"},
        "integrations": {"count": _int(spec.get("integrations")), "path": "spec.json integrations"},
        "incidents": {"count": _incidents(project), "path": "the home's incidents (heal/)"},
    }


def _parts(pack: dict[str, Any]) -> list[dict[str, Any]]:
    return ([pack["system"]] if pack.get("system") else []) + list(pack.get("parts") or [])


def given(pack: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per kind the pack's parts carry: the first such part's name, source and size, and whether it was cut."""
    out: dict[str, dict[str, Any]] = {}
    cut_kinds = rk.compressed_kinds(pack.get("compressed") or [])
    for x in _parts(pack):
        kinds = set(rk.classify(x.get("source", "")) or ())
        if str(x.get("source", "")).startswith("kernel/assistant_snapshot.py"):
            kinds |= rk.snapshot_kinds(x.get("content") or "")
        for k in kinds:
            row = out.setdefault(k, {"part": x.get("name"), "source": x.get("source"), "chars": 0, "tokens": 0,
                                     "cut": False})
            row["chars"] += int(x.get("chars") or 0)
            row["tokens"] += int(x.get("tokens") or 0)
            row["cut"] = row["cut"] or bool(x.get("cut")) or k in cut_kinds
    return out


def _cell(kind: str, pack: dict[str, Any], got: dict[str, dict[str, Any]], have: dict[str, Any]) -> dict[str, Any]:
    need = rk.NEEDS.get(pack["id"], {}).get(kind)
    label, count, where = rk.LABEL[kind].lower(), have["count"], have["path"]
    if pack.get("unavailable"):
        return {"state": "unbuilt", "why": f"{pack['label']} is not built yet: {pack['unavailable']}"}
    if kind in got:
        g = got[kind]
        state = "cut" if g["cut"] else "given"
        why = (f"{pack['label']} is given {label} in its part \"{g['part']}\" ({_n(g['chars'], 'character')} from "
               f"{g['source']})" + ("; cut to fit its budget" if g["cut"] else ""))
        return {"state": state, "why": why, "part": g["part"], "source": g["source"], "chars": g["chars"],
                "tokens": g["tokens"]}
    if need == rk.TOOL:
        return {"state": "tool" if count else "none",
                "why": f"a coding agent asks the MCP tools for {label} when it needs it" if count else
                f"the records hold no {label} yet"}
    if need != rk.NEEDED:
        return {"state": "na", "why": f"{pack['label']} does not need {label}"}
    if not count:
        return {"state": "none", "why": f"the records hold no {label} yet ({where})"}
    return {"state": "held", "why": f"{_n(count, 'item')} of {label} held in {where}, and {pack['label']} needs "
                                    f"it, but none of its parts carries it", "held_in": where}


def _packs(factory: Any, project: Any, persona: str | None) -> tuple[list[dict[str, Any]], str, bool]:
    from kernel import context_packs

    got = context_packs.kept(factory, project, persona=persona)
    return list(got.value), got.measured_at, got.stale


def _column(p: dict[str, Any]) -> dict[str, Any]:
    from kernel.context_parts import summary

    if p.get("unavailable"):
        return {"id": p["id"], "label": p["label"], "unavailable": p["unavailable"]}
    s = summary(p)
    return {"id": p["id"], "label": p["label"], "tokens": s["with_system"], "budget": s["budget"],
            "over_budget": s["over_budget"]}


def reach(factory: Any, project: Any, persona: str | None = None) -> dict[str, Any]:
    """The kinds x packs matrix of the project (see the module's notes). Writes nothing."""
    packs, measured_at, stale = _packs(factory, project, persona)
    have = held(project)
    cols = [_column(p) for p in packs]
    cells: dict[str, dict[str, dict[str, Any]]] = {k: {} for k in rk.KIND_IDS}
    for p in packs:
        got = {} if p.get("unavailable") else given(p)
        for k in rk.KIND_IDS:
            cells[k][p["id"]] = _cell(k, p, got, have[k])
    lacking = {k: [c for c in cols if cells[k][c["id"]]["state"] == "held"] for k in rk.KIND_IDS}
    kinds = [{"kind": k, "label": label, "held": have[k], "gaps": len(lacking[k])} for k, label in rk.KINDS]
    gaps = [{"kind": k, "label": rk.LABEL[k], "held": have[k], "packs": [c["id"] for c in lacking[k]],
             "labels": [c["label"] for c in lacking[k]]} for k in rk.KIND_IDS if lacking[k]]
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "kinds": kinds,
            "packs": cols, "cells": cells, "gaps": gaps, "states": STATES, "line": line(project, gaps, cols),
            "measured_at": measured_at, "refreshing": stale}


def line(project: Any, gaps: list[dict[str, Any]], cols: list[dict[str, Any]]) -> str:
    """One plain sentence: what is held and not given to whom, from the gaps."""
    title = project.meta.get("title") or project.pid
    built = sum(1 for c in cols if not c.get("unavailable"))
    if not gaps:
        return (f"{title}: every kind of knowledge its records hold reaches the {_n(built, 'agent')} built that need "
                "it.")
    said = "; ".join(f"{g['label'].lower()} ({_n(g['held']['count'], 'item')} in {g['held']['path']}) not given to "
                     + ", ".join(g["labels"][:4]) for g in gaps[:3])
    return f"{title}: {_n(len(gaps), 'kind')} of knowledge held but not given where needed: {said}."


__all__ = ["STATES", "given", "held", "line", "reach"]
