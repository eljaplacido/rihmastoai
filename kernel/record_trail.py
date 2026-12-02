"""Every number and row traced to its records (FR-DAT1, FB-0018): a record by its id, the file it lives in, and its
ledger trail, for the drill drawer of the Data and context views.

- ``record(project, ref)``: the record an id names (a question Q-, an assumption A-, a decision D-, a card C-, a
  task T-, a requirement by its id, an own source SRC-, an assessment AS-, a ledger record L-<seq>), with the file
  it is kept in (relative to the project's folder) and the record itself, custody-safe;
- ``trail(project, ref)``: every ledger record that names the id (kernel/run_events.py ``names``: an id exactly,
  under the keys a record names ids by), oldest first, each with who acted, what happened in words and its payload
  without holdout detail (kernel/custody.py ``ledger_record``);
- ``records(project, kind, state)``: the list behind a count ("73 decisions", "21 questions answered"), each row an
  id that opens its own record and trail;
- ``recent(project, kind, limit)``: the latest ledger records, for a ledger's row on the Data page;
- ``of_kinds(project, kinds, limit)``: the records of these kinds (the readings of a source), newest last.

Reading writes nothing. An id that names nothing here raises KeyError with what ids look like.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.custody import ledger_record

REF = re.compile(r"[A-Za-z][A-Za-z0-9_.]{0,40}-[A-Za-z0-9_.-]{1,60}\Z")
LEDGER_REF = re.compile(r"L-(\d{1,9})\Z")
KINDS = {"questions": "Questions", "assumptions": "Assumptions", "decisions": "Decisions", "cards": "Cards",
         "requirements": "Requirements", "tasks": "Tasks", "sources": "Own sources", "assessments": "Assessments"}
LOOKS = ("Ids look like Q-0001 (a question), A-0001 (an assumption), D-0001 (a decision), C-0001 (a card), T-001 (a "
         "task), a requirement's id, SRC-1 (an own source), AS-1 (an assessment) or L-12 (a ledger record)")
MAX_TRAIL = 60
MAX_LIST = 500


def _held(project: Any) -> list[str]:
    from kernel.custody import held_strings

    f = project.factory
    return held_strings(f.holdouts_dir, f.projects_dir)


def _safe(project: Any, value: Any, held: list[str] | None = None) -> Any:
    from kernel.custody import redact

    return redact(value, _held(project) if held is None else held)


def _title(rec: dict[str, Any]) -> str:
    said = next((rec[k].strip().splitlines()[0][:200]
                 for k in ("title", "text", "statement", "reason", "glob", "summary")
                 if isinstance(rec.get(k), str) and rec[k].strip()), "")
    if rec.get("verdict") and rec.get("card"):     # a decision: what was decided on which card, and why
        return f"{rec['verdict']} on {rec['card']}" + (f": {said}" if said else "")
    return said or str(rec.get("id") or "")


def _state(rec: dict[str, Any]) -> str:
    if "stale" in rec and rec.get("stale"):
        return "stale"
    return str(rec.get("status") or rec.get("state") or rec.get("verdict") or "")


def _row(rec: dict[str, Any], ref: str | None = None) -> dict[str, Any]:
    return {"ref": ref or str(rec.get("id") or ""), "title": _title(rec), "state": _state(rec),
            "at": rec.get("at") or rec.get("created") or rec.get("decided_at")}


def _spec_rows(project: Any) -> list[dict[str, Any]]:
    spec = project.read("spec.json", None) or {}
    return [r for r in spec.get("requirements") or [] if isinstance(r, dict)]


def _contract_tasks(project: Any) -> list[dict[str, Any]]:
    doc = project.read("contract.json", None) or {}
    return [t for t in doc.get("tasks") or [] if isinstance(t, dict)]


def _sources(project: Any) -> list[dict[str, Any]]:
    book = project.read("native_sources.json", None) or {}
    return [s for s in book.get("sources") or [] if isinstance(s, dict)]


def _assessments(project: Any) -> list[dict[str, Any]]:
    idx = project.read("assessments/index.json", None)
    return [a for a in idx if isinstance(a, dict)] if isinstance(idx, list) else []


def _cards(project: Any) -> list[dict[str, Any]]:
    from kernel.canon import Canon

    return [c | {"state": c.get("state", "")} for c in Canon(project).cards(state=None)]


def _canon_file(name: str) -> Any:
    """A reader of one of the canon's lists (questions, assumptions, decisions)."""
    def read(project: Any) -> list[dict[str, Any]]:
        from kernel.canon import Canon

        return list(getattr(Canon(project), name)())
    return read


def _source_title(s: dict[str, Any]) -> str:
    return f"{s.get('kind', '')}: {s.get('glob') or ''}".strip(": ")


def _assessment_title(a: dict[str, Any]) -> str:
    return f"{(a.get('counts') or {}).get('findings', 0)} findings at {str(a.get('revision') or '')[:12]}"


# Each kind: (its records' reader, the file they are kept in, a title for a row when its own fields say none).
READERS: dict[str, tuple[Any, str, Any]] = {
    "questions": (_canon_file("questions"), "canon/questions.json", None),
    "assumptions": (_canon_file("assumptions"), "canon/assumptions.json", None),
    "decisions": (_canon_file("decisions"), "canon/decisions.json", None),
    "cards": (_cards, "canon/inbox/C-*.json", None),
    "requirements": (_spec_rows, "spec.json", None),
    "tasks": (_contract_tasks, "contract.json", None),
    "sources": (_sources, "native_sources.json", _source_title),
    "assessments": (_assessments, "assessments/index.json", _assessment_title),
}
# Which kinds an id's prefix may name, and what one is called; any other id is a task's or a requirement's.
PREFIX = {"Q": ("questions", "question"), "A": ("assumptions", "assumption"), "D": ("decisions", "decision"),
          "C": ("cards", "card"), "SRC": ("sources", "own source"), "AS": ("assessments", "assessment")}


def records(project: Any, kind: str, state: str | None = None) -> dict[str, Any]:
    """The records behind a count, newest last; ``state`` keeps those in it (answered, open, stale ...)."""
    kind = kind if kind in KINDS or f"{kind}s" not in KINDS else f"{kind}s"   # "decision" is "decisions"
    if kind not in KINDS:
        raise KeyError(f"no record kind {kind!r}; the kinds are {', '.join(KINDS)}")
    read, file, titled = READERS[kind]
    rows = [_row(r) | ({"title": titled(r)} if titled else {}) for r in read(project)]
    if state:
        rows = [r for r in rows if r["state"] == state]
    return {"kind": kind, "label": KINDS[kind], "state": state, "file": file, "count": len(rows),
            "rows": rows[-MAX_LIST:], "cut": max(0, len(rows) - MAX_LIST)}


def _find(project: Any, ref: str) -> tuple[str, str, dict[str, Any]] | None:
    """(kind, file, record) of the id, or None."""
    prefix = ref.split("-", 1)[0].upper()
    kinds = [PREFIX[prefix]] if prefix in PREFIX else [("tasks", "task"), ("requirements", "requirement")]
    for kind, called in kinds:
        read, file, _ = READERS[kind]
        hit = next((r for r in read(project) if r.get("id") == ref), None)
        if hit is not None:
            return called, (f"canon/inbox/{ref}.json" if kind == "cards" else
                            f"assessments/{ref}.json" if kind == "assessments" else file), hit
    return None


def _ledger_one(project: Any, seq: int) -> dict[str, Any]:
    from kernel.run_events import normalise

    rec = next((r for r in project.ledger().records() if isinstance(r, dict) and r.get("seq") == seq), None)
    if rec is None:
        raise KeyError(f"no ledger record L-{seq} in {project.meta.get('title') or project.pid}")
    ev = normalise(rec, project.pid) or {}
    served = ledger_record(rec)
    return {"ref": f"L-{seq}", "kind": "ledger record", "title": ev.get("what") or served.get("kind"),
            "file": "ledger.jsonl", "line": seq + 1, "record": _safe(project, served | {"prev": rec.get("prev")}),
            "trail": [_step(project, rec, ev, _held(project))]}


def _step(project: Any, rec: dict[str, Any], ev: dict[str, Any], held: list[str]) -> dict[str, Any]:
    served = ledger_record(rec)
    return {"seq": served.get("seq"), "kind": served.get("kind"), "at": served.get("at"),
            "what": ev.get("what") or str(served.get("kind") or "").replace("_", " "), "who": ev.get("who"),
            "payload": _safe(project, served.get("payload") or {}, held),
            **({"redacted": served["redacted"]} if served.get("redacted") else {})}


def trail(project: Any, ref: str, limit: int = MAX_TRAIL) -> list[dict[str, Any]]:
    """Every ledger record that names ``ref``, oldest first (the last ``limit``)."""
    from kernel.run_events import names, normalise

    wanted, held = {str(ref).strip()}, _held(project)
    out = []
    for rec in project.ledger().records():
        ev = normalise(rec, project.pid)
        if ev is not None and names(ev, wanted):
            out.append(_step(project, rec, ev, held))
    return out[-limit:]


def record(project: Any, ref: str) -> dict[str, Any]:
    """The record an id names, its file and its trail; KeyError when the id names nothing in this project."""
    ref = str(ref or "").strip()
    seq = LEDGER_REF.match(ref)
    if seq:
        return _ledger_one(project, int(seq.group(1)))
    if not REF.match(ref):
        raise KeyError(f"{ref!r} is not an id. {LOOKS}")
    found = _find(project, ref)
    if found is None:
        raise KeyError(f"no record {ref} in {project.meta.get('title') or project.pid}. {LOOKS}")
    kind, file, rec = found
    return {"ref": ref, "kind": kind, "title": _title(rec), "state": _state(rec), "file": file,
            "record": _safe(project, rec), "trail": trail(project, ref)}


def recent(project: Any, *, kind: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """The latest ledger records (of one kind, when given), newest first."""
    from kernel.run_events import normalise

    out, held = [], _held(project)
    for rec in reversed(project.ledger().records()):
        ev = normalise(rec, project.pid)
        if ev is None or (kind and ev["kind"] != kind):
            continue
        out.append(_step(project, rec, ev, held))
        if len(out) >= limit:
            break
    return out


def of_kinds(project: Any, kinds: tuple[str, ...], limit: int = 12) -> list[dict[str, Any]]:
    """The ledger records of these kinds (a source's readings), oldest first, the last ``limit``."""
    from kernel.run_events import normalise

    out, held = [], _held(project)
    for rec in project.ledger().records():
        ev = normalise(rec, project.pid)
        if ev is not None and ev["kind"] in kinds:
            out.append(_step(project, rec, ev, held))
    return out[-limit:]


__all__ = ["KINDS", "LOOKS", "of_kinds", "recent", "record", "records", "trail"]
