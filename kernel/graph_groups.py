"""Named groups on the knowledge graph (FR-GRV2): a cluster a person confirmed as a part of the project.

The map clusters a project's records by rule (kernel/graph_cluster.py): by area, by community, by time. A person
who looks at a cluster and says "these belong together, they are the loan approvals" turns it into a **named
group**: ``name(project, name=, members=, description=, person=, persona=)`` keeps it in ``canon/groups.json``
and records ``group_named`` in the project's ledger, signed. Any persona may name a group; the members must be
nodes of the project's graph now (an alias such as R-1 is read as the node it names), at least one and at most
MAX_MEMBERS. Naming a group again with the same name changes its members (``group_changed``). The map then offers
the cluster mode "group", and every member carries a ``grouped_in`` link to its group.

A group is a person's reading of the records, not a requirement: it decides nothing. To make the group binding,
Formalize offers an epic (kernel/epics.py, a business owner or product owner) or a change (the Inbox).
"""

from __future__ import annotations

import re
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person
from kernel.store import updating_json

FILE = "canon/groups.json"
MAX_NAME, MAX_TEXT, MAX_MEMBERS = 80, 400, 500
_NAME = re.compile(r"[^\x00-\x1f]{1,80}\Z")


def groups(project: Any) -> list[dict[str, Any]]:
    """The project's named groups, oldest first."""
    got = project.read(FILE, None)
    return [g for g in got if isinstance(g, dict) and g.get("id") and g.get("name")] if isinstance(got, list) else []


def _members(project: Any, members: Any) -> list[str]:
    """The members as node ids of the project's graph now; an unknown one is refused, naming it."""
    from kernel.graph_view import project_node_ids

    if not isinstance(members, list) or not members:
        raise ValueError("members is a list of the graph's nodes (at least one)")
    if len(members) > MAX_MEMBERS:
        raise ValueError(f"a group holds at most {MAX_MEMBERS} members")
    known, aliases = project_node_ids(project)
    out: list[str] = []
    unknown: list[str] = []
    for m in members:
        key = str(m or "").strip()
        node = key if key in known else aliases.get(key)
        (out if node else unknown).append(node or key)
    if unknown:
        raise ValueError(f"not a node of this project's graph: {', '.join(unknown[:5])}")
    return list(dict.fromkeys(out))


def name(project: Any, *, name: str, members: Any, description: str = "", person: str,
         persona: str) -> dict[str, Any]:
    """Name a group of the graph's nodes, signed; the same name again changes its members and description."""
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a group is named by a named person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"persona must be one of {', '.join(PERSONAS)}")
    title = str(name or "").strip()
    if not _NAME.match(title):
        raise ValueError(f"a group's name is plain text of 1 to {MAX_NAME} characters")
    text = str(description or "").strip()
    if len(text) > MAX_TEXT:
        raise ValueError(f"a group's description is at most {MAX_TEXT} characters")
    ids = _members(project, members)
    at = project.factory.clock.stamp()
    with updating_json(project.path(FILE), []) as items:
        same = next((g for g in items if isinstance(g, dict) and str(g.get("name", "")).lower() == title.lower()), None)
        if same is None:
            group = {"id": f"G-{len(items) + 1}", "name": title, "description": text, "members": ids, "at": at,
                     "by": person, "persona": persona}
            items.append(group)
            kind = "group_named"
        else:
            same.update(members=ids, description=text or same.get("description", ""), at=at, by=person,
                        persona=persona)
            group, kind = dict(same), "group_changed"
    project.log(kind, {"id": group["id"], "name": title, "members": len(ids), "person": person, "persona": persona})
    return group


__all__ = ["FILE", "groups", "name"]
