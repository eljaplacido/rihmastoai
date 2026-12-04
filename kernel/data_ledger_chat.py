"""Ask Rihma about what the records hold (FR-DAT1-AC-10), by rule and without a model: guide, don't describe.

Two more questions of the Data and context area, answered from the same reads the views draw:

- **ledger activity**: "what did automations do in Trail game yesterday?", "who changed the spec of Trail game?",
  "what did people do this week?": the named (or open) project's ledger (kernel/who_did.py ``events``), filtered by
  who acted (automations, coding agents, people, Rihma), a window (today, yesterday as that calendar day, this week
  from Monday, last week, this month, ever; the last 7 days when none is said) and a record word (spec, contract,
  decision, requirement, release, sync: the records whose kind names it). The answer counts them and names the
  newest five, each ``L-<seq>`` with who and when; a confidential project's records are named by kind only. Take me
  there opens Who acted on that window (``#/p/<pid>/who?window=``). With no project, the answer is across every
  project: how many records match in each, the busiest first, and whether every ledger's chain is intact
  (kernel/data_stores.py ``ledgers``), the broken ones named;
- **knowledge coverage**: "what are the context gaps?", "where is Rihma's knowledge thinnest?", "what does Rihma not
  know about Trail game?": each source that is missing, old, behind or not measured (kernel/data_sources.py), for
  the project named or across every project (the three with the most gaps, each gap named), with the data area's
  fixes proposed as ``apply_fixes`` (read them again, signed once). Not measured is said as such, never a failure.

"What did the agents do since yesterday?" stays the development trace's (kernel/devask.py). Nothing here writes.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

ACTORS = (("automation", r"automations"), ("agent", r"coding agents|agents"), ("person", r"people|persons|humans"),
          ("rihma", r"rihma"))
RECORD_WORDS = ("spec", "contract", "decision", "requirement", "release", "sync")
LEDGER = re.compile(
    r"\bwhat (?:did|have|has) (?:the |my |our |its )?(?:automations|coding agents|agents|people|persons|humans|"
    r"rihma)\b[^?!]{0,60}\b(?:do|done|change|changed|write|written|record|recorded)\b"
    r"|\bwho (?:changed|edited|amended|updated|touched|modified|wrote|rewrote)\b[^?.!]{0,15}\b(?:the |its |a )?"
    r"(?:specs?|specification|contracts?|decisions?|requirements?|releases?|syncs?)\b"
    r"|\bledger activity\b|\bactivity in (?:the |its )?ledgers?\b|\bwhat (?:is|was|got) (?:logged|recorded) in "
    r"(?:the |its )?ledger\b", re.I)
INTACT = re.compile(r"\b(?:are|is) (?:the |my |our |all |every |its )?(?:projects'? )?ledgers? (?:intact|ok|okay|sound|"
                    r"broken|healthy|tampered)\b|\bledgers?'? integrity\b|\bintegrity of (?:the |its |my )?ledgers?\b",
                    re.I)
COVER = re.compile(
    r"\b(?:context|knowledge|data) gaps?\b|\bwhat (?:does|doesn'?t) rihma(?:'s)? not know\b|\bwhat rihma (?:does not|"
    r"doesn'?t) know\b|\b(?:knowledge|context|understanding) (?:is )?(?:thinnest|weakest)\b|\bthinnest\b|"
    r"\bleast known\b", re.I)
WINDOWS = (("today", r"\btoday\b|\btänään\b"), ("yesterday", r"\byesterday\b|\beilen\b"),
           ("last week", r"\blast week\b"), ("this week", r"\bthis week\b"), ("this month", r"\bthis month\b"),
           ("ever", r"\bever\b|\ball time\b|\bsince the start\b"))
# The Who acted view's windows (cockpit/static/whoacted.js) the smallest that holds each asked window.
OPEN_WINDOW = {"today": "24h", "yesterday": "7d", "this week": "7d", "last week": "30d", "this month": "30d",
               "ever": "all", "the last 7 days": "7d"}
SHOWN = 5
LEDGERS = "data_ledgers"      # the ledgers card on the Data and context page (cockpit/static/data_view.js)


def _out(text: str, route: str, control: str | None, pid: str | None, propose: list[Any] | None = None,
         match: str = "who_did") -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": [match]}


def asks_ledger(question: str) -> bool:
    """A ledger question of this module's; "what did the agents do?" stays the development trace's."""
    from kernel import devask

    q = str(question or "")
    return bool(LEDGER.search(q) or INTACT.search(q)) and devask.asks(q) != "agents"


# -- what was asked -----------------------------------------------------------------------------------------

def _midnight(at: dt.datetime) -> dt.datetime:
    return at.replace(hour=0, minute=0, second=0, microsecond=0)


def _stamp(at: dt.datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%SZ")


def window(factory: Any, question: str) -> tuple[str, str | None, str | None]:
    """The window the words name: (its words, since, until), as ledger stamps; the last 7 days when none is."""
    now = dt.datetime.fromisoformat(str(factory.clock.stamp()).replace("Z", "+00:00"))
    word = next((w for w, rx in WINDOWS if re.search(rx, question, re.I)), "the last 7 days")
    day = _midnight(now)
    monday = day - dt.timedelta(days=day.weekday())
    bounds = {"today": (day, None), "yesterday": (day - dt.timedelta(days=1), day),
              "this week": (monday, None), "last week": (monday - dt.timedelta(days=7), monday),
              "this month": (day.replace(day=1), None), "ever": (None, None),
              "the last 7 days": (now - dt.timedelta(days=7), None)}[word]
    since, until = bounds
    return word, None if since is None else _stamp(since), None if until is None else _stamp(until)


def actor_kind(question: str) -> str | None:
    """Who the words ask about: automation, agent, person or rihma; None for anyone."""
    low = question.lower()
    return next((kind for kind, rx in ACTORS if re.search(r"\b(?:" + rx + r")\b", low)), None)


def record_word(question: str) -> str | None:
    """The kind of record the words name (spec, contract, decision, requirement, release, sync), or None."""
    low = question.lower()
    return next((w for w in RECORD_WORDS if re.search(rf"\b{w}(?:s|ification)?\b", low)), None)


def _kind_has(kind: str, word: str) -> bool:
    return any(part.startswith(word) for part in kind.lower().split("_"))


def matching(project: Any, question: str) -> tuple[str, list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]]]:
    """The window's words and the project's records the question asks about, oldest first, each with who acted."""
    from kernel import who_did

    word, since, until = window(project.factory, question)
    kind, rec_word = actor_kind(question), record_word(question)
    out = []
    for rec, pl in who_did.events(project, since, until):
        if rec_word and not _kind_has(rec["kind"], rec_word):
            continue
        w = who_did.who(rec["kind"], pl)
        if kind and w["kind"] != kind:
            continue
        out.append((rec, pl, w))
    return word, out


def _asked(question: str) -> str:
    kind, rec_word = actor_kind(question), record_word(question)
    who = {"automation": "by automations", "agent": "by coding agents", "person": "by people",
           "rihma": "by Rihma"}.get(kind or "", "")
    what = f"about the {rec_word}" if rec_word else ""
    return " ".join(x for x in ("records", who, what) if x)


# -- the answers ---------------------------------------------------------------------------------------------

def _row(rec: dict[str, Any], pl: dict[str, Any], w: dict[str, Any], hide: bool) -> str:
    from kernel.devtrace import line

    what = rec["kind"].replace("_", " ") if hide else line(rec["kind"], pl)
    return f"L-{rec['seq']} {str(rec.get('at') or '')[:16].replace('T', ' ')} {w['name']} ({w['word']}): {what}"


def _named(factory: Any, w: dict[str, Any]) -> dict[str, Any]:
    from kernel import who_did

    return who_did._named(factory, w)       # an automation by its own name, not its id


def ledger_answer(factory: Any, project: Any, question: str) -> dict[str, Any]:
    """What the ledger holds for the question: in the named or open project, else across every project."""
    from kernel.data_chat import _here
    from kernel.data_sources import plural

    here = _here(factory, project, question)
    if INTACT.search(question):
        return integrity_answer(factory, here)
    if here is None:
        return across_answer(factory, question)
    word, rows = matching(here, question)
    title = here.meta.get("title") or here.pid
    route = f"#/p/{here.pid}/who?window={OPEN_WINDOW[word]}"
    asked = _asked(question)
    if not rows:
        return _out(f"{title}, {word}: no {asked} in its ledger. Next step: Take me there opens Who acted, where a "
                    "longer window shows who acted before.", route, "who_did", here.pid)
    hide = bool(here.meta.get("confidential"))
    rows = [(rec, pl, _named(factory, w)) for rec, pl, w in rows]
    newest = "; ".join(_row(rec, pl, w, hide) for rec, pl, w in reversed(rows[-SHOWN:]))
    more = f"; and {len(rows) - SHOWN} older" if len(rows) > SHOWN else ""
    names = sorted({w["name"] for _, _, w in rows})
    custody = " (confidential: named by kind only)" if hide else ""
    who = ", ".join(names[:4]) + (" and others" if len(names) > 4 else "")
    text = (f"{title}, {word}: {plural(len(rows), 'record')}{asked.removeprefix('records')}, by {who}"
            f"{custody}. Newest first: {newest}{more}. Next step: Take me there opens Who acted on that window; a "
            "row opens its records, each with its whole trail.")
    return _out(text, route, "who_did", here.pid)


def _broken(books: list[dict[str, Any]]) -> str:
    return ", ".join(f"{b.get('title') or b['project']} at L-{b.get('broken_seq')}" for b in books[:5])


def integrity_answer(factory: Any, here: Any) -> dict[str, Any]:
    """Whether the ledgers' hash chains are intact: the project's, or every project's (kernel/data_stores.py)."""
    from kernel import data_stores

    books = [b for b in data_stores.ledgers(factory) if b.get("project")
             and (here is None or b["project"] == here.pid)]
    broken = [b for b in books if not b.get("intact")]
    report = (" Next step: open its ledger on the Data and context page and report it: a broken chain means a "
              "record was changed after it was written.")
    if here is not None:
        title = here.meta.get("title") or here.pid
        if broken:
            return _out(f"{title}'s ledger is broken at L-{broken[0].get('broken_seq')}.{report}", "#/data", LEDGERS,
                        here.pid, match="data_sources")
        n = books[0]["records"] if books else 0
        return _out(f"{title}'s ledger is intact: its hash chain of {n:,} records was verified now. Next step: none; "
                    "Take me there opens Who acted, where each record opens its trail.", f"#/p/{here.pid}/who",
                    "who_did", here.pid)
    said = f"{len(books) - len(broken)} of {len(books)} projects' ledgers are intact, each hash chain verified now"
    if broken:
        return _out(f"{said}; broken: {_broken(broken)}.{report}", "#/data", LEDGERS, None, match="data_sources")
    return _out(f"{said}. Next step: none; ask what a project's ledger holds (\"what did automations do in "
                "<project> yesterday?\").", "#/data", LEDGERS, None, match="data_sources")


def across_answer(factory: Any, question: str) -> dict[str, Any]:
    """Across every project: the records asked for in each, the busiest first, and every ledger's integrity."""
    from kernel import data_stores

    counts = []
    word = window(factory, question)[0]
    for p in factory.projects():
        if p.pid.startswith("_"):
            continue
        rows = matching(p, question)[1]
        if rows:
            counts.append((len(rows), p.meta.get("title") or p.pid))
    counts.sort(key=lambda c: (-c[0], c[1]))
    books = [b for b in data_stores.ledgers(factory) if b.get("project")]
    broken = [b for b in books if not b.get("intact")]
    busy = ("; ".join(f"{t}: {n}" for n, t in counts[:5]) + (f"; and {len(counts) - 5} more projects"
                                                              if len(counts) > 5 else "")) if counts else "none"
    sound = f"{len(books) - len(broken)} of {len(books)} ledgers are intact" + (
        f": broken {_broken(broken)}" if broken else "")
    step = (" Next step: open the broken project's ledger on the Data and context page and report it." if broken else
            " Next step: name a project (\"what did automations do in <project> yesterday?\") for its records.")
    text = f"Across your projects, {word}, {_asked(question)}: {busy}. {sound}.{step}"
    return _out(text, "#/data", LEDGERS, None, match="data_sources")


THIN = ("gap", "look", "not_measured")


def coverage_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    """Where Rihma's knowledge is thinnest: the sources missing, old, behind or not measured, with the fixes."""
    from kernel.data_chat import _data_fixes, _fix_proposals, _here

    here = _here(factory, project, question)
    fixes = _fix_proposals(factory, _data_fixes(factory, here), persona, here)
    return _thin_here(here, fixes) if here is not None else _thin_across(factory, fixes)


def _thin_here(here: Any, fixes: list[dict[str, Any]]) -> dict[str, Any]:
    from kernel import data_sources as ds

    rows = [r for r in ds.sources(here) if r["state"] in THIN]
    title = here.meta.get("title") or here.pid
    if not rows:
        return _out(f"{title}: every source of Rihma's knowledge is read and current: no gap.",
                    f"#/p/{here.pid}/context", "data_sources", here.pid, match="data_sources")
    said = "; ".join(f"{r['plain'].lower()}: {r['cell']}" for r in rows[:SHOWN])
    step = (" Next step: confirm Rihma's suggestion below to read them again, signed once." if fixes else
            " Next step: Take me there opens the first one, with its record and what to do.")
    return _out(f"{title}: Rihma's knowledge is thinnest at {ds.plural(len(rows), 'source')} ({said}).{step}",
                f"#/p/{here.pid}/context?source={rows[0]['id']}", "data_sources", here.pid, fixes,
                match="data_sources")


def _thin_across(factory: Any, fixes: list[dict[str, Any]]) -> dict[str, Any]:
    from kernel import data_sources as ds

    gaps = []
    for p in factory.projects():
        if p.pid.startswith("_") or p.meta.get("archived"):
            continue
        rows = [r for r in ds.sources(p) if r["column"] and r["state"] in THIN]
        if rows:
            gaps.append((len(rows), p.meta.get("title") or p.pid, rows))
    if not gaps:
        return _out("Every project's sources are read and current: Rihma has no knowledge gap to fill.", "#/data",
                    "data_sources", None, match="data_sources")
    gaps.sort(key=lambda g: (-g[0], g[1]))
    named = "; ".join(f"{t} ({', '.join(r['plain'].lower() + ' ' + r['cell'] for r in rows[:3])})"
                      for _, t, rows in gaps[:3])
    step = (" Next step: confirm Rihma's suggestions below to read them again, signed once for every project they "
            "fit." if fixes else " Next step: Take me there opens the Data and context page; a cell says why.")
    text = (f"Rihma's knowledge is thinnest in {ds.plural(len(gaps), 'project')}. The most gaps: {named}. Not "
            f"measured means nothing is mapped or read yet, never a failure.{step}")
    return _out(text, "#/data", "data_sources", None, fixes, match="data_sources")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A ledger or coverage answer, or None when the question is neither."""
    q = str(question or "")
    if asks_ledger(q):
        return ledger_answer(factory, project, q)
    if COVER.search(q):
        return coverage_answer(factory, project, q, persona)
    return None


__all__ = ["COVER", "INTACT", "LEDGER", "across_answer", "actor_kind", "answer", "asks_ledger", "coverage_answer",
           "integrity_answer", "ledger_answer", "matching", "record_word", "window"]
