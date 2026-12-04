"""The one IT view of "what is connected vs needed" (FR-CNX1; FB-0014): every connection the platform made or reads,
and what each project needs connected, in one read model for the cockpit and Ask Rihma.

- ``platform(factory)``: every connection (kernel/itdata_project.py's, with kernel/connect_items.py's coding
  agents, machines and code host), each with where it lives, who wrote it and when, its last test and its Test and
  Disconnect; the matrix of every project against what it needs (the scorecard's connect area, with the agent
  swarm's Claude Code and Cursor columns read from that area beside it); what is needed and not there, each with
  its fix or its Ask Rihma line; the mode (audit only or apply); the credentials by name and the data stores;
- ``project(project)``: the same for one project, with its data flow and what each agent may reach.

A summary says it in one line: how many connections, how many work, fail or were never tested, and what is needed
first. Reading writes nothing.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import connect_items as ci
from kernel import connect_needs, itdata, scorecard
from kernel import connect_signals as cs
from kernel import itdata_project as ip

KINDS = {**ci.KIND_LABEL, **itdata.KIND_LABEL, **cs.KIND_LABEL}   # the Square's sources too (FR-CNX1-AC-8)
ORDER = ("agent", "machine", "code_host", *ip.ORDER, cs.KIND)
RANK = {kind: n for n, kind in enumerate(ORDER)}
SWARM_COLUMNS = (("claude", "Claude Code"), ("cursor", "Cursor"))
UNTESTED = "never tested"


def _sorted(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The new kinds first (what Rihmasto itself wrote), then kernel/itdata_project.py's order; by label within."""
    return sorted(items, key=lambda x: (RANK.get(x["kind"], len(RANK)), x["label"]))


def tested(x: dict[str, Any]) -> str:
    """A connection's last test in a word: passed, failed, never tested, or nothing to measure."""
    h = x.get("health")
    if not h:
        return UNTESTED
    return {True: "passed", False: "failed"}.get(h.get("ok"), "nothing to measure")


def _model_tests(factory: Any, x: dict[str, Any], kept: dict[str, dict[str, Any]]) -> None:
    """A model endpoint is tested by its roles' tiny prompts (Models setup's Test), not by its port answering: its
    word says what those prompts said."""
    roles = list(dict.fromkeys(r.split(" ")[0] for r in x.get("roles") or [] if not r.endswith("(fallback)")))
    tests = {r: kept[r] for r in roles if r in kept}
    x["role_tests"] = tests
    if not roles:
        x["tested"] = "a fallback only"
    elif not tests:
        x["tested"] = UNTESTED
    else:
        x["tested"] = ("failed" if any(not t.get("ok") for t in tests.values()) else
                       "passed" if len(tests) == len(roles) else f"{len(tests)} of {len(roles)} roles tested")


def _finish(factory: Any, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from kernel import model_status

    itdata.with_health(factory, [x for x in items if "state" not in x])     # those read here, not twice
    items = ci.describe(factory, items)
    kept = model_status.kept(factory)
    for x in items:
        x["tested"] = tested(x)
        x["reached"] = (x["health"] or {}).get("at") if (x["health"] or {}).get("ok") else None
        if x["kind"] == "model":
            _model_tests(factory, x, kept)
    return _sorted(items)


# -- the matrix: the connect area with the swarm's two agent columns ------------------------------------------------

def _swarm_cells(factory: Any, pid: str | None) -> dict[str, dict[str, Any]]:
    """Each project's Claude Code and Cursor cells, as the agent swarm measures them (never measured twice)."""
    try:
        g = scorecard.recent(factory, area="swarm", project=pid)
    except KeyError:
        return {}
    return {r["project"]: r["cells"] for r in g["rows"]}


def grid(factory: Any, pid: str | None = None, persona: str | None = None) -> dict[str, Any]:
    """Every project (or one) against what it needs connected: the connect area's columns, then the swarm's."""
    g = scorecard.recent(factory, area="connect", project=pid, persona=persona)
    swarm = _swarm_cells(factory, pid)
    cols = list(g["columns"])
    if swarm:
        cols += [{"key": f"swarm_{k}", "label": label, "why": f"whether {label} sessions here hear a nudge (the agent "
                  "swarm's own measure)", "focus": False} for k, label in SWARM_COLUMNS]
    for r in g["rows"]:
        audit = connect_needs.mode(factory, r["project"]) == "audit"
        for k, _ in SWARM_COLUMNS if swarm else ():
            cell = (swarm.get(r["project"]) or {}).get(k)
            if cell and audit and cell.get("fix"):       # audited only: this view traces it and offers no fix
                cell = {**cell, "fix": None, "why": f"{cell['why']} (audit only: Rihma traces it and offers no fix)"}
            if cell:
                r["cells"][f"swarm_{k}"] = cell
                r["tally"][cell["state"]] = r["tally"].get(cell["state"], 0) + 1
        r["worst"] = scorecard.worst(r["tally"])
    g["columns"] = cols
    g["rows"].sort(key=scorecard._sort_key)
    g["line"] = scorecard.line(g["rows"])
    return g


def needed(g: dict[str, Any]) -> list[dict[str, Any]]:
    """What is needed and not there, worst first: one row per project and column with a problem."""
    labels = {c["key"]: c["label"] for c in g["columns"]}
    out = []
    for r in g["rows"]:
        for key, c in r["cells"].items():
            if c["state"] in scorecard.PROBLEMS:
                out.append({"project": r["project"], "title": r["title"], "column": key,
                            "column_label": labels.get(key), **c})
    return sorted(out, key=lambda n: (scorecard.RANK[n["state"]], n["column"], n["title"].lower()))


def _grouped(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The needs grouped by what they are (the same fix, or the same column and words), the largest first. Each
    project keeps its own label and reason (5 can't hear on one, 22 on another); the group's label drops a count its
    projects do not share, and its reason names the project it is quoted from when they differ."""
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for n in rows:
        key = (n["column"], n.get("fix") or n["label"])
        g = groups.setdefault(key, {"column": n["column"], "column_label": n["column_label"], "state": n["state"],
                                    "label": n["label"], "fix": n.get("fix"), "why": n["why"], "projects": []})
        g["projects"].append({"project": n["project"], "title": n["title"], "why": n["why"], "label": n["label"],
                              "state": n["state"], "evidence_href": n.get("evidence_href")})
    for g in groups.values():
        ps = g["projects"]
        if len({p["label"] for p in ps}) > 1:
            g["label"] = re.sub(r"^\d+\s+", "", g["label"])
        if len({p["why"] for p in ps}) > 1:
            g["why"] = f"{ps[0]['title']}: {ps[0]['why']} (and {len(ps) - 1} more: open the list for each one's own)"
    return sorted(groups.values(), key=lambda g: (scorecard.RANK[g["state"]], -len(g["projects"]), g["column"]))


# -- the summary ---------------------------------------------------------------------------------------------------

def summarize(items: list[dict[str, Any]], needs: list[dict[str, Any]]) -> dict[str, Any]:
    base = itdata.summarize(items)
    on = sum(1 for x in items if x["state"] == "on")
    untested = [x["label"] for x in items if x["tested"] == UNTESTED and x["state"] not in ("off",)]
    groups = _grouped(needs)
    first = groups[0] if groups else None
    line = f"{len(items)} connection{'s' if len(items) != 1 else ''}: {on} on"
    if base["failing"]:
        line += f", {len(base['failing'])} failing ({', '.join(base['failing'][:2])})"
    if base["waiting"]:
        line += f", {len(base['waiting'])} not set up"
    if untested:
        line += f", {len(untested)} never tested"
    line += ". "
    projects = {n["project"] for n in needs}
    line += (f"Needed: {len(needs)} thing(s) on {len(projects)} project(s); first: {first['label']} "
             f"({first['column_label']}) on {len(first['projects'])} project(s)." if first else
             "Every project has what it needs connected.")
    return {**base, "on": on, "untested": untested, "needed": len(needs), "needed_projects": len(projects),
            "groups": groups, "line": line}


# -- what Rihma can fill in for a need that is not a ranked fix ------------------------------------------------------

def helpers(factory: Any, needs: list[dict[str, Any]], pids: list[str]) -> dict[str, Any]:
    """What the view offers beside the ranked fixes: this computer's name and each unknown CI runner (so a person
    says in one click "this computer runs it"), and the local model a confidential project's blocked roles could
    use (Models setup's own offer)."""
    from kernel import confidential_local, machines, project_origin

    runners = []
    for pid in pids:
        if any(n["project"] == pid and n["column"] == "where" and n["state"] == "look" for n in needs):
            runners += [{"project": pid, **r} for r in connect_needs.unknown_runners(factory.project(pid))
                        if r["label"]]
    blocked = any(n["column"] == "models" and n["label"].endswith("blocked") for n in needs)
    try:
        offer = confidential_local.offer() if blocked else None
    except (OSError, ValueError, KeyError):
        offer = None
    return {"this_machine": project_origin.this_machine(machines.listed(factory)), "runners": runners,
            "local_offer": offer}


# -- the read models -------------------------------------------------------------------------------------------------

def platform(factory: Any, persona: str | None = None) -> dict[str, Any]:
    """Every connection of the platform and every project's needs, in one read."""
    from kernel import connect_actions

    view = ip.platform_view(factory)
    items = _finish(factory, connect_actions.inventory(factory, base=view["items"]))
    g = grid(factory, persona=persona)
    needs = needed(g)
    pids = [r["project"] for r in g["rows"]]
    return {"project": None, "items": items, "kinds": KINDS, "summary": summarize(items, needs), "grid": g,
            "needed": needs, "helpers": helpers(factory, needs, pids), "modes": connect_needs.modes(factory),
            "mode": connect_needs.mode(factory),
            "credentials": itdata.credentials(factory, items), "agents": view["agents"], "projects": view["projects"],
            "stores": view["stores"], "checked": ip._checked(factory, items)}


def project(project: Any, persona: str | None = None) -> dict[str, Any]:
    """One project's connections, its needs (its row of the matrix), its data flow and what each agent may reach."""
    from kernel import connect_actions

    factory = project.factory
    view = ip.project_view(project)
    items = _finish(factory, connect_actions.inventory(factory, project, base=view["items"]))
    for x in items:
        if x["kind"] in ("agent", "machine", "code_host"):
            ip._scoped(x, project.pid)
    g = grid(factory, project.pid, persona)
    needs = needed(g)
    return {**view, "items": items, "kinds": KINDS, "summary": summarize(items, needs), "grid": g, "needed": needs,
            "helpers": helpers(factory, needs, [project.pid]), "modes": connect_needs.modes(factory),
            "mode": connect_needs.mode(factory, project.pid),
            "credentials": itdata.credentials(factory, items), "checked": ip._checked(factory, items)}


__all__ = ["KINDS", "grid", "needed", "platform", "project", "summarize", "tested"]
