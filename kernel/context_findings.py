"""The compression audit's findings grouped, and a group filed as one change on Rihmasto (FR-CTX1-AC-10, M-216).

kernel/context_audit.py finds one finding per pack per project: the same over-budget builder pack shows once for each
project that has one. The code that builds a pack is Rihmasto's own (its ``where``: kernel/gate.py, kernel/spec.py),
so the fix belongs to Rihmasto, not to the adopted project. Here:

- ``groups(audit_doc)``: the findings grouped by (kind, pack), across projects, the most found first. Each group has
  a stable id (``CF-`` + 10 hex of its kind and pack), the code that builds the pack, how many were found, in which
  projects, three sample details, the audit's proposal, and the change it was filed as, if it was;
- ``file_group(factory, gid, person=, persona=)``: the group, measured again now, filed as ONE change on Rihmasto's
  own project (kernel/change.py ``submit``), signed by a person; a second file of the same group returns the change
  it already is. Recorded as ``context_finding_filed`` in Rihma's own ledger, and the group's card kept in
  Rihma's ``context_findings.json``.

Reading writes nothing. Any persona may file a change, as on the Inbox; an agent proposes, a person signs.
"""

from __future__ import annotations

import hashlib
from typing import Any

from kernel import context_audit
from kernel.people import is_person

FILE = "context_findings.json"     # in Rihma's own project: group id -> the change card it was filed as
SAMPLES = 3


def gid(kind: str, where: str) -> str:
    return "CF-" + hashlib.sha1(f"{kind}|{where}".encode()).hexdigest()[:10]


def _codes(doc: dict[str, Any]) -> dict[str, str]:
    """Each pack's code location (the code that builds it), from the audit's projects."""
    out: dict[str, str] = {}
    for p in doc.get("projects") or []:
        for pk in p.get("packs") or []:
            if pk.get("id") and pk.get("where"):
                out.setdefault(str(pk["id"]), str(pk["where"]))
    return out


def filed(factory: Any) -> dict[str, str]:
    from kernel.learn import factory_project

    rihma = factory_project(factory, create=False)
    got = rihma.read(FILE, None) if rihma is not None else None
    return {str(k): str(v) for k, v in (got or {}).items()} if isinstance(got, dict) else {}


def groups(doc: dict[str, Any], kept: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """The audit's findings grouped by kind and pack, across projects, the most found first."""
    codes = _codes(doc)
    by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for f in doc.get("findings") or []:
        by.setdefault((str(f["kind"]), str(f["where"])), []).append(f)
    out = []
    for (kind, where), found in by.items():
        g = gid(kind, where)
        projects = list(dict.fromkeys(str(f.get("project")) for f in found if f.get("project")))
        out.append({"id": g, "kind": kind, "where": where, "code": codes.get(where) or where, "count": len(found),
                    "projects": projects, "samples": [str(f.get("detail") or "") for f in found[:SAMPLES]],
                    "proposal": context_audit.PROPOSALS.get(kind, found[0].get("proposal")),
                    "card": (kept or {}).get(g)})
    return sorted(out, key=lambda r: (-r["count"], r["kind"], r["where"]))


def text(g: dict[str, Any]) -> str:
    where = ", ".join(g["projects"][:8]) + (" and more" if len(g["projects"]) > 8 else "")
    return (f"Context pack {g['where']} ({g['code']}): {g['count']} x {g['kind'].replace('_', ' ')} across "
            f"{where or 'Rihmasto'}.\n\nProposed: {g['proposal']}.\n\nFor example: "
            + "; ".join(g["samples"]) + f".\n\nFrom the compression audit, group {g['id']}.")[:4000]


def file_group(factory: Any, group_id: str, *, person: str, persona: str) -> dict[str, Any]:
    """File one group as a change on Rihmasto's own project, signed; KeyError when the group is gone."""
    from kernel.change import submit
    from kernel.learn import factory_project
    from kernel.people import PERSONAS
    from kernel.store import updating_json

    if not is_person(person):
        raise PermissionError(f"{person!r} is not a person: a person files a change, an agent proposes it")
    if persona not in PERSONAS:
        raise ValueError(f"persona must be one of {', '.join(PERSONAS)}")
    kept = filed(factory)
    if group_id in kept:
        return {"group": group_id, "card": {"id": kept[group_id]}, "already": True}
    found = next((g for g in groups(context_audit.audit(factory, commands=False)) if g["id"] == group_id), None)
    if found is None:
        raise KeyError(f"no compression finding {group_id} now: the audit no longer finds it")
    rihma = factory_project(factory)
    card = submit(rihma, persona=persona, person=person, text=text(found))
    with updating_json(rihma.path(FILE), {}) as doc:
        doc[group_id] = card["id"]
    rihma.log("context_finding_filed", {"group": group_id, "kind": found["kind"], "where": found["where"],
                                        "code": found["code"], "count": found["count"],
                                        "projects": found["projects"], "card": card["id"], "person": person,
                                        "persona": persona})
    return {"group": group_id, "card": card, "already": False, "found": found | {"card": card["id"]}}


__all__ = ["FILE", "file_group", "filed", "gid", "groups", "text"]
