"""Organic clusters on the knowledge graph (FR-GRV2): how its records group, and how well each group is covered.

The owner (2026-11-30, FB-0019): the Knowledge graph was rows; he wants it to cluster organically, with ways to
explore it, per project and across all. A person chooses how the records group, the **mode**:

- ``kind``: by family (what was asked, who decided, what was built, where it lives in the project);
- ``area``: by the area of the repository each record lives in (kernel/graph_context.py places them), a record
  with no place of its own taking its neighbours' area, else "Not placed in an area";
- ``community``: by the links themselves, found by label propagation: deterministic (a fixed order from a hash
  of the ids, ties to the smallest label, at most 30 rounds), leaving out people, models and the busiest hubs (the
  top 5% by links) so one person who signed fifty decisions never swallows the map; they join their neighbours'
  community afterwards, and communities of one or two records are gathered as "Loose records";
- ``time``: by when each record was made, in buckets that fit the span (6 hours, a day, a week or a month);
  records with no time of their own (a test, a person) are "No time of its own";
- ``project``: by project (the page across projects);
- ``group``: by the groups people named (kernel/graph_groups.py);
- ``persona``: by who decided: a decision's persona, else the persona most of the decisions within two links
  carry, else "Nobody decided yet".

``auto`` picks ``project`` across projects, ``area`` for a project whose areas were read, else ``community``.

``summarise`` gives each cluster its numbers, the ones the coverage strip compares: its size and kinds, how much
of what can be tested is (requirements in force and the project's own rules), its issues, the placeholders of
what is missing in it, the commits of the last 30 days, the failed assessment checks and the open findings, and a
gap score (untested + 2 x contradictions + missing + 5 when an area moved with nothing captured) that sorts the
strip worst first. ``explain`` says in words why the members are together. Reading only.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any

MODES = ("auto", "kind", "area", "community", "time", "project", "group", "persona")
MODE_WORDS = {"kind": "kind of record", "area": "area of the code", "community": "links between records",
              "time": "time", "project": "project", "group": "named group", "persona": "who decided"}
FAMILY_LABEL = {"asked": "What was asked and agreed", "decided": "Who decided, and what changed",
                "built": "What was built and checked", "where": "Where it lives in the project",
                "gap": "What is missing", "other": "Other records"}
HUB_KINDS = ("person", "model")
HUB_MIN = 40                  # a node with more links than this and in the top 5% is a hub, left out of propagation
PLACEMENT = ("lives_in", "evidence_in")
SLOTS = 7                     # the seven largest clusters get a colour slot, the rest share "other"
ROUNDS = 30
LOOSE, UNPLACED, NO_TIME = "Loose records", "Not placed in an area", "No time of its own"
NOBODY, NO_GROUP = "Nobody decided yet", "Not in a named group"
PERSPECTIVE_PERSONA = {"business": "business_owner", "end_user": "end_user", "it_security": "it", "cicd": "operations",
                       "maintenance": "developer", "delivery": "developer", "compliance": "compliance"}
SEVERE = {"overturned", "refuted_basis", "broken_link", "ambiguous"}


def resolve(mode: str, scope: str, has_areas: bool) -> str:
    """The mode a view uses: ``auto`` made concrete."""
    if mode and mode != "auto":
        return mode
    if scope == "factory":
        return "project"
    return "area" if has_areas else "community"


def _adjacency(ids: set[str], edges: list[dict[str, Any]]) -> dict[str, list[str]]:
    adj: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        a, b = e["from"], e["to"]
        if a in ids and b in ids and a != b:
            adj[a].append(b)
            adj[b].append(a)
    return adj


def _order(ids: set[str]) -> list[str]:
    return sorted(ids, key=lambda i: (hashlib.sha1(i.encode("utf-8")).hexdigest(), i))


def _majority(labels: list[str]) -> str | None:
    if not labels:
        return None
    counted = Counter(labels)
    top = max(counted.values())
    return min(label for label, n in counted.items() if n == top)


def _hubs(nodes: dict[str, dict[str, Any]], adj: dict[str, list[str]]) -> set[str]:
    """People, models, placeholders and the busiest nodes (more links than HUB_MIN and in the top 5%)."""
    degree = sorted(len(adj.get(i, [])) for i in nodes)
    cut = max(HUB_MIN, degree[int(len(degree) * 0.95)]) if len(degree) >= 20 else 10 ** 9
    return {i for i, n in nodes.items()
            if n["kind"] in HUB_KINDS or n.get("family") == "gap" or len(adj.get(i, [])) > cut}


def _propagate(core: list[str], adj: dict[str, list[str]]) -> dict[str, str]:
    """Label propagation over the core, in its fixed order, until nothing changes or ROUNDS."""
    label = {i: i for i in core}
    for _ in range(ROUNDS):
        changed = False
        for i in core:
            best = _majority([label[j] for j in adj.get(i, []) if j in label])
            if best is not None and best != label[i]:
                label[i], changed = best, True
        if not changed:
            break
    return label


def _named(nodes: dict[str, dict[str, Any]], adj: dict[str, list[str]], label: dict[str, str]) -> dict[str, str]:
    """A community's key as read: linked to nothing is "Unlinked: <family>", one or two together are loose."""
    sizes = Counter(label.values())
    out = {}
    for i, c in label.items():
        family = FAMILY_LABEL.get(nodes[i].get("family") or "other", "other records").lower()
        out[i] = f"Unlinked: {family}" if not adj.get(i) else (LOOSE if sizes[c] <= 2 and c != "~hubs" else c)
    return out


def communities(nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, str]:
    """Label propagation, deterministic, hubs left out and joined afterwards: node id -> community key."""
    adj = _adjacency(set(nodes), [e for e in edges if e["rel"] not in PLACEMENT])    # placement is the area mode's
    hubs = _hubs(nodes, adj)
    label = _propagate([i for i in _order(set(nodes)) if i not in hubs], adj)
    for i in _order(hubs):                                      # a hub joins the community most of its links are in
        label[i] = _majority([label[j] for j in adj.get(i, []) if j in label and j not in hubs]) or "~hubs"
    return _named(nodes, adj, label)


def _areas_of(nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, str]:
    """Each node's area: an area itself, a record placed in one, else its neighbours' (two passes), else none."""
    area_name = {i: n["short"] for i, n in nodes.items() if n["kind"] == "area"}
    out = dict(area_name)
    for e in edges:
        if e["rel"] in ("lives_in", "evidence_in") and e["to"] in area_name and e["from"] in nodes:
            out.setdefault(e["from"], area_name[e["to"]])
    adj = _adjacency(set(nodes), [e for e in edges if e["rel"] not in ("lives_in", "evidence_in")])
    for _ in range(2):
        for i in _order(set(nodes) - set(out)):
            if nodes[i]["kind"] in HUB_KINDS:
                continue
            best = _majority([out[j] for j in adj.get(i, []) if j in out])
            if best:
                out[i] = best
    return out


def _bucket(span: timedelta) -> tuple[timedelta, str]:
    if span <= timedelta(days=2):
        return timedelta(hours=6), "%Y-%m-%d %H:00"
    if span <= timedelta(days=45):
        return timedelta(days=1), "%Y-%m-%d"
    if span <= timedelta(days=366):
        return timedelta(days=7), "week of %Y-%m-%d"
    return timedelta(days=31), "%Y-%m"


def _parse(at: Any) -> datetime | None:
    try:
        return datetime.strptime(str(at)[:19], "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


def _times(nodes: dict[str, dict[str, Any]]) -> dict[str, str]:
    parsed = {i: _parse(n.get("at")) for i, n in nodes.items() if n.get("at")}
    when = {i: t for i, t in parsed.items() if t is not None}
    if not when:
        return {i: NO_TIME for i in nodes}
    lo, hi = min(when.values()), max(when.values())
    size, fmt = _bucket(hi - lo)
    out = {}
    for i in nodes:
        t = when.get(i)
        if t is None:
            out[i] = NO_TIME
            continue
        if size == timedelta(hours=6):
            start = t.replace(hour=t.hour - t.hour % 6, minute=0, second=0)
        elif size == timedelta(days=7):
            start = (t - timedelta(days=t.weekday())).replace(hour=0, minute=0, second=0)
        else:
            start = t.replace(hour=0, minute=0, second=0)
        out[i] = start.strftime(fmt)
    return out


def _own_persona(n: dict[str, Any]) -> str | None:
    """A node's own persona: a decision's, or an assessment check's perspective read as a persona."""
    d = n.get("detail") or {}
    if n["kind"] == "decision":
        return str(d["persona"]) if d.get("persona") else None
    return PERSPECTIVE_PERSONA.get(d.get("perspective", "")) if n["kind"] == "assessment_check" else None


def _within_two(start: str, adj: dict[str, list[str]], own: dict[str, str]) -> list[str]:
    seen, frontier, near = {start}, [start], []
    for _ in range(2):
        frontier = [j for k in frontier for j in adj.get(k, []) if j not in seen]
        seen.update(frontier)
        near += [own[j] for j in frontier if j in own]
    return near


def _personas(nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, str]:
    own = {i: p for i, p in ((i, _own_persona(n)) for i, n in nodes.items()) if p}
    adj = _adjacency(set(nodes), edges)
    return {i: own.get(i) or _majority(_within_two(i, adj, own)) or NOBODY for i in nodes}


def _groups(nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, str]:
    names = {i: n["short"] for i, n in nodes.items() if n["kind"] == "group"}
    out = dict(names)
    for e in edges:
        if e["rel"] == "grouped_in" and e["to"] in names and e["from"] in nodes:
            out.setdefault(e["from"], names[e["to"]])
    return {i: out.get(i, NO_GROUP) for i in nodes}


def assign(nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]], mode: str) -> dict[str, str]:
    """Each node's cluster key in the mode (the key is also its label, but for communities)."""
    if mode == "kind":
        return {i: n.get("family") or "other" for i, n in nodes.items()}
    if mode == "project":
        return {i: str(n.get("project") or n.get("pid")) for i, n in nodes.items()}
    if mode == "time":
        return _times(nodes)
    if mode == "group":
        return _groups(nodes, edges)
    if mode == "persona":
        return _personas(nodes, edges)
    if mode == "area":
        placed = _areas_of(nodes, edges)
        return {i: placed.get(i, UNPLACED) for i in nodes}
    return communities(nodes, edges)


def _label(mode: str, key: str, members: list[dict[str, Any]], degree: Counter) -> str:
    if mode == "kind":
        return FAMILY_LABEL.get(key, key)
    if mode == "persona" and key != NOBODY:
        return key.replace("_", " ").capitalize()
    if mode == "community" and key not in (LOOSE, "~hubs") and not key.startswith("Unlinked"):
        named = [m for m in members if m["kind"] not in HUB_KINDS and m.get("family") != "gap"] or members
        top = max(named, key=lambda m: (degree[m["id"]], m["kind"] == "requirement", m["id"]))
        return f"Around {top['short']}"
    return "People and models" if key == "~hubs" else key


def _issue_severity(issue: str) -> str:
    return "critical" if issue in SEVERE else "warning"


def _tally(n: dict[str, Any], t: Counter) -> None:
    """One member's part in its cluster's numbers."""
    kind, d, issues = n["kind"], n.get("detail") or {}, n.get("issues") or []
    t["items"] += kind not in ("area", "document", "person", "model")
    if kind == "requirement" and n.get("state") == "open":
        t["testable"] += 1
        t["tested"] += "untested" not in issues
    elif kind == "native_rule":
        t["testable"] += 1
        t["tested"] += bool(d.get("tests"))
    t["activity_30d"] += int(d.get("commits_30d") or 0) if kind == "area" else 0
    t["failed_checks"] += kind == "assessment_check" and "check_failed" in issues
    t["open_findings"] += kind == "native_finding"
    for i in issues:
        t["critical" if _issue_severity(i) == "critical" else "warning"] += 1


def _numbers(members: list[dict[str, Any]]) -> dict[str, Any]:
    """A cluster's coverage: testable and tested, issues, missing, activity, failed checks, open findings."""
    t: Counter = Counter()
    for n in members:
        if n.get("family") == "gap":       # a missing test is counted once: as its requirement's untested
            t["ghosts"] += (n.get("detail") or {}).get("rule") != "untested"
        else:
            _tally(n, t)
    keys = ("testable", "tested", "warning", "critical", "ghosts", "failed_checks", "open_findings", "activity_30d",
            "items")
    out = {k: int(t[k]) for k in keys}
    out["untested"] = out["testable"] - out["tested"]
    out["gap_score"] = (out["untested"] + 2 * out["critical"] + out["ghosts"]
                        + (5 if out["activity_30d"] > 0 and out["items"] == 0 else 0))
    return out


def summarise(nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]], key_of: dict[str, str],
              mode: str) -> list[dict[str, Any]]:
    """Every cluster with its numbers, the largest first; each gets a colour slot (1-7, then 0 for "other")."""
    by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for i, k in key_of.items():
        if i in nodes:
            by_key[k].append(nodes[i])
    degree: Counter[str] = Counter()
    for e in edges:
        degree[e["from"]] += 1
        degree[e["to"]] += 1
    order = sorted(by_key, key=lambda k: (-len(by_key[k]), k in (LOOSE, UNPLACED, NO_TIME, NOBODY, NO_GROUP), k))
    out = []
    for n, key in enumerate(order):
        members = sorted(by_key[key], key=lambda m: m["id"])
        kinds = Counter(m["kind"] for m in members)
        fixes = list(dict.fromkeys(str((m.get("detail") or {}).get("fix")) for m in members
                                   if m.get("family") == "gap" and (m.get("detail") or {}).get("fix")))
        cid = f"{mode}:{hashlib.sha1(key.encode('utf-8')).hexdigest()[:8]}"
        out.append({"id": cid, "key": key, "mode": mode, "label": _label(mode, key, members, degree),
                    "size": len(members), "slot": n + 1 if n < SLOTS else 0,
                    "kinds": [{"kind": k, "count": c} for k, c in kinds.most_common()],
                    "members": [m["id"] for m in members], "fixes": fixes, **_numbers(members)})
    return out


def apply(nodes: dict[str, dict[str, Any]], keep: set[str], edges: list[dict[str, Any]],
          mode: str) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """The kept nodes' clusters: node id -> cluster id, and the clusters summarised. The clusters are found on the
    whole graph and then narrowed to what the filters keep, so a search for "ford" still finds its rules in their
    area, and a record keeps its cluster whatever else is filtered out."""
    kept = {i: nodes[i] for i in keep}
    key_of = {i: k for i, k in assign(nodes, edges, mode).items() if i in keep}
    clusters = summarise(kept, edges, key_of, mode)
    by_key = {c["key"]: c["id"] for c in clusters}
    return {i: by_key[k] for i, k in key_of.items()}, clusters


def explain(cluster: dict[str, Any]) -> str:
    """Why the members are together, in words, from the rule of the mode."""
    mode, key, n = cluster["mode"], cluster["key"], cluster["size"]
    held = ", ".join(f"{k['count']} {k['kind'].replace('_', ' ')}" for k in cluster["kinds"][:4])
    why = {
        "kind": f"they are all of one family ({cluster['label'].lower()})",
        "area": (f"they live in the {key} area of the code, placed by their path or by what they link to"
                 if key != UNPLACED else "nothing places them in an area: no path of theirs names one"),
        "community": ("they link to nothing yet, so only their family groups them" if key.startswith("Unlinked")
                      else "they link to too little to form a community of their own" if key in (LOOSE, "~hubs")
                      else "they link to each other more than to anything else (label propagation over their links)"),
        "time": f"they were made in {key}" if key != NO_TIME else "they have no time of their own",
        "project": f"they are the records of {key}",
        "group": f"a person named them the group '{key}'" if key != NO_GROUP else "no person grouped them yet",
        "persona": (f"the decisions within two links of them were made as {key.replace('_', ' ')}"
                    if key != NOBODY else "no decision within two links of them names a persona"),
    }.get(mode, "they share the mode's rule")
    cover = (f" {cluster['tested']} of {cluster['testable']} that can be tested are tested."
             if cluster["testable"] else "")
    return f"{n} records ({held}) are together because {why}.{cover}"


__all__ = ["MODES", "MODE_WORDS", "apply", "assign", "communities", "explain", "resolve", "summarise"]
