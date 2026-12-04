"""Ask Rihma to make an epic of a cluster on the Knowledge graph (FR-GRV2-AC-9, M-227).

"Make an epic of the apps/game/data cluster": the cluster is found as kernel/graph_chat.py finds it (its label or
key, in the mode the map resolves to), and its members split into the spec's requirements (``R-n@vN`` -> R-n) and
the project's own rules (``rule:<ref>``). A business owner or product owner is proposed ``create_epic`` with the
cluster's label as its title, its requirements and its own rules (``native_refs``, kernel/epics_native.py); anyone
else is told an epic is a business owner's or product owner's, and proposed to file the cluster as a change for them.
An unnamed cluster lists the clusters. Nothing is written until a person confirms, signed.
"""

from __future__ import annotations

import re
from typing import Any

EPIC = re.compile(r"\b(?:make|create|turn)\b.{0,20}\bepic\b.{0,40}\bcluster\b|\bepic (?:of|from) the\b.{0,60}"
                  r"\bcluster\b|\bcluster\b.{0,40}\b(?:into|as) an epic\b", re.I)
DECIDERS = ("business_owner", "product_owner")


def asks(question: str) -> bool:
    return bool(EPIC.search(str(question or "")))


def split(members: list[str]) -> tuple[list[str], list[str]]:
    """(the spec's requirement ids, the project's own rule refs) of a cluster's members."""
    rids = sorted({m.split("@")[0] for m in members if re.fullmatch(r"R-\d+@v\d+", m)},
                  key=lambda r: int(r.split("-")[1]))
    rules = [m.split("rule:", 1)[1] for m in members if re.search(r"(?:^|/)rule:", m)]
    return rids, list(dict.fromkeys(rules))


def _held(rids: list[str], rules: list[str]) -> str:
    parts = [", ".join(rids[:8])] if rids else []
    if rules:
        parts.append(f"{len(rules)} of the project's own rules ({', '.join(rules[:8])})")
    return " and ".join(parts)


def _propose(factory: Any, project: Any, persona: str, c: dict[str, Any], members: list[str],
             rids: list[str], rules: list[str], route: str, gc: Any) -> dict[str, Any]:
    from kernel import assistant_ops

    held = _held(rids, rules)
    if persona in DECIDERS:
        p = assistant_ops.proposal(factory, "create_epic", {"title": c["label"][:200], "requirements": rids,
                                                            "native_refs": rules}, persona=persona, project=project,
                                   summary=f"Make the epic '{c['label']}' of {held}")
        return gc._out(f"{c['label']} holds {held}. Rihma proposes the epic '{c['label']}' holding them; name its "
                       "owner and the criterion in the owner's words on the Board after.", route, "epic_new",
                       [p] if p else [], [c["id"]])
    p = assistant_ops.proposal(factory, "file_change", {"text": gc.requirement_text(c["label"], c["label"], members)},
                               persona=persona, project=project, summary=f"Propose '{c['label']}' to the deciders")
    return gc._out(f"{c['label']} holds {held}. An epic is the customer's wish: a business owner or a product owner "
                   "makes it. Rihma proposes to file the cluster as one change for them instead.", route,
                   "graph_formalize", [p] if p else [], [c["id"]])


def answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    if not asks(question):
        return None
    from kernel import graph_chat as gc

    if project is None:
        return gc._out("Open a project's Knowledge graph first: an epic is made in its own project.", "#/graph",
                       "graph_cluster")
    view = gc._view(factory, project, gc._mode_in(question))
    c = gc._cluster_named(view, question) if view["outcome"] == "answered" else None
    if c is None:
        names = ", ".join(x["label"] for x in view.get("clusters", [])[:6]) or "none yet"
        return gc._out(f"Name the cluster to make an epic of; in {gc._where(project)} they are: {names}.",
                       gc._route(project, f"cluster={view.get('mode', 'auto')}"), "graph_formalize")
    members = [m for m in c["members"] if not m.startswith("gap:")][:500]
    rids, rules = split(members)
    route = gc._route(project, f"cluster={view['mode']}")
    if not (rids or rules):
        return gc._out(f"{c['label']} holds no requirement and none of the project's own rules: name it as a group "
                       "instead (formalize the cluster).", route, "graph_formalize", sources=[c["id"]])
    return _propose(factory, project, persona, c, members, rids, rules, route, gc)


__all__ = ["answer", "asks", "split"]
