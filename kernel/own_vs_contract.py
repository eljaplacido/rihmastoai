"""A project's own requirements compared with its contract, and brought in at once (FR-SRC1-AC-10..12, M-249).

A project's own requirements are read from the source a person mapped (kernel/native_sources.py, native_read.json)
and reach the alignment as proposals (kernel/native_apply.py). Nothing compared them with the contract. Here:

- ``compare(project)`` (read-only): each own requirement (ref, title, path:line, the tests it names) is *in the
  contract* (a person accepted the alignment item made from it: its contract id), or *not in* it, with why: proposed
  in the current scan and waiting, rejected by a person (their reason), or not proposed yet (the repository was not
  read since the requirements were). Those in the contract whose named tests ran and passed are *proven*. Contract
  requirements with no own source are *Rihmasto's own* (derived or written here). The funnel: stated, in the
  contract, naming a test, the test ran, passed. No mapped requirements source is *not measured*, said with why,
  never 0.
- ``import_own(project, refs=None, *, person, persona)``: reads the repository again when the scan is missing or older
  than the requirements' read, then accepts every own requirement not in the contract with its criteria
  (kernel/alignment_records.py ``decide``: signed once and ledgered there). A requirement a person rejected stays
  rejected and is listed as left, with their reason.
"""

from __future__ import annotations

from typing import Any

from kernel import alignment_records as ar
from kernel import native_sources as ns

REASON = "imported from the project's own requirements"
STAGES = (("stated", "stated in its own source"), ("in_contract", "in the contract"),
          ("has_test", "naming a test"), ("ran", "the test ran"), ("passed", "passed"))


def _mapped(project: Any) -> bool:
    return ns.applies(project) and any(s.get("kind") == "requirements" for s in ns.active(project))


def _items(project: Any) -> tuple[dict[tuple[str, str], dict[str, Any]], str | None]:
    """The current scan's requirement items from the project's own source, by (path, ref), and when it was made."""
    scan = project.read(ar.SCAN, None) or {}
    items = (scan.get("proposal") or {}).get("items") or []
    out = {(str(i["source"].get("path")), str(i["source"].get("ref") or i["proposal"].get("id"))): i
           for i in items if i.get("group") == "requirements" and i.get("native")}
    return out, scan.get("at")


def _base(q: dict[str, Any], item: dict[str, Any] | None, tr: dict[str, Any]) -> dict[str, Any]:
    """An own requirement's row before its state: where it is, the tests it names and their result."""
    named = list(q.get("tests") or [])
    return {"ref": q.get("ref"), "title": q["title"], "path": q["path"], "line": q.get("line"),
            "tests": [t["name"] for t in tr.get("tests") or []] or named,
            "result": tr.get("result") or ("not run" if named else "no test named"),
            "item": item["id"] if item else None, "children": list((item or {}).get("children") or [])}


def _decided(q: dict[str, Any], d: dict[str, Any]) -> dict[str, Any]:
    """The state a person's decision gives it: in the contract (with the id it became) or rejected (with why)."""
    if d.get("verdict") == "accept":
        fr = ((d.get("item") or {}).get("proposal") or {}).get("id") or q.get("ref")
        return {"state": "in_contract", "fr": fr, "why": f"accepted by {d.get('person')}"}
    reason = f": {d['reason']}" if d.get("reason") else ""
    return {"state": "rejected", "why": f"rejected by {d.get('person')}{reason}"}


def _row(q: dict[str, Any], item: dict[str, Any] | None, decided: dict[str, Any], stale: bool,
         trace: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any]:
    row = _base(q, item, trace.get((str(q["path"]), str(q.get("ref")))) or {})
    d = decided.get(item["id"]) if item else None
    if d and d.get("verdict") in ("accept", "reject"):
        return row | _decided(q, d)
    if item and not stale:
        return row | {"state": "proposed", "why": "proposed in the current scan, waiting for a person"}
    why = ("the repository was not read since its requirements were" if item or stale
           else "not proposed yet: read the repository for alignment")
    return row | {"state": "not_proposed", "why": why}


def _funnel(rows: list[dict[str, Any]]) -> dict[str, int]:
    inside = [r for r in rows if r["state"] == "in_contract"]
    tested = [r for r in inside if r["tests"]]
    ran = [r for r in tested if r["result"] in ("passed", "failed")]
    return {"stated": len(rows), "in_contract": len(inside), "has_test": len(tested), "ran": len(ran),
            "passed": sum(1 for r in ran if r["result"] == "passed")}


def _not_measured() -> dict[str, Any]:
    return {"measured": False, "why": "no requirements source of its own is mapped: map one under Alignment, its own "
                                      "sources", "funnel": None, "own": [], "not_in": [], "contract_only": [],
            "stages": [list(s) for s in STAGES]}


def _contract_only(project: Any, ours: set[Any]) -> list[dict[str, Any]]:
    """The contract's requirements with no own source: Rihmasto-derived."""
    contract = project.read("contract.json", None) or {}
    rows = [r for r in contract.get("requirements") or [] if isinstance(r, dict)]
    return [{"id": r.get("id"), "title": r.get("title") or r.get("statement")} for r in rows if r.get("id") not in ours]


def _rows(project: Any, last: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None, bool]:
    """Each own requirement's row, when the scan was made, and whether it is older than the read."""
    from kernel import native_apply

    items, scanned = _items(project)
    stale = not scanned or bool(last.get("at") and str(scanned) < str(last["at"]))
    decided = ar.decisions(project)
    trace = {(str(r["path"]), str(r["ref"])): r for r in native_apply.trace(project)["rows"]}
    rows = [_row(q, items.get((str(q["path"]), str(q.get("ref")))), decided, stale, trace)
            for q in last.get("requirements") or []]
    return rows, scanned, stale


def compare(project: Any) -> dict[str, Any]:
    """The comparison, the funnel and its line; not measured without a mapped requirements source."""
    if not _mapped(project):
        return _not_measured()
    last = ns.latest_read(project)
    rows, scanned, stale = _rows(project, last)
    only = _contract_only(project, {r["fr"] for r in rows if r.get("fr")})
    funnel = _funnel(rows)
    line = (f"{funnel['stated']} requirement(s) in its own source: {funnel['in_contract']} in the contract, "
            f"{funnel['has_test']} naming a test, {funnel['ran']} ran, {funnel['passed']} passed; "
            f"{len(only)} in the contract from Rihmasto alone.")
    return {"measured": True, "why": None, "read_at": last.get("at"), "scanned_at": scanned, "stale": stale,
            "own": rows, "not_in": [r for r in rows if r["state"] != "in_contract"],
            "proven": [r for r in rows if r["state"] == "in_contract" and r["result"] == "passed"],
            "contract_only": only[:200], "funnel": funnel, "line": line, "stages": [list(s) for s in STAGES],
            "importable": sum(1 for r in rows if r["state"] in ("proposed", "not_proposed"))}


def import_own(project: Any, refs: list[str] | None = None, *, person: str, persona: str) -> dict[str, Any]:
    """Accept every own requirement not in the contract yet (or those of ``refs``), with its criteria, signed once."""
    from kernel.attach import check_signer

    check_signer(person, persona)
    if not _mapped(project):
        raise ValueError("no requirements source of its own is mapped: map one first")
    if compare(project)["stale"]:
        ar.scan(project, person=person, persona=persona)
    now = compare(project)
    wanted = [r for r in now["own"] if refs is None or r["ref"] in refs]
    take = [r for r in wanted if r["state"] == "proposed"]
    left = [{"ref": r["ref"], "why": r["why"]} for r in wanted if r["state"] in ("rejected", "not_proposed")]
    if not take:
        return {"project": project.pid, "imported": [], "left": left, "funnel": now["funnel"],
                "said": "Nothing to import: every own requirement is in the contract or was rejected by a person."}
    ids = [i for r in take for i in [r["item"], *r["children"]]]
    out = ar.decide(project, ids, "accept", person=person, persona=persona, reason=REASON)
    after = compare(project)
    return {"project": project.pid, "imported": [r["ref"] for r in take], "left": left, "contract": out["contract"],
            "funnel": after["funnel"], "said": f"{len(take)} of its own requirement(s) are in the contract now"
            + (f"; {len(left)} left as a person decided" if left else "") + "."}


__all__ = ["REASON", "STAGES", "compare", "import_own"]
