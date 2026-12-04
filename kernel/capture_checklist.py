"""What Rihmasto captured of a project, area by area, with the next step for each (FR-CAP1-AC-3, M-085).

``checklist(factory, project, persona=)`` reads the project's records (never its repository: the scan did that) and
says, for each context area, one of:

- **captured**: a person accepted the alignment's items for it, or Rihmasto's own records hold it;
- **proposed**: the latest scan proposes items for it that no one has decided yet;
- **missing**: Rihmasto looked and found nothing: what would appear, and how to add it;
- **not measured**: nothing was looked at yet (no scan, or no repository of its own), with why; never "missing"
  and never 0.

Each area has one next step (an Ask Rihma operation, or a route with its control) and the roles it matters most to
(developer, IT or compliance, business owner); the persona asking sees its own areas first. The checklist is this
project's; its areas and rules are the platform's defaults, the same for every project. Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

STATES = {"captured": ("good", "check-circle", "captured"), "proposed": ("info", "inbox", "proposed"),
          "missing": ("warning", "alert", "missing"), "not_measured": ("nm", "dashed", "not measured")}
DEV, OPS, BIZ = "developer", "it", "business_owner"
# area id, label, the alignment group (and context kind) it reads, roles, what would appear when it is found
AREAS: tuple[tuple[str, str, str | None, str | None, tuple[str, ...], str], ...] = (
    ("description", "What it is for", None, None, (BIZ, DEV), "a brief of what the project is for and for whom"),
    ("specs", "Specs and requirements", "requirements", None, (BIZ, DEV), "its specs, stories or PRDs as requirements"),
    ("trace", "Criteria and tests trace", "trace", None, (DEV, "compliance"), "each test linked to the criterion it "
                                                                              "checks"),
    ("tasks", "Tasks and the Board", "tasks", None, (DEV, BIZ), "its task lists, done or open"),
    ("decisions", "Decisions", "decisions", None, (DEV, "compliance"), "its architecture decision records"),
    ("contracts", "API contracts", "contracts", None, (DEV, OPS), "its OpenAPI or AsyncAPI contracts, kept as "
                                                                  "references"),
    ("ci", "CI/CD", "context", "ci", (DEV, OPS), "each CI file, its jobs and whether they run the tests"),
    ("infra", "Infrastructure", "context", "infra", (OPS, "compliance"), "its containers, services, cloud and "
                                                                         "databases"),
    ("ide", "IDE and AI tools", "context", "ide", (DEV, OPS), "the instructions, skills, MCP servers and hooks its AI "
                                                              "tools read"),
    ("channels", "Team channels", "context", "channels", (DEV, BIZ), "links to where the team works (Slack, Teams, "
                                                                     "Matrix, Discord...)"),
    ("signals", "What users say", None, None, (BIZ, "product_owner"), "a connected source of what its users say"),
    ("runs", "Where it runs", None, None, (OPS, BIZ), "its deployments and destinations"),
    ("parts", "Parts and machines", None, None, (DEV, OPS), "the folders and machines it is made of"),
    ("docs", "Docs and architecture", "context", "architecture", (DEV, BIZ), "its architecture documents"),
)


def _step(label: str, *, op: str | None = None, route: str | None = None, control: str | None = None,
          args: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"label": label, "op": op, "route": route, "control": control, "args": args or {}}


def _scan(project: Any) -> dict[str, Any] | None:
    from kernel import alignment_records

    if not alignment_records.applies(project):
        return None
    return alignment_records.view(project)


def _items(view: dict[str, Any] | None, group: str, kind: str | None) -> list[dict[str, Any]]:
    if not view or not view.get("scanned"):
        return []
    g: dict[str, Any] = next((x for x in view.get("groups") or [] if x["id"] == group), {"items": []})
    return [i for i in g["items"] if kind is None or i.get("kind") == kind]


def _records_hold(project: Any, area: str) -> int:
    """How much Rihmasto's own records hold for an area, without a scan."""
    contract = project.read("contract.json", None) or {}
    if area == "specs":
        return len(contract.get("requirements") or [])
    if area == "tasks":
        return len(contract.get("tasks") or [])
    if area == "trace":
        return sum(len(r.get("acceptance") or r.get("criteria") or []) for r in contract.get("requirements") or []
                   if isinstance(r, dict))
    return 0


def _unscanned(project: Any, view: dict[str, Any] | None, area: str) -> dict[str, Any] | None:
    """The state before the items of a scan can say it: no repository of its own, or not read yet."""
    if view is None or not view.get("applies", True):
        held = _records_hold(project, area)
        if held:
            return {"state": "captured", "said": f"{held} in Rihmasto's records", "next": None}
        return {"state": "not_measured", "said": "built here: it has no repository of its own to read this from",
                "next": None}
    if not view.get("scanned"):
        return {"state": "not_measured", "said": "its repository has not been read yet",
                "next": _step("Read the repository", op="align_scan", control="align_scan")}
    return None


def _from_items(took: list[dict[str, Any]], waiting: list[dict[str, Any]], review: dict[str, Any]
                ) -> dict[str, Any] | None:
    """Captured (accepted items, more maybe proposed) or proposed (items wait for a person); None for neither."""
    if took:
        more = f"; {len(waiting)} more proposed" if waiting else ""
        return {"state": "captured", "said": f"{len(took)} accepted{more}", "next": review if waiting else None,
                "source": took[0]["source"].get("path")}
    if not waiting:
        return None
    n = len(waiting)
    accept = _step(f"Accept {n} proposed item{'s' if n != 1 else ''}", op="decide_alignment", route=review["route"],
                   control="align_decide", args={"items": [i["id"] for i in waiting], "verdict": "accept"})
    return {"state": "proposed", "said": f"{n} proposed, waiting for a person", "next": accept,
            "source": waiting[0]["source"].get("path")}


def _aligned(project: Any, view: dict[str, Any] | None, area: str, group: str, kind: str | None, would: str
             ) -> dict[str, Any]:
    early = _unscanned(project, view, area)
    if early is not None:
        return early
    items = _items(view, group, kind)
    review = _step("Review the proposed items", route=f"#/p/{project.pid}/align?group={group}", control="align_decide")
    got = _from_items([i for i in items if i.get("status") == "accepted"],
                      [i for i in items if i.get("status") in ("open", "changed")], review)
    if got is not None:
        return got
    held = _records_hold(project, area)
    if held:
        return {"state": "captured", "said": f"{held} in Rihmasto's records", "next": None}
    return {"state": "missing", "said": f"the last scan found none: {would} would appear here", "next":
            _missing_step(project, area)}


def _missing_step(project: Any, area: str) -> dict[str, Any]:
    pid = project.pid
    if area == "ide":
        return _step("Connect the IDE", op="ide_connect", route=f"#/p/{pid}/overview", control="ide_connect",
                     args={"tool": "claude"})
    if area == "channels":
        return _step("Add a channel link to its README or CONTRIBUTING, then read the repository again",
                     op="align_scan", control="align_scan")
    if area == "ci":
        return _step("Add a CI workflow that runs the tests, then read the repository again", op="align_scan",
                     control="align_scan")
    return _step("Add it to the repository, then read it again", route=f"#/p/{pid}/align", control="align_scan")


def _readme(project: Any) -> str | None:
    """The README at the root of the project's committed tree, when it has one."""
    from kernel import signal_detect

    tree = signal_detect.tree(project)
    return next((r for r in tree.files if "/" not in r and r.lower().startswith("readme")), None) if tree else None


def _counted(n: int, word: str, said: str) -> str:
    return f"{n} {word}{'s' if n != 1 else ''}{said}"


def _description(project: Any) -> dict[str, Any]:
    from kernel.canon import Canon

    text = Canon(project).brief.strip() or str((project.read("source.json", None) or {}).get("text") or "")
    if text.strip():
        return {"state": "captured", "said": "a brief of what it is for", "source": "canon/brief.md", "next": None}
    readme = _readme(project)
    if readme:
        return {"state": "captured", "said": "its README says what it is for", "source": readme, "next": None}
    return {"state": "missing", "said": "no brief yet: say what it is for and for whom",
            "next": _step("Set up this project", route=f"#/p/{project.pid}/overview", control="setup_checklist")}


def _signals(project: Any) -> dict[str, Any]:
    from kernel import signal_sources

    n = len(signal_sources.sources(project))
    if n:
        return {"state": "captured", "said": _counted(n, "source", " of what users say connected"), "next": None}
    return {"state": "missing", "said": "no source of what its users say is connected",
            "next": _step("Collect signals from where users talk", route="#/square", control="signal_collect")}


def _runs(project: Any) -> dict[str, Any]:
    from kernel import destinations

    found = [d for g in destinations.view(project)["groups"].values() for d in g]
    if found:
        return {"state": "captured", "said": _counted(len(found), "destination", ""), "next": None}
    return {"state": "missing", "said": "no deployment or destination is known yet",
            "next": _step("Open Destinations", route=f"#/p/{project.pid}/destinations", control="destinations_check")}


def _parts(project: Any) -> dict[str, Any]:
    from kernel import project_origin

    rows = project_origin.folders(project)
    if rows:
        return {"state": "captured", "said": _counted(len(rows), "folder", " and parts"), "next": None}
    return {"state": "not_measured", "said": "no folder of its own on this machine to read its parts from",
            "next": _step("Add a folder as a part", control="parts", route=f"#/p/{project.pid}/overview")}


OWN = {"description": _description, "signals": _signals, "runs": _runs}


def _own(project: Any, area: str) -> dict[str, Any]:
    """The areas Rihmasto's own records hold: what it is for, what users say, where it runs, its parts."""
    return OWN.get(area, _parts)(project)


def _area(project: Any, view: dict[str, Any] | None, row: tuple[Any, ...]) -> dict[str, Any]:
    area, label, group, kind, roles, would = row
    try:
        got = _aligned(project, view, area, group, kind, would) if group else _own(project, area)
    except (OSError, ValueError, KeyError) as exc:
        got = {"state": "not_measured", "said": f"could not be read now ({type(exc).__name__})", "next": None}
    tone, icon, word = STATES[got["state"]]
    return {"id": area, "label": label, "roles": list(roles), "tone": tone, "icon": icon, "word": word,
            "would": would, "source": got.get("source"), **got}


def checklist(factory: Any, project: Any, persona: str | None = None) -> dict[str, Any]:
    """Every area's state and next step; the persona's own areas first."""
    view = _scan(project)
    rows = [_area(project, view, row) for row in AREAS]
    if persona:
        rows.sort(key=lambda r: 0 if persona in r["roles"] else 1)
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in STATES}
    title = project.meta.get("title") or project.pid
    line = (f"{title}: {counts['captured']} of {len(rows)} areas captured, {counts['proposed']} proposed, "
            f"{counts['missing']} missing, {counts['not_measured']} not measured.")
    return {"project": project.pid, "title": title, "areas": rows, "counts": counts, "line": line,
            "scope": "this project; the areas and their rules are the platform's defaults",
            "scanned": bool(view and view.get("scanned")), "persona": persona,
            "states": [{"state": s, "tone": t, "icon": i, "word": w} for s, (t, i, w) in STATES.items()]}


__all__ = ["AREAS", "STATES", "checklist"]
