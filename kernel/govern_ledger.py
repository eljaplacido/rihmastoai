"""The ledger as evidence (FR-GOV1, FR-L3): every record filterable and clickable to what it signed, and the anchors
that vouch for it with their check state.

- ``rows(project, ...)``: the project's ledger records, newest first, filtered by kind, by who acted or by words,
  each with what happened in words, who acted (kernel/devtrace.py ``actor``), the ids it names (kernel/run_events.py
  ``refs_of``: the card it decided, the decision, the commit, the run...) so a person opens what it signed, its hash
  in short, and whether an anchor covers it; and the facets to filter by (kinds, people and the kind of actor: a
  person, an agent, Rihma, an automation or the system, with counts); the activity of the matching records by day
  (the last ``DAYS`` days to the newest, a record with no time counted apart as not measured by day); and ``seq``
  pages to one record (a deep link ``?seq=N`` or ``/L-N``) and names it as the ``focus``;
- ``anchors(project)``: each anchor beside the ledger (its number, the record it vouches for, when, by whom,
  signed or not), and the check of the chain, the anchors and the witnesses against each other in words
  (kernel/ledger_anchor.py ``check``);
- ``anchor(project, person, persona)``: record who anchors, then anchor the head, which is that record: signed with
  the key and copied to the witnesses the cockpit's machine has set up (``RIHMASTO_ANCHOR_KEY``,
  ``RIHMASTO_ANCHOR_WITNESS``), plain beside the ledger otherwise, which the answer says.

Reading writes nothing. The only write is ``anchor``, signed by a named person.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person

ANCHORERS = ("compliance", "it", "developer", "operations", "business_owner")
LIMIT = 50
MAX_LIMIT = 500
DAYS = 30                 # the activity strip: this many days to the newest matching record


def _who(ev: dict[str, Any]) -> str:
    w = ev.get("who") or {}
    return str(w.get("name") or w.get("kind") or "Rihmasto")


def actor_kind(ev: dict[str, Any]) -> str:
    """The kind of actor (kernel/devtrace.py ``actor``): person, agent, rihma, automation or system."""
    return str((ev.get("who") or {}).get("kind") or "system")


def _match(ev: dict[str, Any], kind: str | None, who: str | None, words: str | None,
           actor: str | None = None) -> bool:
    if kind and ev["kind"] != kind:
        return False
    if actor and actor_kind(ev) != actor:
        return False
    if who and _who(ev).lower() != who.lower():
        return False
    if words:
        hay = " ".join([ev["kind"], str(ev.get("what") or ""), _who(ev), *(str(v) for v in ev["refs"].values())])
        return words.lower() in hay.lower()
    return True


def _opens(project: Any, ref: str, known: dict[str, bool]) -> bool:
    """Whether the id opens a record here (its drawer, kernel/record_trail.py): a ledger record, or an id the trail
    finds. An id it would not find (an incident, a run, the project's own id) is shown, never offered as a link."""
    from kernel import record_trail

    if ref not in known:
        known[ref] = bool(record_trail.LEDGER_REF.match(ref)) or (
            bool(record_trail.REF.match(ref)) and record_trail._find(project, ref) is not None)
    return known[ref]


def _signed(project: Any, refs: dict[str, Any], known: dict[str, bool]) -> list[dict[str, Any]]:
    """The ids a record names, each saying whether it opens its record: a record by its id, a commit, a run."""
    out = []
    for key, value in refs.items():
        if key == "wrote" or not isinstance(value, (str, int)):
            continue
        out.append({"key": key, "id": str(value), "opens": _opens(project, str(value), known)})
    return out[:8]


def _day(ev: dict[str, Any]) -> str | None:
    day = str(ev.get("ended") or "")[:10]
    try:
        dt.date.fromisoformat(day)
    except ValueError:
        return None
    return day


def days(counts: dict[str, int]) -> list[dict[str, Any]]:
    """Every day of the last ``DAYS`` to the newest day with a record (from the first day with one), with its
    count: a day in that span with none is a measured zero, as the ledger holds every record."""
    if not counts:
        return []
    last = dt.date.fromisoformat(max(counts))
    first = max(dt.date.fromisoformat(min(counts)), last - dt.timedelta(days=DAYS - 1))
    span = (last - first).days + 1
    return [{"day": d.isoformat(), "count": counts.get(d.isoformat(), 0)}
            for d in (first + dt.timedelta(days=i) for i in range(span))]


def rows(project: Any, *, kind: str | None = None, who: str | None = None, words: str | None = None,
         limit: int = LIMIT, before: int | None = None, actor: str | None = None,
         seq: int | None = None) -> dict[str, Any]:
    """The records (newest first, ``before`` a seq to page back, ``seq`` one record to land on), the facets, the
    activity by day of what matched and how many matched."""
    before = before if seq is None else seq + 1      # a deep link: the page that starts at its record
    from kernel.run_events import normalise

    records = project.ledger().records()
    covered = _covered(project)
    kinds: Counter[str] = Counter()
    people: Counter[str] = Counter()
    actors: Counter[str] = Counter()
    by_day: Counter[str | None] = Counter()      # None: no time, not measured by day (never a day with none)
    found: list[dict[str, Any]] = []
    known: dict[str, Any] = {}
    matched, more = 0, False
    for rec in reversed(records):
        ev = normalise(rec, project.pid)
        if ev is None:
            continue
        kinds[ev["kind"]] += 1
        people[_who(ev)] += 1
        actors[actor_kind(ev)] += 1
        if not _match(ev, kind, who, words, actor):
            continue
        matched += 1
        by_day[_day(ev)] += 1
        if before is not None and int(ev["seq"]) >= before:
            continue
        if len(found) >= limit:
            more = True           # an older record matches too: the page offers "Older records"
            continue
        found.append(_row(project, rec, ev, known, covered))
    return {"project": project.pid, "records": len(records), "matched": matched, "rows": found, "more": more,
            "kinds": [{"kind": k, "count": n} for k, n in kinds.most_common()],
            "people": [{"name": k, "count": n} for k, n in people.most_common()],
            "actors": [{"kind": k, "count": n} for k, n in actors.most_common()], **_activity(by_day),
            "focus": _focus(seq, found),
            "filter": {"kind": kind, "who": who, "words": words, "actor": actor, "before": before, "seq": seq}}


def _covered(project: Any) -> int:
    """The last record an anchor vouches for (-1: none)."""
    from kernel import ledger_anchor as la

    return max((a.get("seq", -1) for a in la.anchors(project.ledger()) if isinstance(a, dict)
                and isinstance(a.get("seq"), int)), default=-1)


def _focus(seq: int | None, found: list[dict[str, Any]]) -> int | None:
    """The record a deep link names, when it is on the page (a filter may leave it out)."""
    return seq if seq is not None and any(r["seq"] == seq for r in found) else None


def _row(project: Any, rec: dict[str, Any], ev: dict[str, Any], known: dict[str, Any],
         covered: int) -> dict[str, Any]:
    return {"seq": ev["seq"], "ref": f"L-{ev['seq']}", "kind": ev["kind"], "what": ev.get("what"),
            "at": ev.get("ended"), "who": ev.get("who"), "signed": _signed(project, ev["refs"], known),
            "outcome": ev.get("outcome"), "hash": str(rec.get("hash") or "")[:12],
            "anchored": int(ev["seq"]) <= covered}


def _activity(by_day: Counter[str | None]) -> dict[str, Any]:
    undated = by_day.pop(None, 0)
    return {"days": days({d: n for d, n in by_day.items() if d}), "undated": undated,
            "undated_said": (f"{undated} matching record{'s' * (undated != 1)} say no time: not measured by day"
                             if undated else None)}


def anchors(project: Any) -> dict[str, Any]:
    """The anchors beside the project's ledger, newest first, and the check of all of it in words."""
    from kernel import ledger_anchor as la

    store = project.ledger()
    c = la.check(store, public_key=la.env_public_key(), witnesses=la.env_witnesses())
    kept = [a for a in la.anchors(store) if isinstance(a, dict)]
    listed = [{"n": a.get("n"), "seq": a.get("seq"), "ref": f"L-{a.get('seq')}", "at": a.get("at"),
               "by": a.get("by"), "signed": "signature" in a, "digest": str(a.get("digest") or "")[:12]}
              for a in reversed(kept)]
    setup = {"key": bool(la.env_key()), "witnesses": [str(w) for w in la.env_witnesses()],
             "every": la._every() if (la.env_key() or la.env_witnesses()) else None}
    agree = "The chain and every anchor agree. " if c["anchors"] else "The chain is intact. "
    return {"check": c, "anchors": listed, "setup": setup,
            "said": (agree if c["intact"] else "Not as it should be: " + "; ".join(c["problems"][:3]) + ". ")
            + protects(c)}


CLI_HINT = "Run `rihmasto ledger anchor`, ideally with a key and a witness."


def protects(c: dict[str, Any]) -> str:
    """What the anchors protect, in the cockpit's words: a person anchors with Anchor now (or Rihma's fix), never by
    typing a command."""
    return str(c.get("protects") or "").replace(CLI_HINT, "Anchor now records its head, signed and copied to a witness "
                                                          "where IT has set that up.")


def anchor(project: Any, *, person: str, persona: str) -> dict[str, Any]:
    """Anchor the ledger's head now, signed by ``person``: the record of who anchored comes first, so the anchor
    vouches for it too."""
    from kernel import ledger_anchor as la

    if not is_person(person) or persona not in PERSONAS:
        raise DecisionRefused(f"{person!r} is not a person: an anchor is made by a named person")
    if persona not in ANCHORERS:
        raise DecisionRefused(f"a {persona} may not anchor the ledger; a {', '.join(ANCHORERS)} may")
    store = project.ledger()
    if not store.verify().intact:
        raise ValueError("the ledger's chain is broken: anchoring it now would vouch for a damaged ledger")
    key, witnesses = la.env_key(), la.env_witnesses()
    project.log("ledger_anchored", {"person": person.strip(), "persona": persona, "signed": key is not None,
                                    "witnesses": len(witnesses), "records": len(store.records())})
    done = la.anchor(store, key=key, witnesses=witnesses, by=person.strip())
    how = ("signed" if done["signed"] else "unsigned") + (f", copied to {len(done['witnessed'])} witness(es)"
                                                          if done["witnessed"] else ", kept beside the ledger only")
    failed = done.get("witness_failed") or []
    said = (f"Anchored at L-{done['anchor']['seq']} ({how})." + (f" A witness could not be written: "
                                                                 f"{failed[0]['why']}." if failed else ""))
    now = anchors(project)
    return {**now, "anchor": {k: done["anchor"].get(k) for k in ("n", "seq", "at", "by", "digest")},
            "said": f"{said} {now['said']}", "witness_failed": failed}


__all__ = ["ANCHORERS", "actor_kind", "anchor", "anchors", "days", "rows"]
