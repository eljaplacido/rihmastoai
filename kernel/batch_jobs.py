"""Batches across projects on the Jobs page, item by item (FR-DEC1, FR-PRG1).

The owner's rule (guide, don't describe): a long job shows live progress. A console run, an adoption or a build is a
process with a log, and the Jobs page always listed those. A batch that runs inside the cockpit (Rihma's fixes
applied to twenty projects, Rihma's proposed decisions settled across projects, a project's scan, an assessment)
reports through a progress reporter (kernel/progress.py) and was nowhere on that page. Here, by rule:

- ``live(factory)``: every batch the cockpit runs now or ran last (one per kind and place, until the next starts),
  each with its items in plan order: what the item is, its state, what it did (its own words and counts), why it
  failed or was left, and the link to its record; with the batch's id, whether it may be stopped, and the person
  who asked to stop it;
- ``past(factory)``: the batches recorded on the factory's own ledger (``fixes_applied``, ``fixes_dismissed``,
  ``decisions_applied``), newest first, each with who signed it, what it applied (or dismissed: ``did`` says
  which) and what it left, and the ledger record (``L-<seq>``) that opens in the drill drawer;
- ``cancel(factory, bid, by)``: ask a running batch to stop between two items; what is done stays done and recorded.

Reading writes nothing; a cancel writes one ``batch_cancel_asked`` record on the factory's ledger.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from kernel import progress as kprogress

KINDS = {"fixes": "Rihma's fixes", "decide": "Rihma's proposed decisions", "scan": "A project scan",
         "assessment": "An assessment", "checks": "Health checks run again"}   # kernel/checks_batch.py (FR-HLT2)
# The ledger's batch records: (the batch kind on Jobs, the payload key of what it did, the word for it).
PAST = {"fixes_applied": ("fixes", "applied", "applied"), "fixes_dismissed": ("fixes", "dismissed", "dismissed"),
        "decisions_applied": ("decide", "applied", "applied"), "checks_batch_ran": ("checks", "items", "ran")}
MAX_PAST = 12


def batch_id(key: str) -> str:
    """A batch's id on the page: never the folder its key names."""
    return "B-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:10]


def _pid(factory: Any, key: str) -> str | None:
    folder = Path(key.split("#", 1)[0])
    try:
        return folder.name if folder.parent.resolve() == Path(factory.projects_dir).resolve() else None
    except OSError:
        return None


def _href(kind: str, sid: str, pid: str | None, links: dict[str, str]) -> str | None:
    """Where an item's record is: the link its batch gave, else the project the item names."""
    if sid in links:
        return links[sid]
    if kind == "fixes" and "@" in sid:
        return f"#/p/{sid.rsplit('@', 1)[1]}/overview"
    if kind == "assessment" and pid:
        return f"#/p/{pid}/assessment"
    return f"#/p/{pid}/overview" if pid and not pid.startswith("_") else None


def _items(rep: Any, seen: dict[str, Any], pid: str | None) -> list[dict[str, Any]]:
    links = getattr(rep, "links", {}) or {}
    labels = {g["id"]: g["label"] for g in seen.get("plan") or []}
    out = []
    for g in seen.get("plan") or []:
        for sid in g["steps"]:
            s = seen["steps"][sid]
            out.append({"id": sid, "group": labels.get(g["id"], ""), "label": s["label"], "state": s["state"],
                        "said": s.get("said") or "", "why": s.get("why") or "", "counts": s.get("counts") or {},
                        "took_s": round(s["t1"] - s["t0"], 1) if s.get("t0") is not None and s.get("t1") is not None
                        else None, "href": _href(rep.kind, sid, pid, links)})
    return out


def _one(factory: Any, key: str, rep: Any) -> dict[str, Any]:
    seen = rep.since(0)
    pid = _pid(factory, key)
    items = _items(rep, seen, pid)
    done = {s: sum(1 for i in items if i["state"] == s) for s in kprogress.STATES}
    return {"id": batch_id(key), "kind": rep.kind, "kind_said": KINDS.get(rep.kind, rep.kind.replace("_", " ")),
            "title": seen["title"], "project": pid, "state": seen["state"], "why": seen["why"], "now": seen["now"],
            "started_at": seen["started_at"], "elapsed_s": seen["elapsed_s"], "result": seen["result"],
            "steps_done": seen["steps_done"], "steps_total": seen["steps_total"], "counts": done,
            "cancel_asked": seen["cancel_asked"], "may_stop": seen["state"] == "running", "items": items,
            "projects": sorted({i["group"] for i in items if i["group"]})}


def _mine(factory: Any) -> list[tuple[str, Any]]:
    """The registered batches of this home: a process can hold several homes' batches (a test run, or a cockpit
    restarted on another home), and a home lists and stops only its own."""
    try:
        home = Path(factory.home).resolve()
    except OSError:
        return []
    out = []
    for key, rep in kprogress.every():
        try:
            folder = Path(key.split("#", 1)[0]).resolve()
        except OSError:
            continue
        if folder == home or home in folder.parents:
            out.append((key, rep))
    return out


def live(factory: Any) -> list[dict[str, Any]]:
    """Every batch of this home the cockpit runs now or ran last, running first, then newest first."""
    rows = sorted((_one(factory, key, rep) for key, rep in _mine(factory)),
                  key=lambda r: str(r["started_at"] or ""), reverse=True)
    return sorted(rows, key=lambda r: r["state"] != "running")


def past(factory: Any, limit: int = MAX_PAST) -> list[dict[str, Any]]:
    """The batches the factory's ledger records, newest first."""
    from kernel.learn import factory_project

    out = []
    for rec in reversed(factory_project(factory).ledger().records()):
        ev = rec.get("event") if isinstance(rec, dict) else None
        if not isinstance(ev, dict) or ev.get("kind") not in PAST:
            continue
        pl = ev.get("payload") or {}
        kind, key, did = PAST[ev["kind"]]
        out.append({"kind": kind, "batch": pl.get("batch"), "did": did,
                    "at": ev.get("at"), "person": pl.get("person"), "persona": pl.get("persona"),
                    "applied": list(pl.get(key) or []), "decisions": pl.get("decisions"),
                    "left": list(pl.get("left") or []) + list(pl.get("refused") or []) + list(pl.get("held") or []),
                    "ended": pl.get("ended") or "done", "record": f"L-{rec.get('seq')}"})
        if len(out) >= limit:
            break
    return out


def cancel(factory: Any, bid: str, *, person: str, persona: str) -> dict[str, Any]:
    """Ask the running batch ``bid`` to stop at its next item. KeyError when no batch has that id; ValueError when
    it already ended."""
    from kernel.learn import factory_project

    found = next(((k, r) for k, r in _mine(factory) if batch_id(k) == bid), None)
    if found is None:
        raise KeyError(f"no batch {bid}: it may have ended before the cockpit last started")
    key, rep = found
    if not rep.cancel({"person": person, "persona": persona}):
        raise ValueError(f"{bid} already ended ({rep.state}): nothing to stop")
    factory_project(factory).log("batch_cancel_asked", {"batch": bid, "kind": rep.kind, "title": rep.title,
                                                        "person": person, "persona": persona})
    return _one(factory, key, rep) | {"said": f"Asked to stop {rep.title.lower()} after the item that runs now: what "
                                              "is done stays done and recorded."}


__all__ = ["KINDS", "batch_id", "cancel", "live", "past"]
