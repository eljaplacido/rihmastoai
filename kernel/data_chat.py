"""Ask Rihma about Data and context, by rule from the records (FR-DAT1): guide, don't describe.

The natural questions of the Data and context area, answered from the same reads the views draw (no model):

- **how fresh is it**: "how fresh is the data of Home and Horizon?", "what is old or missing?", "which projects
  does Rihma understand least?", "where does Rihma's knowledge come from?": each source with when it was read and
  how fresh it is (kernel/data_sources.py), the old or missing ones first, and Rihma's fixes for them proposed as
  ``apply_fixes`` (read them again, signed once, on every project they fit);
- **where did this come from**: "trace D-0012", "where did C-0060 come from?", "history of Q-0003": the record, the
  file it is kept in, its last steps in the ledger and who took them (kernel/record_trail.py), with Take me there
  to the drill drawer. A confidential project's record text is not quoted: the drawer shows it;
- **what takes the disk**: "what takes the most disk?", "what can be cleaned?": the largest stores and what can go
  safely now (kernel/data_stores.py), with the clean-up proposed for IT or operations to sign.

``OPS`` adds the one signed operation this area needs beside the fixes: ``sync_upstream``, which syncs an adopted
project's code from where it lives (kernel/adopt.py ``sync``: a fetch, main is not moved). Anything else returns
None and Ask Rihma answers as before.
"""

from __future__ import annotations

import re
from typing import Any

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "sync_upstream": ("Sync a project's code from where it lives", "POST", "/api/projects/{pid}/data/sync", (), (),
                      "data_sync"),
    # a clean-up proposed by IT or operations (FR-DAT2-AC-2); applying one is apply_cleanup (kernel/parity_chat_ops.py)
    "propose_cleanup": ("Propose a clean-up of what can go safely", "POST", "/api/data/cleanup", (), (),
                        "data_cleanup"),
    # a project's folder map read again where its code lives now, signed (FR-DAT2-AC-1, kernel/data_reread.py)
    "reread_material": ("Read its folder map again", "POST", "/api/projects/{pid}/data/material/reread", (), (),
                        "data_reread"),
}
FRESH = re.compile(
    r"\b(how (fresh|old|current|up to date) is|is (the|its|my|our) (data|knowledge|context) (fresh|current|old|"
    r"up to date)|what(?:'s| is) (stale|old|out of date|missing) in|(which|what) (data|sources?|knowledge) (is|are) "
    r"(stale|old|missing|out of date)|data (freshness|sources)|freshness of|where does (rihma'?s? )?(knowledge|data|"
    r"context) come from|(which|what) projects? (does rihma|do you) (know|understand) (the )?least|how up to date|"
    r"kuinka tuore|mikä on vanhentunut)", re.I)
TRACE = re.compile(r"\b(trace|where did|where does|history of|trail of|who (made|changed|decided|answered)|"
                   r"what happened to|mistä tuli)\b", re.I)
REF = re.compile(r"\b((?:C|D|Q|A|T|AS|SRC)-\d{1,6}|L-\d{1,9})\b")
DISK = re.compile(
    r"\b(what takes (the most )?(disk|space|room)|disk (use|usage|space)|how (big|large) is (the|this|my|our) "
    r"(home|factory)|free (up )?(disk|space)|what can (be cleaned|i clean|go safely)|largest stores?|"
    r"where is the (disk|space) going|levytila|propose a clean-?up|"
    r"(disk|store|stores|log|logs|snapshot|snapshots|home|factory) clean-?up|"
    r"clean ?up (the |old )?(disk|space|store|stores|job logs?|logs?|snapshots?|home|factory)|"
    r"(disk|store|stores|log|logs|snapshot|snapshots|home|data) retention|"
    r"retention (of|for) (the )?(disk|store|stores|job logs?|logs?|snapshots?|home|data)|"
    r"how long (is|are) .{1,40} kept)\b", re.I)
APPLY = re.compile(r"\bapply (the )?(clean-?up|CU-\d+)\b", re.I)
REREAD_Q = re.compile(r"\b(refresh|re-?read|read (again|anew)|scan again)\b.{0,40}\b(material map|folder map|"
                      r"(the )?material|conventions|ai tool rules|agent rules)\b|\b(material map|folder map|"
                      r"conventions|ai tool rules)\b.{0,30}\b(again|refresh|re-?read)\b", re.I)
SHOWN = 4


def _out(text: str, route: str, control: str, propose: list[Any], pid: str | None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": [control]}


def _here(factory: Any, project: Any, question: str) -> Any:
    """The project the question is about: one it names by title, else the open one (not Rihmasto's own)."""
    from kernel.assistant_howto import named_project

    named = named_project(factory, question, project.pid if project is not None else None)
    if named is not None:
        return named
    return project if project is not None and not project.pid.startswith("_") else None


def _fix_proposals(factory: Any, rows: list[dict[str, Any]], persona: str, project: Any) -> list[dict[str, Any]]:
    from kernel import assistant_ops
    from kernel import data_sources as ds

    out = []
    for r in rows[:2]:
        p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [r["id"]], "projects": r["projects"]},
                                   persona=persona, project=project,
                                   summary=f"{r['title']}: {ds.plural(len(r['projects']), 'project')}")
        if p:
            out.append(p)
    return out


def _data_fixes(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel import (
        data_scorecard,  # noqa: F401  (registers the data area's fixes)
        fixes_hub,
    )

    return [f for f in fixes_hub.suggest(factory, project) if f["area"] == "data"]


def fresh_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    """How fresh the knowledge is: of the project the question names (or the open one), else across every project."""
    here = _here(factory, project, question)
    fixes = _data_fixes(factory, here)
    if here is not None:
        return _fresh_here(factory, here, fixes, persona)
    from kernel import data_sources as ds

    s = ds.summary(factory)
    worst = sorted((r for r in s["projects"] if r["problems"]), key=lambda r: -len(r["problems"]))[:3]
    named = "; ".join(f"{r['title']} ({', '.join(x['plain'].lower() + ' ' + x['cell'] for x in r['problems'][:3])})"
                      for r in worst)
    text = s["tells"] + (f" Least understood: {named}." if worst else "") + " " + s["do"]
    return _out(text, "#/data", "data_sources", _fix_proposals(factory, fixes, persona, None), None)


def _fresh_here(factory: Any, here: Any, fixes: list[dict[str, Any]], persona: str) -> dict[str, Any]:
    from kernel import data_sources as ds

    title = here.meta.get("title") or here.pid
    rows = ds.sources(here)
    bad = [r for r in rows if r["state"] in ("look", "gap", "failing", "not_measured")]
    said = "; ".join(f"{r['plain'].lower()}: {r['cell']}" + (f", read {r['age_said']}" if r.get("at") else "")
                     for r in (bad or rows)[:SHOWN])
    if not bad:
        return _out(f"{title}: every source is read and current ({said}).", f"#/p/{here.pid}/context", "data_sources",
                    [], here.pid)
    step = (" Next step: confirm Rihma's suggestion below to read them again, signed once." if fixes else
            " Next step: Take me there opens the first one, with its record and what to do.")
    return _out(f"{title}: {len(bad)} of {len(rows)} sources need you ({said}).{step}",
                f"#/p/{here.pid}/context?source={bad[0]['id']}", "data_sources",
                _fix_proposals(factory, fixes, persona, here), here.pid)


def trail_answer(factory: Any, project: Any, question: str, ref: str, persona: str = "") -> dict[str, Any] | None:
    from kernel import record_trail

    here = _here(factory, project, question)
    if here is None:
        return None
    try:
        rec = record_trail.record(here, ref)
    except KeyError as exc:
        return _out(str(exc.args[0]), f"#/p/{here.pid}/context", "record_trail", [], here.pid)
    title = here.meta.get("title") or here.pid
    what = "" if here.meta.get("confidential") else f" \"{rec['title'][:120]}\""
    steps = rec["trail"][-3:]
    said = "; ".join(f"{(s.get('at') or '')[:10]} {s['what']}" + (f" by {s['who'].get('name')}" if isinstance(
        s.get("who"), dict) and s["who"].get("name") else "") for s in steps)
    from kernel import record_fix  # what fixes it, by rule (FR-DAT2-AC-3)

    f = record_fix.fix(here, rec)
    nxt = f" Nothing to fix: {f['none'].split(': ', 1)[-1]}." if f.get("none") else f" Next: {f['label']}: {f['why']}."
    text = (f"{ref} is a {rec['kind']} of {title}{what}, kept in {rec['file']}. "
            + (f"Its last steps: {said} ({len(rec['trail'])} in all)." if steps else "No ledger record names it yet.")
            + nxt + " Take me there opens its record and whole trail.")
    prop = record_fix.proposal(factory, here, f, persona)
    return _out(text, f"#/p/{here.pid}/context?trace={ref}", "record_trail", [prop] if prop else [], here.pid)


def _platform(p: dict[str, Any] | None) -> dict[str, Any] | None:
    """A clean-up is the home's, never the open project's: the proposal says Rihmasto (scope platform)."""
    return p | {"project": None, "scope": "platform"} if p else None


def _kept_line(question: str) -> str:
    """The retention of a store the words name ("how long are job logs kept?"), from data_stores.STORE_INFO."""
    from kernel.data_stores import STORE_INFO

    low = question.lower()
    hit = next(((label, keep) for key, (label, keep) in STORE_INFO.items()
                if key.strip("_").split(".")[0] in low or label.lower() in low), None)
    return f" {hit[0]}: {hit[1]}." if hit else ""


def disk_answer(factory: Any, persona: str, question: str = "") -> dict[str, Any]:
    """What takes the disk and what can go safely, with the next step by rule (guide, don't describe): apply a
    proposal waiting, else propose a clean-up of what can go, else say nothing can; only IT or operations sign one."""
    from kernel import assistant_ops, data_stores

    d = data_stores.view(factory)
    ex, can = d["explain"], d["cleanable"]
    waiting = [x for x in d["proposals"] if x.get("state") == "proposed"]
    text = f"{ex['stores']['tells']}{_kept_line(question)} {ex['clean']['tells']}"
    if waiting:
        cu = waiting[-1]
        prop = _platform(assistant_ops.proposal(factory, "apply_cleanup", {"cleanup": cu["id"]}, persona=persona,
                                                summary=f"Apply {cu['id']}: {data_stores._n(len(cu['items']), 'item')}"
                                                        f", {data_stores.kb(cu['bytes'])}"))
        step = (f" {cu['id']} waits to be applied ({data_stores._n(len(cu['items']), 'item')}, "
                f"{data_stores.kb(cu['bytes'])}), each item checked unchanged first.")
    elif can["items"]:
        said = f"Propose a clean-up of {data_stores._n(len(can['items']), 'item')}, {data_stores.kb(can['bytes'])}"
        prop = _platform(assistant_ops.proposal(factory, "propose_cleanup", {}, persona=persona, summary=said))
        step = " Next step: propose the clean-up; IT or operations applies it after."
    else:
        return _out(text + " Nothing can go safely today: job logs are kept 30 days and every snapshot is still used.",
                    "#/data", "data_cleanup", [], None)
    if prop is None:
        step += (" That is for the IT or operations persona, not " + persona.replace("_", " ")
                 + ": switch persona in the person chip, or ask one of them.")
    else:
        step += " Confirm below: it is signed with your name."
    return _out(text + step, "#/data", "data_apply" if waiting else "data_cleanup", [prop] if prop else [], None)


def reread_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    """"read the folder map again", "refresh the conventions": the source's own signed re-read, with what it reads,
    from where, and that nothing goes to a model (FR-DAT2-AC-1)."""
    from kernel import assistant_ops, data_reread
    from kernel import data_sources as ds

    here = _here(factory, project, question)
    if here is None:
        return None
    sid = "conventions" if re.search(r"conventions|rules", question, re.I) else "material"
    title = here.meta.get("title") or here.pid
    try:
        row = ds.one(here, sid)
    except KeyError as exc:
        return _out(f"{exc.args[0]}.", f"#/p/{here.pid}/context", "data_sources", [], here.pid)
    d = data_reread.describe(sid, here)
    op, label = data_reread.REREAD[sid]
    text = (f"{title}, {row['label'].lower()}: {row['cell']}, read {row['age_said']}. {label} reads {d['reads']}, "
            f"from {d['from']}; it writes {', '.join(d['writes'])}. Nothing is sent to a model.")
    if d.get("not_measured"):
        return _out(text, f"#/p/{here.pid}/context?source={sid}", "data_reread", [], here.pid)
    prop = assistant_ops.proposal(factory, op, {}, persona=persona, project=here, summary=f"{label} ({title})")
    return _out(text + (" Confirm below: it is signed with your name." if prop else ""),
                f"#/p/{here.pid}/context?source={sid}", "data_reread", [prop] if prop else [], here.pid)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The area's answer, or None when the question is not one of its own."""
    q = str(question or "")
    ref = REF.search(q)
    if ref and TRACE.search(q):
        return trail_answer(factory, project, q, ref.group(1), persona)
    from kernel import data_ledger_chat  # ledger activity and knowledge coverage (FR-DAT1-AC-10)

    more = data_ledger_chat.answer(factory, q, project, persona)
    if more is not None:
        return more
    if REREAD_Q.search(q):
        return reread_answer(factory, project, q, persona)
    if FRESH.search(q):
        return fresh_answer(factory, project, q, persona)
    if DISK.search(q) or APPLY.search(q):
        return disk_answer(factory, persona, q)
    return None


__all__ = ["OPS", "answer", "disk_answer", "fresh_answer", "reread_answer", "trail_answer"]
