"""Which clusters a node of the Knowledge graph is in, in each grouping (FR-GRV3, M-226).

A node's detail (kernel/graph_node.py) says what it links to; this says where the map puts it: for each mode a
person can group by (kind, area, links, who decided, time, named group) the cluster's key, its label as the map
writes it, its id (the same ``<mode>:<sha1[:8]>`` the view gives, kernel/graph_cluster.py ``summarise``) and how
many records it holds. The clusters are found on the project's whole graph, as the map finds them before it narrows
to a slice.

Area is left out when the project's code was never read by area, and named group when no person put the node in one:
an empty list is "not measured", never a cluster of 0. Reading only.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from typing import Any

from kernel import graph_cluster

MODES = ("kind", "area", "community", "persona", "time", "group")
MODE_LABEL = {"kind": "Kind", "area": "Area", "community": "Links", "persona": "Who decided", "time": "Time",
              "group": "Named group"}


def _skip(mode: str, found: dict[str, Any], key: str) -> bool:
    if mode == "area":
        return not found.get("areas")
    return mode == "group" and key == graph_cluster.NO_GROUP


def memberships(found: dict[str, Any] | None, nid: str) -> list[dict[str, Any]]:
    """The node's cluster in each mode: {mode, mode_label, id, key, label, size}; [] when the graph is not read."""
    if not found or nid not in found.get("nodes", {}):
        return []
    nodes, edges = found["nodes"], found["edges"]
    degree: Counter[str] = Counter()
    for e in edges:
        degree[e["from"]] += 1
        degree[e["to"]] += 1
    out = []
    for mode in MODES:
        key_of = graph_cluster.assign(nodes, edges, mode)
        key = key_of.get(nid)
        if key is None or _skip(mode, found, key):
            continue
        members = [nodes[i] for i, k in key_of.items() if k == key and i in nodes]
        out.append({"mode": mode, "mode_label": MODE_LABEL[mode], "key": key,
                    "id": f"{mode}:{hashlib.sha1(key.encode('utf-8')).hexdigest()[:8]}",
                    "label": graph_cluster._label(mode, key, members, degree), "size": len(members)})
    return out


__all__ = ["MODES", "memberships"]
