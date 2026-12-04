"""Plain sentences per persona for every card of Context and Data (FR-DAT1-AC-9, docs/guides/context-and-data.md).

Each card of a project's Context view and of the Data and context page starts with what it tells and what to do,
built by rule from the card's own numbers, and a third line: why it matters for the person reading it, by persona.

- ``cards(map, packs, audit, persona)``: the project Context view's cards (``cx-sources``, ``cx-records``,
  ``cx-fresh``, ``cx-kept``, ``cx-packs`` and, with an audit, ``cx-findings``), each ``{tells, do, why, persona}``;
  an empty card says so and gives a step;
- ``findings(audit, persona)`` and ``health(doc, persona)``: the compression findings and Context health;
- ``with_why(explain, persona, card=None)``: adds ``why`` to the explain dicts kernel/data_stores.py and
  kernel/data_sources.py already build (``data-stores``, ``data-ledgers``, ``data-clean``, ``data-incidents``,
  ``data-sources``) without touching those modules;
- ``why(card, persona)``: one plain sentence from kernel/context_why.json, loaded once. A persona the table does
  not name reads its lens family's line (kernel/insights_lens.py ``LENS_OF``);
- ``answer(factory, question, project, persona)``: Ask Rihma's "what does this page tell me", "why does this matter
  for me" and "what should I do on the Data page", from the same sentences, with Take me there.

The cards M-206 to M-209 add (``cx-reach``, ``cx-lanes``, ``cx-depth``, ``data-coverage``) have their lines in the
table too. Sentences never quote a record's content. Reading only.
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Any

from kernel.data_sources import plural as _n
from kernel.data_stores import kb as _kb

WHY_FILE = Path(__file__).with_name("context_why.json")
CONTEXT_CARDS = ("cx-sources", "cx-records", "cx-fresh", "cx-kept", "cx-packs", "cx-findings")
DATA_CARDS = {"sources": "data-sources", "stores": "data-stores", "ledgers": "data-ledgers", "clean": "data-clean",
              "incidents": "data-incidents"}
RESERVED = ("cx-reach", "cx-lanes", "cx-depth", "data-coverage")
CARDS = (*CONTEXT_CARDS, "cx-health", *DATA_CARDS.values(), *RESERVED)


@functools.cache
def table() -> dict[str, dict[str, str]]:
    """The why table: card id -> persona -> sentence (read once)."""
    doc = json.loads(WHY_FILE.read_text(encoding="utf-8"))
    return {k: dict(v) for k, v in (doc.get("cards") or {}).items()}


def why(card: str, persona: str | None) -> str:
    """Why the card matters for the persona: its own line, else its lens family's, else the business owner's."""
    from kernel.insights_lens import lens_of

    row = table().get(card) or {}
    who = str(persona or "business_owner")
    return row.get(who) or row.get(lens_of(who)) or row.get("business_owner") or ""


def _ex(card: str, tells: str, do: str, persona: str | None) -> dict[str, Any]:
    return {"tells": tells, "do": do, "why": why(card, persona), "persona": persona or "business_owner", "card": card}


# -- the project's Context view -----------------------------------------------------------------------------------

def _sources(m: dict[str, Any], persona: str | None) -> dict[str, Any]:
    rows = m.get("sources") or []
    have = [s for s in rows if s.get("present")]
    missing = [s["label"].lower() for s in rows if not s.get("present")]
    title = (m.get("project") or {}).get("title") or "this project"
    if not have:
        return _ex("cx-sources", f"Nothing is known about {title} yet: none of its {_n(len(rows), 'source')} is "
                                 "there.", "Say what is needed on the project's Overview, or bring in its folder or "
                                           "repository: Rihma reads it from there.", persona)
    return _ex("cx-sources", f"{len(have)} of {_n(len(rows), 'source')} hold what Rihmasto knows about {title}"
                             + (f"; not there: {', '.join(missing[:3])}" if missing else "") + ".",
               "Press a source to see its record, its file and who read it; read an old one again with one click.",
               persona)


def _num(d: Any, key: str) -> int:
    return int((d or {}).get(key) or 0) if isinstance(d, dict) else 0


def _records_do(stale: int, open_q: int, overdue: int) -> str:
    if stale:
        return f"Open Decisions to give the {_n(stale, 'stale one')} again: press the number."
    if open_q:
        return f"Answer the {_n(open_q, 'open question')}: press the number to see them."
    if overdue:
        return f"Settle the {_n(overdue, 'overdue assumption')}: press the number to see them."
    return "Nothing waits: press any number to see the records behind it and each record's trail."


def _records(m: dict[str, Any], persona: str | None) -> dict[str, Any]:
    r = m.get("records") or {}
    total, stale = _num(r.get("decisions"), "total"), _num(r.get("decisions"), "stale")
    open_q, open_a = _num(r.get("questions"), "open"), _num(r.get("assumptions"), "open")
    overdue = int(r.get("assumptions_overdue") or 0)
    reqs, tasks = _num(m.get("spec"), "requirements"), _num(m.get("contract"), "tasks")
    counted = sum((r.get("questions") or {}).values()) + sum((r.get("assumptions") or {}).values())
    if not counted + total + reqs + tasks:
        return _ex("cx-records", "Nothing is recorded about this project yet: no question, decision, requirement or "
                                 "task.", "Say what is needed on the project's Overview: Rihma asks the questions that "
                                          "follow, and each answer is recorded here.", persona)
    stale_said = f", {stale} stale" if stale else ""
    overdue_said = f" ({overdue} overdue)" if overdue else ""
    tells = (f"{_n(total, 'decision')}{stale_said}, {_n(open_q, 'open question')}, "
             f"{_n(open_a, 'open assumption')}{overdue_said}, {_n(reqs, 'requirement')} and {_n(tasks, 'task')} "
             "recorded.")
    return _ex("cx-records", tells, _records_do(stale, open_q, overdue), persona)


def _fresh(m: dict[str, Any], persona: str | None) -> dict[str, Any]:
    rows = m.get("freshness") or []
    if not rows:
        return _ex("cx-fresh", "Nothing is written yet to be stale.", "Once the brief, the spec or the contract is "
                                                                       "written, this says whether each still matches "
                                                                       "what was settled since.", persona)
    stale = [f for f in rows if f.get("stale")]
    if not stale:
        return _ex("cx-fresh", f"{_n(len(rows), 'record')} checked: every one is fresh.",
                   "No action needed.", persona)
    first = stale[0]
    do = ("Compile the contract again." if first.get("what") == "the contract" else
          "Write it again from the project's Overview." if first.get("what") in ("the spec", "the brief") else
          "Read it again from its source row above.")
    return _ex("cx-fresh", f"{len(stale)} of {_n(len(rows), 'record')} stale: {first.get('what')} "
                           f"({first.get('why') or 'something it rests on changed after it'}).", do, persona)


def _kept(m: dict[str, Any], persona: str | None) -> dict[str, Any]:
    st = m.get("stores") or {}
    by = st.get("by_store") or {}
    rows = sorted(((k, v) for k, v in by.items() if int(v.get("bytes") or 0)), key=lambda kv: -int(kv[1]["bytes"]))
    if not rows:
        return _ex("cx-kept", "Nothing is kept on disk for this project yet.", "No action needed.", persona)
    big = ", ".join(f"{k} {_kb(int(v['bytes']))}" for k, v in rows[:2])
    return _ex("cx-kept", f"{_kb(int(st.get('bytes') or 0))} kept in {_n(len(rows), 'store')}; the largest: {big}.",
               "No action needed here; the Data and context page proposes a clean-up when something can go.", persona)


def _packs(packs: list[dict[str, Any]], persona: str | None) -> dict[str, Any]:
    built = [p for p in packs if not p.get("unavailable")]
    if not built:
        why_not = next((p["unavailable"] for p in packs if p.get("unavailable")), "nothing is recorded yet")
        return _ex("cx-packs", f"No agent's pack can be built yet: {why_not}.",
                   "Start the project from its Overview: each pack appears as its step is reached.", persona)
    over = [p for p in built if p.get("over_budget")]
    if not over:
        unbuilt = f"; {len(packs) - len(built)} not built yet" if len(packs) > len(built) else ""
        return _ex("cx-packs", f"{len(built)} of {_n(len(packs), 'pack')} built, every one within its budget{unbuilt}.",
                   "Open a pack to see its parts, sizes and what was left out.", persona)
    worst = max(over, key=lambda p: int(p.get("with_system") or 0) - int(p.get("budget") or 0))
    return _ex("cx-packs", f"{len(over)} of {_n(len(built), 'pack')} over budget: the {worst['label']} is "
                           f"{int(worst.get('with_system') or 0):,} of {int(worst.get('budget') or 0):,} tokens.",
               f"Open the {worst['label']} to see which part to compress; the findings below propose how.", persona)


def findings(audit: dict[str, Any] | None, persona: str | None) -> dict[str, Any]:
    """The compression findings' sentence, from the audit's own findings."""
    found = list((audit or {}).get("findings") or [])
    if not found:
        return _ex("cx-findings", "Nothing found: every pack is within its budget, says each line once and puts what "
                                  "changes after what does not.", "No action needed.", persona)
    kinds: dict[str, int] = {}
    for f in found:
        kinds[f.get("kind", "finding")] = kinds.get(f.get("kind", "finding"), 0) + 1
    said = ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in sorted(kinds.items(), key=lambda kv: -kv[1]))
    return _ex("cx-findings", f"{_n(len(found), 'finding')} in this project's packs: {said}.",
               f"Start with {found[0].get('where')}: {found[0].get('proposal') or 'see what it proposes'}.", persona)


def cards(m: dict[str, Any], packs: list[dict[str, Any]], audit: dict[str, Any] | None,
          persona: str | None) -> dict[str, dict[str, Any]]:
    """Each card of the project's Context view: what it tells, what to do and why it matters to the persona."""
    out = {"cx-sources": _sources(m, persona), "cx-records": _records(m, persona), "cx-fresh": _fresh(m, persona),
           "cx-kept": _kept(m, persona), "cx-packs": _packs(packs, persona)}
    if audit is not None:
        out["cx-findings"] = findings(audit, persona)
    return out


# -- the Data and context page --------------------------------------------------------------------------------------

def health(doc: dict[str, Any], persona: str | None) -> dict[str, Any]:
    """Context health's sentence: roles measured, over budget and the worst, from its own numbers."""
    rows = doc.get("health") or []
    measured = [r for r in rows if r.get("measured")]
    if not measured:
        return _ex("cx-health", "Not measured yet: no project has a pack built.", "Bring in or start a project; its "
                                                                                    "agents' context is measured "
                                                                                    "here.", persona)
    over = [r for r in measured if r.get("over_budget")]
    projects = len(doc.get("projects") or [])
    tells = (f"{_n(len(measured), 'role')} measured across {_n(projects, 'project')}; "
             + (", ".join(f"{r['label']} {_n(int(r['over_budget']), 'pack')} over budget" for r in over[:3])
                if over else "none over its budget") + ".")
    do = (f"Open a project's Context to see what was cut for the {over[0]['label']} role." if over else
          "No action needed; a role's largest pack shows how close it comes.")
    return _ex("cx-health", tells, do, persona)


def with_why(explain: dict[str, Any], persona: str | None, card: str | None = None) -> dict[str, Any]:
    """The explain dicts kernel/data_stores.py and kernel/data_sources.py build, each with why it matters to the
    persona: one dict ``{tells, do}`` for ``card``, or ``{key: {tells, do}}`` keyed as data_stores keys them."""
    if card is not None:
        return dict(explain) | {"why": why(card, persona), "persona": persona or "business_owner", "card": card}
    out = {}
    for key, ex in (explain or {}).items():
        cid = DATA_CARDS.get(key, key)
        out[key] = dict(ex) | ({"why": why(cid, persona), "persona": persona or "business_owner", "card": cid}
                               if cid in table() else {})
    return out


# -- Ask Rihma -------------------------------------------------------------------------------------------------------

ASKS = re.compile(
    r"\b(explain (the |this )?(context|data)( and context)? (view|page)|what does the (context|data)( and context)? "
    r"(page|view) (tell|say|mean)|why (does|do|is|would) (the |this )?(data|context)( and context)?( page| view)? "
    r"matters?|what should i do on the (data|context)( and context)? (page|view)|what do (the|these) (data|context) "
    r"cards (tell|say))", re.I)
# Said on the Context view or the Data page itself: "what does this page tell me", "why does this matter for me".
HERE = re.compile(r"\b(what does this (page|view|card) (tell|say|mean)|why (does|do|is) (this|it|these)( page| view| "
                  r"card)? (matters?|important)( (for|to) me)?|what should i do (here|on this (page|view)))", re.I)
DATA_WORDS = re.compile(r"\bdata( and context)? (page|view)|\b(the )?data page\b|#/data\b", re.I)
VIEWS = ("context", "data")


def asks(question: str, view: str | None = None) -> bool:
    q = str(question or "")
    return bool(ASKS.search(q) or (view in VIEWS and HERE.search(q)))


def _lines(exs: dict[str, dict[str, Any]], labels: dict[str, str]) -> list[str]:
    return [f"- {labels.get(k, k)}: {ex['tells']} Why for you: {ex['why']} Next: {ex['do']}" for k, ex in exs.items()]


def _data_page(factory: Any, who: str) -> dict[str, dict[str, Any]]:
    from kernel import data_sources, data_stores

    d = data_stores.view(factory)
    s = data_sources.summary(factory)
    out = {"data-sources": with_why({"tells": s["tells"], "do": s["do"]}, who, "data-sources")}
    out |= {DATA_CARDS[k]: v for k, v in with_why(d["explain"], who).items() if k in DATA_CARDS}
    return out


def _context_view(factory: Any, project: Any, who: str) -> dict[str, dict[str, Any]]:
    from kernel import context_map, context_packs

    rows, _, _ = context_packs.rows(factory, project, persona=None)
    return cards(context_map.context_map(factory, project), rows, None, who)


LABELS = {"data-sources": "Where each project's knowledge comes from", "data-stores": "What this home keeps",
          "data-ledgers": "Each project's record of events", "data-clean": "Clean-up", "data-incidents": "Incidents",
          "cx-sources": "Where its knowledge comes from", "cx-records": "Records", "cx-fresh": "Freshness",
          "cx-kept": "Kept on disk", "cx-packs": "What each agent is given"}


def answer(factory: Any, question: str, project: Any, persona: str, view: str | None = None) -> dict[str, Any] | None:
    """Each card's tells, why and do for the persona (one named in the question wins), with Take me there."""
    from kernel.assistant_rules import PERSONA_LABEL
    from kernel.insights_chat import persona_in

    q = str(question or "")
    if not asks(q, view):
        return None
    who = persona_in(q, persona or "business_owner")
    here = project if project is not None and not project.pid.startswith("_") else None
    if here is None or DATA_WORDS.search(q) or view == "data":
        exs, route, control, where = _data_page(factory, who), "#/data", "data_sources", "the Data and context page"
    else:
        exs, route, control = _context_view(factory, here, who), f"#/p/{here.pid}/context", "context_pack"
        where = f"{here.meta.get('title') or here.pid}'s Context view"
    text = "\n".join([f"What {where} tells you as {PERSONA_LABEL.get(who, who)}, card by card:", *_lines(exs, LABELS),
                      "Take me there opens it; each card starts with these three lines."])
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": [{"action": "open", "args": {"route": route}, "why": "Take me there",
                         "project": here.pid if here is not None and route != "#/data" else None}],
            "dropped": [], "sources": [], "by": "rule", "matches": [control], "persona": who}


__all__ = ["CARDS", "CONTEXT_CARDS", "DATA_CARDS", "RESERVED", "answer", "asks", "cards", "findings", "health",
           "table", "why", "with_why"]
