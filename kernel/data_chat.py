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
DISK = re.compile(r"\b(what takes (the most )?(disk|space|room)|disk (use|usage|space)|how (big|large) is (the|this|"
                  r"my|our) (home|factory)|free (up )?(disk|space)|what can (be cleaned|i clean|go)|largest stores?|"
                  r"where is the (disk|space) going|levytila)\b", re.I)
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


def trail_answer(factory: Any, project: Any, question: str, ref: str) -> dict[str, Any] | None:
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
    text = (f"{ref} is a {rec['kind']} of {title}{what}, kept in {rec['file']}. "
            + (f"Its last steps: {said} ({len(rec['trail'])} in all)." if steps else "No ledger record names it yet.")
            + " Take me there opens its record and whole trail.")
    return _out(text, f"#/p/{here.pid}/context?trace={ref}", "record_trail", [], here.pid)


def disk_answer(factory: Any, persona: str) -> dict[str, Any]:
    from kernel import data_stores

    d = data_stores.view(factory)
    ex = d["explain"]
    text = f"{ex['stores']['tells']} {ex['clean']['tells']} {ex['clean']['do']}"
    return _out(text, "#/data", "data_cleanup", [], None)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The area's answer, or None when the question is not one of its own."""
    q = str(question or "")
    ref = REF.search(q)
    if ref and TRACE.search(q):
        return trail_answer(factory, project, q, ref.group(1))
    if FRESH.search(q):
        return fresh_answer(factory, project, q, persona)
    if DISK.search(q):
        return disk_answer(factory, persona)
    return None


__all__ = ["OPS", "answer", "disk_answer", "fresh_answer", "trail_answer"]
